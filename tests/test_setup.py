"""Config flow, setup on top of Frieda, entities, websocket commands (admins only), action and diagnostics."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockUser
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.friedafetch_dropit.const import CONF_TEST_MODE, DEFAULT_TEST_MODE
from custom_components.friedafetch_dropit.diagnostics import async_get_config_entry_diagnostics

from .conftest import APPLE_ID, PERSON, setup_core, setup_dropit

DOMAIN = "friedafetch_dropit"


async def test_config_flow(hass: HomeAssistant) -> None:
    core = await setup_core(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"account": core.entry_id})
    assert result["step_id"] == "person"
    bad = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**PERSON, "full_name": " ", "emails": "kein-mail", "address": "x" * 600}
    )
    assert bad["errors"] == {"full_name": "required", "emails": "bad_email", "address": "too_long"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], PERSON)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"account": core.entry_id}
    assert result["options"]["test_mode"] is False  # letters go to the companies; test mode is optional
    assert result["options"]["address"] == "Heidestraße 17\n51147 Köln"
    await hass.async_block_till_done()
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert again["type"] is FlowResultType.ABORT and again["reason"] == "already_configured"


async def test_config_flow_without_frieda(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "no_frieda"


async def test_test_mode_is_an_option_and_off_by_default(
    hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock
) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, test_mode=False)
    assert entry.runtime_data.campaign.live
    old = {k: v for k, v in entry.options.items() if k != "test_mode"}
    assert not old.get(CONF_TEST_MODE, DEFAULT_TEST_MODE)  # an entry from 0.2 or before (no option) sends for real
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert flow["type"] is FlowResultType.MENU
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sending"})
    result = await hass.config_entries.options.async_configure(flow["flow_id"], {"test_mode": True, "daily_limit": 10})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["test_mode"] is True and entry.options["daily_limit"] == 10
    assert not entry.runtime_data.campaign.live

    assert entry.options["full_name"] == PERSON["full_name"]  # the other options stay


async def test_setup_entities_and_action(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, region_us=False)
    registry = er.async_get(hass)
    entities = {e.translation_key: e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert set(entities) == {"open", "todo", "done", "queued", "start_round", "tasks"}
    response = await hass.services.async_call(DOMAIN, "start_round", {}, blocking=True, return_response=True)
    assert response["results"][0]["queued"] > 200
    await hass.async_block_till_done()
    assert int(hass.states.get(entities["queued"]).state) == response["results"][0]["queued"]
    campaign = entry.runtime_data.campaign
    await campaign.async_tick(datetime(2027, 1, 4, 12, tzinfo=dt_util.get_default_time_zone()))
    assert sent.await_count == 1
    assert sent.await_args.kwargs["to"] == [APPLE_ID]  # test mode: to the Frieda account itself
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_read_only_frieda_account_blocks_sending(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    core = await setup_core(hass, read_only=True)
    entry = await setup_dropit(hass, core)
    assert entry.runtime_data.campaign.summary()["blocked"] == "read_only"


async def test_websocket(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, sent: AsyncMock, inbox: AsyncMock
) -> None:
    core = await setup_core(hass)
    await setup_dropit(hass, core, region_us=False)
    ws = await hass_ws_client(hass)

    async def call(**msg: Any) -> dict[str, Any]:
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    state = await call(type=f"{DOMAIN}/state")
    assert state["success"] and state["result"]["summary"]["live"] is False
    rows = state["result"]["rows"]
    broker = next(r for r in rows if r["email"])
    letter = await call(type=f"{DOMAIN}/letter", broker=broker["id"])
    assert letter["success"] and "Erika Mustermann" in letter["result"]["body"]
    assert (await call(type=f"{DOMAIN}/round", brokers=[broker["id"]]))["result"] == {"queued": 1}
    marked = await call(type=f"{DOMAIN}/mark", broker=broker["id"], action="exclude")
    assert marked["result"] == {"status": "excluded"}
    refused = await call(type=f"{DOMAIN}/push", broker=broker["id"])  # excluded: no letter
    assert not refused["success"] and refused["error"]["code"] == "dropit_error"
    other = next(r for r in rows if r["email"] and r["id"] != broker["id"])
    pushed = await call(type=f"{DOMAIN}/push", broker=other["id"])
    assert pushed["success"] and pushed["result"]["status"] in ("sent", "queued")
    wrong = await call(type=f"{DOMAIN}/mark", broker="nope", action="exclude")
    assert not wrong["success"] and wrong["error"]["code"] == "dropit_error"
    bad = await call(type=f"{DOMAIN}/mark", broker=broker["id"], action="delete_everything")
    assert not bad["success"]
    assert (await call(type=f"{DOMAIN}/scan"))["success"]


async def test_websocket_needs_admin(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_admin_user: MockUser,
    sent: AsyncMock,
    inbox: AsyncMock,
) -> None:
    core = await setup_core(hass)
    await setup_dropit(hass, core)
    hass_admin_user.groups = []
    ws = await hass_ws_client(hass)
    for msg in (
        {"type": f"{DOMAIN}/state"},
        {"type": f"{DOMAIN}/round"},
        {"type": f"{DOMAIN}/push", "broker": "x"},
        {"type": f"{DOMAIN}/letter", "broker": "x"},
    ):
        await ws.send_json_auto_id(msg)
        result = await ws.receive_json()
        assert not result["success"] and result["error"]["code"] == "unauthorized"


async def test_diagnostics_hide_the_person(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, former_addresses="Alte Gasse 1")
    campaign = entry.runtime_data.campaign
    campaign.start_round()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = repr(diag)
    for secret in ("Erika", "Heidestraße", "Alte Gasse", "erika@example.org", APPLE_ID, core.entry_id):
        assert secret not in text, secret
    assert diag["person_complete"] is True
    assert diag["records"]["by_status"]["queued"] > 0


async def test_two_accounts_in_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, sent: AsyncMock, inbox: AsyncMock
) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: PLC0415

    first = await setup_core(hass)
    second = MockConfigEntry(
        domain="friedafetch",
        title="zweit@icloud.com",
        unique_id="zweit@icloud.com",
        data={"apple_id": "zweit@icloud.com", "app_password": "abcd-efgh-ijkl-mnop"},
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    one = await setup_dropit(hass, first)
    two = await setup_dropit(hass, second)
    ws = await hass_ws_client(hass)

    async def call(**msg: Any) -> dict[str, Any]:
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    state = (await call(type=f"{DOMAIN}/state", entry_id=two.entry_id))["result"]
    assert state["entry_id"] == two.entry_id
    assert {e["entry_id"] for e in state["entries"]} == {one.entry_id, two.entry_id}
    assert all(e["address"] for e in state["entries"])
    gone = (await call(type=f"{DOMAIN}/state", entry_id="gone"))["result"]
    assert gone["entry_id"] == one.entry_id  # reading falls back to the first account
    broker = next(r for r in state["rows"] if r["email"])
    refused = await call(type=f"{DOMAIN}/push", entry_id="gone", broker=broker["id"])
    assert not refused["success"] and refused["error"]["code"] == "dropit_error"  # never from another account
    assert (await call(type=f"{DOMAIN}/round", entry_id=two.entry_id))["success"]
    assert two.runtime_data.campaign.counts().get("queued")
    assert not one.runtime_data.campaign.counts().get("queued")


async def test_template_commands(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, sent: AsyncMock, inbox: AsyncMock
) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core)
    ws = await hass_ws_client(hass)

    async def call(**msg: Any) -> dict[str, Any]:
        await ws.send_json_auto_id(msg)
        return await ws.receive_json()

    listed = (await call(type=f"{DOMAIN}/templates"))["result"]["templates"]
    assert len(listed) == 6 and all(t["custom"] is None for t in listed)
    body = "Hallo {company},\n\n{identity}\n\n{name}"
    bad = await call(type=f"{DOMAIN}/template_save", key="erasure.de", subject="X", body="ohne Angaben")
    assert not bad["success"] and bad["error"]["code"] == "template_missing_placeholder"
    assert bad["error"]["message"] == "identity"
    preview = (await call(type=f"{DOMAIN}/template_preview", key="erasure.de", subject="X", body=body))["result"]
    assert preview["subject"] == "X [DI-ABC234]" and "Beispiel Daten GmbH" in preview["body"]
    en = await call(type=f"{DOMAIN}/template_preview", key="erasure.en", subject="X", body="{territorial}\n{identity}")
    assert "Article 3(2)" in en["result"]["body"]  # the English example sits outside the EU
    reminder = await call(
        type=f"{DOMAIN}/template_preview", key="reminder.de", subject="Erinnerung", body="{sent_date}"
    )
    assert reminder["result"]["body"] == "04.01.2027"
    saved = (await call(type=f"{DOMAIN}/template_save", key="erasure.de", subject="X", body=body))["result"]
    assert next(t for t in saved["templates"] if t["key"] == "erasure.de")["custom"]["subject"] == "X"
    campaign = entry.runtime_data.campaign
    await campaign.async_flush()
    # stored and read back (a stored template that is no longer valid is dropped)
    campaign.templates["access.de"] = {"subject": "x", "body": "kein Block"}
    await campaign.async_flush()
    await campaign.async_load()
    assert set(campaign.templates) == {"erasure.de"}
    assert campaign.letter(next(iter(campaign.rows()))["id"]).subject  # letters still render
    reset = (await call(type=f"{DOMAIN}/template_reset", key="erasure.de"))["result"]
    assert all(t["custom"] is None for t in reset["templates"])
    assert not (await call(type=f"{DOMAIN}/template_reset", key="nope"))["success"]


async def test_sending_settings_from_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, sent: AsyncMock, inbox: AsyncMock
) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, live=False)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/sending", "entry_id": entry.entry_id, "daily_limit": 35, "test_mode": False}
    )
    result = await ws.receive_json()
    assert result["success"] and result["result"] == {"daily_limit": 35, "test_mode": False}
    await hass.async_block_till_done()
    assert entry.options["daily_limit"] == 35 and entry.options["test_mode"] is False and "live" not in entry.options
    assert entry.runtime_data.campaign.daily_limit == 35 and entry.runtime_data.campaign.live
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/sending", "entry_id": entry.entry_id, "daily_limit": 51, "test_mode": True}
    )
    assert not (await ws.receive_json())["success"]  # above the hard maximum


async def test_reading_a_reply_needs_one(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, sent: AsyncMock, inbox: AsyncMock
) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/reply", "entry_id": entry.entry_id, "broker": "da-adtech"})
    result = await ws.receive_json()
    assert not result["success"] and "No reply" in result["error"]["message"]


async def test_button_and_tasks_need_admin(
    hass: HomeAssistant, hass_admin_user: MockUser, hass_read_only_user: MockUser, sent: AsyncMock, inbox: AsyncMock
) -> None:
    """Entity actions are open to every user: the button and ticking off a task check for an admin themselves."""
    from homeassistant.core import Context  # noqa: PLC0415
    from homeassistant.exceptions import Unauthorized  # noqa: PLC0415

    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, region_us=False)
    campaign = entry.runtime_data.campaign
    registry = er.async_get(hass)
    entities = {e.translation_key: e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    broker = next(b for b in campaign.scope() if b.email)
    campaign.mark(broker.id, "action")
    campaign.records[broker.id]["reply"] = {"subject": "Ihre Anfrage zu Erika Mustermann"}
    await hass.async_block_till_done()

    reader = Context(user_id=hass_read_only_user.id)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "button", "press", {"entity_id": entities["start_round"]}, blocking=True, context=reader
        )
    assert campaign.summary()["queued"] == 0
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "todo",
            "update_item",
            {"entity_id": entities["tasks"], "item": broker.id, "status": "completed"},
            blocking=True,
            context=reader,
        )
    assert campaign.status(broker.id) == "action"

    # every user can read the list: the company, never the subject of its reply
    todo = hass.data["entity_components"]["todo"].get_entity(entities["tasks"])
    assert all("Erika" not in (item.description or "") for item in todo.todo_items)

    admin = Context(user_id=hass_admin_user.id)
    await hass.services.async_call(
        "todo",
        "update_item",
        {"entity_id": entities["tasks"], "item": broker.id, "status": "completed"},
        blocking=True,
        context=admin,
    )
    assert campaign.status(broker.id) == "done"
    await hass.services.async_call(
        "button", "press", {"entity_id": entities["start_round"]}, blocking=True, context=admin
    )
    assert campaign.summary()["queued"] > 0
