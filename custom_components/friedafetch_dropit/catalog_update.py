"""Keeping the broker list current: check the two sources, show what would change, apply only on the user's word.

The shipped list (data/brokers.json) is the start. "Check for an update" downloads both sources from fixed HTTPS
addresses, builds a new list with the same rules as scripts/build_catalog.py and compares it with the current one.
Nothing changes until the user applies the result in the panel: the recipients of letters only ever come from a list
the user has seen the changes of. The applied list is kept in .storage and shared by all Drop It entries.
"""

from __future__ import annotations

import io
import logging
import re
import tarfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import catalog_build
from .catalog import Catalog
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

DATA_CATALOG = f"{DOMAIN}_catalog"
DATA_LISTS = f"{DOMAIN}_lists"
STORE_KEY = f"{DOMAIN}.catalog"
MAX_DOWNLOAD = 20 * 1024 * 1024  # both sources are well below 2 MB today
MAX_RECORD = 256 * 1024
MIN_BROKERS = 300  # a much shorter list means a broken source, not 500 companies gone
MAX_CHANGES_SHOWN = 50
_COMPANY_FILE = re.compile(r"^[^/]+/companies/[A-Za-z0-9._-]+\.json$")


class CatalogUpdateError(Exception):
    """The sources could not be read or gave an implausible list; ``code`` names why (for the panel)."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class Lists:
    """The list in use, where it came from, and an update waiting for the user's decision."""

    store: Store[dict[str, Any]]
    source: str = "bundled"  # or "updated"
    applied: str | None = None
    checked: str | None = None
    pending: dict[str, Any] | None = None  # {"catalog": ..., "diff": ...}
    stored: dict[str, Any] = field(default_factory=dict)


async def async_catalog(hass: HomeAssistant) -> Catalog:
    """The list in use (loaded once per start): the applied update if it is newer than the shipped list."""
    catalog = hass.data.get(DATA_CATALOG)
    if catalog is not None:
        return catalog
    lists = _lists(hass)
    bundled = await hass.async_add_executor_job(Catalog.load)
    data = await lists.store.async_load() or {}
    lists.stored = data
    lists.checked = data.get("checked")
    stored = data.get("catalog")
    catalog = bundled
    if isinstance(stored, dict) and str(stored.get("version") or "") >= bundled.version:
        try:
            catalog = Catalog(stored)
            lists.source = "updated"
            lists.applied = data.get("applied")
        except (KeyError, TypeError, ValueError):
            _LOGGER.warning("The stored broker list is damaged; using the shipped one")
    hass.data[DATA_CATALOG] = catalog
    return catalog


def _lists(hass: HomeAssistant) -> Lists:
    lists = hass.data.get(DATA_LISTS)
    if lists is None:
        lists = hass.data[DATA_LISTS] = Lists(store=Store(hass, 1, STORE_KEY))
    return lists


def info(hass: HomeAssistant) -> dict[str, Any]:
    catalog: Catalog | None = hass.data.get(DATA_CATALOG)
    lists = _lists(hass)
    return {
        "version": catalog.version if catalog else None,
        "brokers": len(catalog.brokers) if catalog else 0,
        "source": lists.source,
        "applied": lists.applied,
        "checked": lists.checked,
        "sources": catalog_build.SOURCES,
        "pending": lists.pending["diff"] if lists.pending else None,
    }


async def _download(hass: HomeAssistant, url: str) -> bytes:
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
            if resp.status != 200:
                raise CatalogUpdateError("download", f"{url}: HTTP {resp.status}")
            data = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                data.extend(chunk)
                if len(data) > MAX_DOWNLOAD:
                    raise CatalogUpdateError("too_big", url)
            return bytes(data)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise CatalogUpdateError("download", f"{url}: {err}") from err


def _company_files(tarball: bytes) -> list[bytes]:
    """The company records out of the source archive, read in memory (nothing is written to disk)."""
    out = []
    try:
        with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as archive:
            for member in archive:
                if not member.isfile() or member.size > MAX_RECORD or not _COMPANY_FILE.match(member.name):
                    continue
                handle = archive.extractfile(member)
                if handle is not None:
                    out.append(handle.read())
    except (tarfile.TarError, OSError, EOFError) as err:
        raise CatalogUpdateError("bad_archive", str(err)) from err
    return out


def _build(tarball: bytes, csv_bytes: bytes, now: datetime) -> dict[str, Any]:
    files = _company_files(tarball)
    catalog = catalog_build.build(files, csv_bytes.decode("utf-8-sig", errors="replace"), now)
    if len(catalog["brokers"]) < MIN_BROKERS:
        raise CatalogUpdateError("too_few", str(len(catalog["brokers"])))
    return catalog


def diff(old: Catalog, new: dict[str, Any], keep: set[str]) -> dict[str, Any]:
    """What applying ``new`` would change. Brokers with requests (``keep``) stay even when a source drops them."""
    new_ids = {b["id"]: b for b in new["brokers"]}
    added = sorted((b for i, b in new_ids.items() if i not in old.brokers), key=lambda b: b["name"].lower())
    removed = sorted(
        (b for i, b in old.brokers.items() if i not in new_ids and i not in keep), key=lambda b: b.name.lower()
    )
    changes = []
    for broker_id, b in new_ids.items():
        current = old.brokers.get(broker_id)
        if current is None:
            continue
        for key in ("email", "webform"):
            if (getattr(current, key) or "") != (b.get(key) or ""):
                changes.append(
                    {"id": broker_id, "name": b["name"], "field": key, "old": getattr(current, key), "new": b.get(key)}
                )
    changes.sort(key=lambda c: c["name"].lower())
    return {
        "version": new["version"],
        "brokers": len(new["brokers"]) + len([i for i in keep if i not in new_ids and i in old.brokers]),
        "added": len(added),
        "removed": len(removed),
        "changed": len(changes),
        "kept": sorted(i for i in keep if i not in new_ids and i in old.brokers),
        "added_names": [b["name"] for b in added[:MAX_CHANGES_SHOWN]],
        "removed_names": [b.name for b in removed[:MAX_CHANGES_SHOWN]],
        "changes": changes[:MAX_CHANGES_SHOWN],
    }


def _with_records(hass: HomeAssistant) -> set[str]:
    """Brokers some Drop It entry has a request for: they never drop out of the list."""
    keep: set[str] = set()
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        keep.update(entry.runtime_data.campaign.records)
    return keep


async def async_check(hass: HomeAssistant) -> dict[str, Any]:
    """Download both sources, build a new list and keep it as pending. Returns the changes."""
    catalog = await async_catalog(hass)
    lists = _lists(hass)
    tarball = await _download(hass, catalog_build.DATENANFRAGEN_TARBALL)
    csv_bytes = await _download(hass, catalog_build.CPPA_CSV)
    now = dt_util.utcnow()
    new = await hass.async_add_executor_job(_build, tarball, csv_bytes, now)
    result = diff(catalog, new, _with_records(hass))
    lists.checked = now.isoformat()
    nothing = not (result["added"] or result["removed"] or result["changed"])
    lists.pending = None if nothing else {"catalog": new, "diff": result}
    await lists.store.async_save({**lists.stored, "checked": lists.checked})
    lists.stored = {**lists.stored, "checked": lists.checked}
    return {**result, "nothing": nothing}


async def async_apply(hass: HomeAssistant) -> dict[str, Any]:
    """Use the pending list from now on (all entries). Brokers with requests are carried over from the old list."""
    lists = _lists(hass)
    if not lists.pending:
        raise CatalogUpdateError("nothing_pending")
    old = await async_catalog(hass)
    new = dict(lists.pending["catalog"])
    ids = {b["id"] for b in new["brokers"]}
    carried = [old.brokers[i].as_stored() for i in sorted(_with_records(hass)) if i not in ids and i in old.brokers]
    new["brokers"] = [*new["brokers"], *carried]
    catalog = Catalog(new)
    applied = dt_util.utcnow().isoformat()
    lists.stored = {**lists.stored, "catalog": new, "applied": applied}
    await lists.store.async_save(lists.stored)
    hass.data[DATA_CATALOG] = catalog
    lists.source, lists.applied, lists.pending = "updated", applied, None
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        entry.runtime_data.campaign.use_catalog(catalog)
    _LOGGER.info("Broker list %s applied (%d companies)", catalog.version, len(catalog.brokers))
    return info(hass)


def discard(hass: HomeAssistant) -> dict[str, Any]:
    _lists(hass).pending = None
    return info(hass)
