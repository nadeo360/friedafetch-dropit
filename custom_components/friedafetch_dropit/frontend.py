"""The sidebar panel "Drop It" and its websocket commands (admins only)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

from custom_components.friedafetch.schema import vol

from . import catalog_update
from .campaign import CampaignError
from .const import CONF_ACCOUNT, CONF_DAILY_LIMIT, CONF_TEST_MODE, DOMAIN, MAX_DAILY_LIMIT, OUTCOMES
from .letters import MAX_BODY, TEMPLATE_KEYS, TemplateError

PANEL_URL_PATH = "frieda-drop-it"
WEBCOMPONENT = "friedafetch-dropit-panel"
STATIC_URL = f"/{DOMAIN}_static"
DATA_FRONTEND = f"{DOMAIN}_frontend"
DATA_VERSION = f"{DOMAIN}_version"
ACTIONS = ("done", "action", "exclude", "include", "resend", "reset")
LETTERS = ("request", "reminder", "complaint")


async def async_setup_frontend(hass: HomeAssistant, version: str) -> None:
    """Register static files, the sidebar panel and the websocket commands (once)."""
    hass.data[DATA_VERSION] = version
    if hass.data.get(DATA_FRONTEND):
        return
    hass.data[DATA_FRONTEND] = True
    static_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(static_dir), cache_headers=False)])
    for command in (
        ws_state,
        ws_round,
        ws_push,
        ws_mark,
        ws_letter,
        ws_scan,
        ws_templates,
        ws_template_save,
        ws_template_reset,
        ws_template_preview,
        ws_catalog,
        ws_catalog_check,
        ws_catalog_apply,
        ws_catalog_discard,
        ws_sending,
        ws_reply,
    ):
        websocket_api.async_register_command(hass, command)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=WEBCOMPONENT,
        sidebar_title="Frieda Drop It!",
        sidebar_icon="mdi:paw",
        module_url=f"{STATIC_URL}/panel.js?v={version}",
        embed_iframe=False,
        require_admin=True,
    )


@callback
def async_remove_frontend(hass: HomeAssistant) -> None:
    if not hass.data.get(DATA_FRONTEND):
        return
    hass.data[DATA_FRONTEND] = False
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)


def _entry(hass: HomeAssistant, entry_id: str | None, *, fallback: bool = False) -> ConfigEntry:
    """The entry the panel works on. Only reading falls back to the first one: a letter never goes from another account."""
    entries = list(hass.config_entries.async_loaded_entries(DOMAIN))
    if not entries:
        raise CampaignError("Frieda Drop It is not set up")
    if not entry_id:
        return entries[0]
    found = next((e for e in entries if e.entry_id == entry_id), None)
    if found is None:
        if fallback:
            return entries[0]
        raise CampaignError("This Drop It account is no longer set up")
    return found


def _ws_errors(func):
    async def wrapper(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        try:
            await func(hass, connection, msg)
        except CampaignError as err:
            connection.send_error(msg["id"], "dropit_error", str(err))
        except catalog_update.CatalogUpdateError as err:
            connection.send_error(msg["id"], f"catalog_{err.code}", err.detail[:300])
        except TemplateError as err:
            # the panel names the problem in its own language; the message carries the placeholders concerned
            connection.send_error(msg["id"], f"template_{err.code}", ", ".join(err.names))

    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/state", vol.Optional("entry_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_state(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Summary and all brokers with their requests (the panel filters and pages them itself)."""
    entry = _entry(hass, msg.get("entry_id"), fallback=True)
    campaign = entry.runtime_data.campaign
    loaded = hass.config_entries.async_loaded_entries(DOMAIN)
    names: dict[str, str] = {}
    available: list[dict[str, str]] = []
    providers: dict[str, str] = {}
    try:  # Frieda 3.0: the names people gave the accounts, and accounts Drop It is not set up for yet
        from custom_components.friedafetch.accounts import accounts_without, display_names  # noqa: PLC0415
        from custom_components.friedafetch.providers import provider_id  # noqa: PLC0415

        cores = [c for c in (hass.config_entries.async_get_entry(e.data.get(CONF_ACCOUNT, "")) for e in loaded) if c]
        names = display_names(hass, cores)
        providers = {c.entry_id: provider_id(c.data) for c in cores}
        available = accounts_without(hass, DOMAIN)
    except ImportError:
        pass
    entries = [
        {
            "entry_id": e.entry_id,
            "title": e.title,
            "label": e.runtime_data.label,
            "name": names.get(e.data.get(CONF_ACCOUNT, ""), e.runtime_data.label),
            "provider": providers.get(e.data.get(CONF_ACCOUNT, ""), ""),
            "address": e.runtime_data.campaign.own_address,
        }
        for e in loaded
    ]
    connection.send_result(
        msg["id"],
        {
            "version": hass.data.get(DATA_VERSION),
            "entries": entries,
            "available": available,
            "entry_id": entry.entry_id,
            "own_address": campaign.own_address,
            "summary": campaign.summary(),
            "rows": campaign.rows(),
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/round", vol.Optional("entry_id"): str, vol.Optional("brokers"): [str]}
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_round(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """ "Aus!": queue a round (or the given brokers)."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    queued = campaign.start_round(broker_ids=msg.get("brokers"))
    connection.send_result(msg["id"], {"queued": queued})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/push", vol.Optional("entry_id"): str, vol.Required("broker"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_push(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """One broker now: to the front of the queue, sent at once unless a limit, the hours or a pause hold it back."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    connection.send_result(msg["id"], await campaign.async_push(msg["broker"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/mark",
        vol.Optional("entry_id"): str,
        vol.Required("broker"): str,
        vol.Required("action"): vol.In(ACTIONS),
        vol.Optional("outcome"): vol.In(OUTCOMES),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_mark(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    status = campaign.mark(msg["broker"], msg["action"], msg.get("outcome"))
    connection.send_result(msg["id"], {"status": status})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/letter",
        vol.Optional("entry_id"): str,
        vol.Required("broker"): str,
        vol.Optional("kind", default="request"): vol.In(LETTERS),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_letter(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The letter as it is (or would be) sent; a complaint is only ever a draft."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    letter = campaign.letter(msg["broker"], msg["kind"])
    connection.send_result(
        msg["id"], {"to": letter.to, "subject": letter.subject, "body": letter.body, "language": letter.language}
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/scan", vol.Optional("entry_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_scan(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Look for replies now."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    try:
        changed = await campaign.async_scan()
    except Exception as err:  # noqa: BLE001 - shown to the user as is
        raise CampaignError(f"Could not look for replies: {err}") from err
    connection.send_result(msg["id"], {"changed": changed})


_TEMPLATE_KEY = vol.In(TEMPLATE_KEYS)
_TEXT = vol.All(str, vol.Length(max=MAX_BODY + 100))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/templates", vol.Optional("entry_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_templates(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The letter templates of this account: defaults, own wording, placeholders."""
    campaign = _entry(hass, msg.get("entry_id"), fallback=True).runtime_data.campaign
    connection.send_result(msg["id"], {"templates": campaign.templates_view()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/template_save",
        vol.Optional("entry_id"): str,
        vol.Required("key"): _TEMPLATE_KEY,
        vol.Required("subject"): _TEXT,
        vol.Required("body"): _TEXT,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_template_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep the user's own wording for one kind of letter (checked first)."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    campaign.set_template(msg["key"], msg["subject"], msg["body"])
    connection.send_result(msg["id"], {"templates": campaign.templates_view()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/template_reset",
        vol.Optional("entry_id"): str,
        vol.Required("key"): _TEMPLATE_KEY,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_template_reset(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Back to the standard wording."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    campaign.reset_template(msg["key"])
    connection.send_result(msg["id"], {"templates": campaign.templates_view()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/template_preview",
        vol.Optional("entry_id"): str,
        vol.Required("key"): _TEMPLATE_KEY,
        vol.Required("subject"): _TEXT,
        vol.Required("body"): _TEXT,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_template_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The (unsaved) template applied to an example company and your details."""
    campaign = _entry(hass, msg.get("entry_id"), fallback=True).runtime_data.campaign
    letter = campaign.preview_template(msg["key"], msg["subject"], msg["body"])
    connection.send_result(
        msg["id"], {"to": letter.to, "subject": letter.subject, "body": letter.body, "language": letter.language}
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/catalog"})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_catalog(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Which broker list is in use, when it was last checked, and an update waiting for a decision."""
    connection.send_result(msg["id"], catalog_update.info(hass))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/catalog_check"})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_catalog_check(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Download both sources and show what would change (nothing is applied yet)."""
    result = await catalog_update.async_check(hass)
    connection.send_result(msg["id"], {**catalog_update.info(hass), "result": result})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/catalog_apply"})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_catalog_apply(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Use the checked list from now on, for every Drop It account."""
    connection.send_result(msg["id"], await catalog_update.async_apply(hass))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/catalog_discard"})
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_catalog_discard(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Forget the checked list; the current one stays."""
    connection.send_result(msg["id"], catalog_update.discard(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sending",
        vol.Required("entry_id"): str,
        vol.Required("daily_limit"): vol.All(int, vol.Range(min=1, max=MAX_DAILY_LIMIT)),
        vol.Required("test_mode"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_sending(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Letters per day and test mode, as in the options (the entry reloads with them)."""
    entry = _entry(hass, msg["entry_id"])
    options = {**entry.options, CONF_DAILY_LIMIT: msg["daily_limit"], CONF_TEST_MODE: msg["test_mode"]}
    options.pop("live", None)  # the switch of 0.2.0 and before
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"daily_limit": msg["daily_limit"], "test_mode": msg["test_mode"]})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/reply",
        vol.Optional("entry_id"): str,
        vol.Required("broker"): str,
        vol.Optional("which", default="reply"): vol.In(("reply", "ack")),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_ws_errors
async def ws_reply(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The company's reply as plain text, read from the mailbox when the user opens it."""
    campaign = _entry(hass, msg.get("entry_id")).runtime_data.campaign
    connection.send_result(msg["id"], await campaign.async_read_reply(msg["broker"], msg["which"]))
