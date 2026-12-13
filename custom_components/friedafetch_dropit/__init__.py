"""Frieda Drop It: GDPR erasure requests to data brokers, sent and followed up through a Frieda mail account."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_ACCOUNT, CORE_DOMAIN, DOMAIN, MIN_FRIEDA_VERSION, SERVICE_START_ROUND

_LOGGER = logging.getLogger(__name__)
TICK = timedelta(minutes=3)  # deadlines and at most one letter per tick
SCAN = timedelta(minutes=30)  # replies and bounces
FIRST_SCAN = 120  # seconds after the start

PLATFORMS = [Platform.SENSOR, Platform.BUTTON, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class DropIt:
    """Runtime data of an entry."""

    campaign: Any  # campaign.Campaign
    core_entry_id: str
    label: str
    clients: Any  # the Frieda account's ICloudClients
    name: str = ""  # the display name from Frieda: devices are named after it


type DropItConfigEntry = ConfigEntry[DropIt]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """The action that starts a round, and following reloads of the Frieda accounts."""
    try:
        from .integrity import async_check_integrity  # noqa: PLC0415

        await async_check_integrity(hass)
    except Exception as err:  # noqa: BLE001 - the check must never block the setup
        _LOGGER.debug("Integrity check failed: %s", err)
    try:
        from custom_components.friedafetch import SIGNAL_ACCOUNT_READY, SIGNAL_ACCOUNT_UNLOADED  # noqa: PLC0415
        from custom_components.friedafetch.schema import vol  # noqa: PLC0415
    except Exception as err:  # noqa: BLE001 - not only ImportError: a Frieda too old for this Home Assistant breaks too
        _LOGGER.error("Frieda Drop It needs a working Frieda integration (friedafetch): %s", err)
        ir.async_create_issue(
            hass,
            DOMAIN,
            "frieda_unavailable",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="frieda_unavailable",
        )
        return False
    ir.async_delete_issue(hass, DOMAIN, "frieda_unavailable")

    @callback
    def _account_changed(core_entry_id: str) -> None:
        # Frieda (re)loaded or unloaded an account: re-attach so we never hold a stale connection.
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.data.get(CONF_ACCOUNT) != core_entry_id:
                continue
            link = getattr(entry, "runtime_data", None) if entry.state is ConfigEntryState.LOADED else None
            core = hass.config_entries.async_get_entry(core_entry_id)
            current = getattr(core, "runtime_data", None) if core else None
            if link is None or link.clients is not current:
                hass.config_entries.async_schedule_reload(entry.entry_id)

    async_dispatcher_connect(hass, SIGNAL_ACCOUNT_READY, _account_changed)
    async_dispatcher_connect(hass, SIGNAL_ACCOUNT_UNLOADED, _account_changed)

    async def _start_round(call: ServiceCall) -> ServiceResponse:
        results = []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            queued = entry.runtime_data.campaign.start_round()
            results.append({"account": entry.runtime_data.label, "queued": queued})
        if not results:
            raise HomeAssistantError("Frieda Drop It is not set up")
        return {"results": results}

    # admins only: it makes letters leave in the user's name
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_START_ROUND,
        _start_round,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DropItConfigEntry) -> bool:
    """Attach to the Frieda account, load the catalogue and the requests, start the clock."""
    from custom_components.friedafetch.accounts import account_label  # noqa: PLC0415
    from custom_components.friedafetch.const import (  # noqa: PLC0415
        CONF_ENABLE_MAIL,
        CONF_READ_ONLY,
        DEFAULT_ENABLE_MAIL,
        DEFAULT_READ_ONLY,
    )

    from .campaign import Campaign  # noqa: PLC0415
    from .catalog_update import async_catalog  # noqa: PLC0415
    from .frontend import async_setup_frontend  # noqa: PLC0415

    await _check_frieda_version(hass)
    core = hass.config_entries.async_get_entry(entry.data[CONF_ACCOUNT])
    if core is None:
        raise ConfigEntryError("The Frieda account of this entry no longer exists; remove and re-add Frieda Drop It")
    clients = getattr(core, "runtime_data", None)
    ready = core.state is ConfigEntryState.LOADED or (
        core.state is ConfigEntryState.SETUP_IN_PROGRESS and getattr(clients, "entry_id", None) == core.entry_id
    )
    if not ready or clients is None:
        raise ConfigEntryNotReady("Waiting for the Frieda account to load")

    blocked = None
    if not core.options.get(CONF_ENABLE_MAIL, DEFAULT_ENABLE_MAIL):
        blocked = "mail_disabled"
    elif core.options.get(CONF_READ_ONLY, DEFAULT_READ_ONLY):
        blocked = "read_only"

    # own IMAP connection, so the scans never wait for (or hold up) the assistants using Frieda
    factory = getattr(clients, "mail_factory", None)
    mail: Any = factory() if callable(factory) else clients.mail
    if mail is not clients.mail:
        entry.async_on_unload(mail.async_close)

    catalog = await async_catalog(hass)  # the shipped list, or the update the user applied

    campaign = Campaign(hass, entry.entry_id, catalog, mail, dict(entry.options), blocked=blocked)
    await campaign.async_load()
    entry.runtime_data = DropIt(
        campaign=campaign,
        core_entry_id=core.entry_id,
        label=account_label(core),
        clients=clients,
        name=_display_name(hass, core),
    )

    async def _tick(now: datetime | None = None) -> None:
        try:
            await campaign.async_tick()
        except Exception:
            _LOGGER.exception("Drop It tick failed")

    async def _scan(now: datetime | None = None) -> None:
        if campaign.core_blocked == "mail_disabled":
            return
        try:
            await campaign.async_scan()
        except Exception as err:  # noqa: BLE001 - the next scan tries again; the panel shows the error
            campaign.last_error = f"scan: {err}"[:300]
            _LOGGER.warning("Drop It could not look for replies: %s", err)

    entry.async_on_unload(async_track_time_interval(hass, _tick, TICK, name="Drop It tick"))
    entry.async_on_unload(async_track_time_interval(hass, _scan, SCAN, name="Drop It replies"))
    entry.async_on_unload(async_call_later(hass, FIRST_SCAN, _scan))
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    entry.async_on_unload(campaign.async_flush)

    integration = await async_get_integration(hass, DOMAIN)
    await async_setup_frontend(hass, str(integration.version))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _options_updated(hass: HomeAssistant, entry: DropItConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DropItConfigEntry) -> bool:
    from .frontend import async_remove_frontend  # noqa: PLC0415

    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok and not [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.entry_id != entry.entry_id]:
        async_remove_frontend(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: DropItConfigEntry) -> None:
    """Removing the entry removes its records (the personal data lives in the entry itself and goes with it)."""
    from homeassistant.helpers.storage import Store  # noqa: PLC0415

    from .const import STORE_VERSION  # noqa: PLC0415

    await Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()


async def _check_frieda_version(hass: HomeAssistant) -> None:
    from awesomeversion import AwesomeVersion  # noqa: PLC0415

    try:
        version = (await async_get_integration(hass, CORE_DOMAIN)).version
    except Exception:  # noqa: BLE001 - no Frieda at all is reported by the setup itself
        return
    if version and AwesomeVersion(str(version)) < AwesomeVersion(MIN_FRIEDA_VERSION):
        ir.async_create_issue(
            hass,
            DOMAIN,
            "frieda_too_old",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="frieda_too_old",
            translation_placeholders={"version": str(version), "needed": MIN_FRIEDA_VERSION},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, "frieda_too_old")


def _display_name(hass: HomeAssistant, core: ConfigEntry) -> str:
    """The account's name for people, from Frieda (3.0); with an older Frieda the account label."""
    try:
        from custom_components.friedafetch.accounts import display_name  # noqa: PLC0415
    except ImportError:
        return core.title
    return display_name(hass, core)
