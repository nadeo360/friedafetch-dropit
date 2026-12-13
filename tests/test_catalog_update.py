"""Updating the broker list: download, compare, apply only on the user's word."""

from __future__ import annotations

import io
import json
import tarfile
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.friedafetch_dropit import catalog_build, catalog_update
from custom_components.friedafetch_dropit.catalog import Catalog

from .conftest import setup_core, setup_dropit

DOMAIN = "friedafetch_dropit"
CSV_HEAD = (
    "Broker ID,Data broker name:,Doing Business As (DBA):,Data broker primary website:,"
    "Data broker primary contact email address:,"
    "Data broker's primary website that contains details on how consumers can exercise their rights:\n"
)


def company(slug: str, name: str, email: str, cats: list[str] | None = None) -> dict[str, Any]:
    return {
        "slug": slug,
        "name": name,
        "email": email,
        "categories": cats or ["addresses"],
        "relevant-countries": ["de"],
    }


def tarball(companies: list[dict[str, Any]], extra: dict[str, bytes] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        files = {f"data-master/companies/{c['slug']}.json": json.dumps(c).encode() for c in companies}
        files.update(extra or {})
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def current(hass: HomeAssistant) -> Catalog:
    return hass.data[catalog_update.DATA_CATALOG]


@pytest.fixture
def few() -> Any:
    with patch.object(catalog_update, "MIN_BROKERS", 1):
        yield


async def test_build_reads_only_company_records() -> None:
    data = tarball(
        [company("acme", "ACME", "dpo@acme.example"), company("shop", "Shop", "x@shop.example", ["commerce"])],
        {"data-master/companies/../../evil.json": b"{}", "data-master/README.md": b"x"},
    )
    files = catalog_update._company_files(data)
    assert len(files) == 2  # the shop is read but filtered by category later; odd paths are never read
    built = catalog_build.build(files, CSV_HEAD + "7,Finder Inc.,,finder.example,privacy@finder.example,\n")
    assert [b["id"] for b in built["brokers"]] == ["da-acme", "ca-7"]
    with pytest.raises(catalog_update.CatalogUpdateError) as err:
        catalog_update._company_files(b"not a tarball")
    assert err.value.code == "bad_archive"


async def test_check_and_apply(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    aioclient_mock: AiohttpClientMocker,
    sent: AsyncMock,
    inbox: AsyncMock,
    few: None,
) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core)
    campaign = entry.runtime_data.campaign
    old = current(hass)
    assert old.version and len(old.brokers) > 800  # the shipped list
    known = next(b for b in old.brokers.values() if b.source == "datenanfragen" and b.email)
    running = next(b for b in old.brokers.values() if b.source == "cppa" and b.email)
    campaign.mark(running.id, "resend")  # a request runs: this broker must stay
    slug = known.id.removeprefix("da-")
    aioclient_mock.get(
        catalog_build.DATENANFRAGEN_TARBALL,
        content=tarball(
            [
                company(slug, known.name, "neu@" + known.domain),
                company("brandneu", "Brandneu GmbH", "dpo@brandneu.example"),
            ]
        ),
    )
    aioclient_mock.get(
        catalog_build.CPPA_CSV, text=CSV_HEAD + "7,Finder Inc.,,finder.example,privacy@finder.example,\n"
    )
    ws = await hass_ws_client(hass)

    async def call(**msg: Any) -> dict[str, Any]:
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    info = (await call(type=f"{DOMAIN}/catalog"))["result"]
    assert info["source"] == "bundled" and info["pending"] is None and info["brokers"] == len(old.brokers)
    assert not (await call(type=f"{DOMAIN}/catalog_apply"))["success"]  # nothing checked yet
    checked = (await call(type=f"{DOMAIN}/catalog_check"))["result"]
    pending = checked["pending"]
    assert pending["added"] == 2 and "Brandneu GmbH" in pending["added_names"]  # Brandneu and Finder
    assert pending["changed"] == 1 and pending["changes"][0]["new"] == "neu@" + known.domain
    assert pending["kept"] == [running.id] and pending["removed"] == len(old.brokers) - 2
    assert current(hass) is old  # nothing applied yet
    applied = (await call(type=f"{DOMAIN}/catalog_apply"))["result"]
    assert applied["source"] == "updated" and applied["pending"] is None and applied["brokers"] == 4
    new = current(hass)
    assert campaign.catalog is new and new.get(running.id) is not None  # carried over
    assert new.get(known.id).email == "neu@" + known.domain
    # after a restart the applied list is used
    hass.data.pop(catalog_update.DATA_CATALOG)
    hass.data.pop(catalog_update.DATA_LISTS)
    hass.data.pop(catalog_update.DATA_CATALOG, None)
    reloaded = await catalog_update.async_catalog(hass)
    assert len(reloaded.brokers) == 4 and catalog_update.info(hass)["source"] == "updated"
    # the same sources again: nothing to apply
    again = (await call(type=f"{DOMAIN}/catalog_check"))["result"]
    assert again["result"]["nothing"] and again["pending"] is None
    assert (await call(type=f"{DOMAIN}/catalog_discard"))["success"]


async def test_check_errors(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    aioclient_mock: AiohttpClientMocker,
    sent: AsyncMock,
    inbox: AsyncMock,
) -> None:
    core = await setup_core(hass)
    await setup_dropit(hass, core)
    ws = await hass_ws_client(hass)
    aioclient_mock.get(catalog_build.DATENANFRAGEN_TARBALL, status=503)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/catalog_check"})
    result = await ws.receive_json()
    assert not result["success"] and result["error"]["code"] == "catalog_download"
    aioclient_mock.clear_requests()
    aioclient_mock.get(catalog_build.DATENANFRAGEN_TARBALL, content=tarball([company("a", "A", "a@a.example")]))
    aioclient_mock.get(catalog_build.CPPA_CSV, text=CSV_HEAD)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/catalog_check"})
    result = await ws.receive_json()
    assert result["error"]["code"] == "catalog_too_few"  # a broken source never replaces the list
    with patch.object(catalog_update, "MAX_DOWNLOAD", 10):
        with pytest.raises(catalog_update.CatalogUpdateError) as err:
            await catalog_update._download(hass, catalog_build.DATENANFRAGEN_TARBALL)
    assert err.value.code == "too_big"


async def test_damaged_or_older_stored_list(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    hass_storage[catalog_update.STORE_KEY] = {
        "version": 1,
        "data": {"catalog": {"version": "1999.01.01", "brokers": []}},
    }
    catalog = await catalog_update.async_catalog(hass)
    assert len(catalog.brokers) > 800 and catalog_update.info(hass)["source"] == "bundled"
    hass.data.pop(catalog_update.DATA_CATALOG)
    hass.data.pop(catalog_update.DATA_LISTS)
    hass_storage[catalog_update.STORE_KEY] = {
        "version": 1,
        "data": {"catalog": {"version": "2999.01.01", "brokers": [{}]}},
    }
    catalog = await catalog_update.async_catalog(hass)
    assert len(catalog.brokers) > 800  # damaged: the shipped list
