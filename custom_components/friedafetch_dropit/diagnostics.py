"""Diagnostics for Frieda Drop It: what helps to find a fault, without the person the requests are about.

Left out: name, addresses, e-mail addresses (the person's and the account's), references, reply senders and
subjects, error texts (a bounce may quote the letter). Kept: versions, the scope and sending options, counts per
status, the catalogue version and whether sending is blocked.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from . import DropItConfigEntry
from .const import CORE_DOMAIN, DOMAIN, PERSON_KEYS

# diagnostics get pasted into public issues
TO_REDACT = {*PERSON_KEYS, "account"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: DropItConfigEntry) -> dict[str, Any]:
    async def version(domain: str) -> str | None:
        try:
            return str((await async_get_integration(hass, domain)).version)
        except Exception:  # noqa: BLE001
            return None

    campaign = entry.runtime_data.campaign
    summary = campaign.summary()
    for key in ("last_error",):
        summary[key] = bool(summary.get(key))
    records = campaign.records.values()
    return {
        "versions": {
            "home_assistant": HA_VERSION,
            DOMAIN: await version(DOMAIN),
            CORE_DOMAIN: await version(CORE_DOMAIN),
        },
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "person_complete": campaign.person.complete,
        "summary": summary,
        "records": {
            "total": len(campaign.records),
            "by_status": dict(Counter(str(r.get("status")) for r in records)),
            "test": sum(1 for r in records if r.get("test")),
            "with_reply": sum(1 for r in records if r.get("reply")),
        },
    }
