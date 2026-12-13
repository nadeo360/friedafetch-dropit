"""The to-do list, the English letters, the other option steps, removal and robustness of the reply scan."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.todo import TodoItem, TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from hypothesis import given, settings
from hypothesis import strategies as st

from custom_components.friedafetch_dropit.campaign import Campaign, CampaignError
from custom_components.friedafetch_dropit.catalog import Catalog
from custom_components.friedafetch_dropit.letters import Person, complaint_draft, find_refs, reminder_letter

from .conftest import PERSON, FakeMail, setup_core, setup_dropit

DOMAIN = "friedafetch_dropit"


async def test_todo_list_settles_tasks(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    hass.config.language = "de"
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core, region_us=False)
    campaign = entry.runtime_data.campaign
    form_only = (
        next(b.id for b in campaign.scope() if not b.email) if any(not b.email for b in campaign.scope()) else None
    )
    broker = next(b for b in campaign.scope() if b.email)
    campaign.mark(broker.id, "action")
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    todo_id = next(
        e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id) if e.domain == "todo"
    )
    entity = hass.data["entity_components"]["todo"].get_entity(todo_id)
    items = {i.uid: i for i in entity.todo_items}
    assert broker.id in items and "braucht etwas" in items[broker.id].summary
    if form_only:
        assert form_only not in items  # only after a round turns it into a task
    await entity.async_update_todo_item(TodoItem(uid=broker.id, status=TodoItemStatus.COMPLETED))
    assert campaign.status(broker.id) == "done" and campaign.records[broker.id]["outcome"] == "manual"
    with pytest.raises(HomeAssistantError):
        await entity.async_update_todo_item(TodoItem(uid=broker.id, status=TodoItemStatus.COMPLETED))
    await entity.async_update_todo_item(TodoItem(uid=broker.id, status=TodoItemStatus.NEEDS_ACTION))  # ignored


def test_english_reminder_and_complaint(catalog: Catalog) -> None:
    person = Person.from_options(PERSON)
    broker = catalog.brokers["ca-1"]
    reminder = reminder_letter(broker, person, "de", "DI-ABCDEF", "2027-01-02T10:00:00+01:00")
    assert reminder.language == "en" and "02 January 2027" in reminder.body
    complaint = complaint_draft(broker, person, "DI-ABCDEF", {"sent_at": "kaputt"}, "en")
    assert "Article 77" in complaint.body and "kaputt" in complaint.body


async def test_letters_through_the_campaign(hass: HomeAssistant, catalog: Catalog) -> None:
    c = Campaign(hass, "e1", catalog, FakeMail(), dict(PERSON))
    assert "DI-XXXXXX" in c.letter("da-acme").subject  # preview before anything was sent
    assert "Erinnerung" in c.letter("da-acme", "reminder").subject
    assert c.letter("da-acme", "complaint").language == "de"
    with pytest.raises(CampaignError):
        c.letter("da-acme", "love-letter")
    with pytest.raises(CampaignError):
        c.letter("nope")


async def test_scope_and_person_options(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "scope"})
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"region_eu": True, "region_us": False, "credit_agencies": True, "repeat_months": 0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert all(b.region == "eu" for b in entry.runtime_data.campaign.scope())
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "person"})
    bad = await hass.config_entries.options.async_configure(flow["flow_id"], {**PERSON, "address": ""})
    assert bad["errors"] == {"address": "required"}
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"full_name": "Erika M.", "address": "Neue Straße 2\n50667 Köln", "country": "de"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["full_name"] == "Erika M." and entry.options["emails"] == ""  # a cleared field stays cleared


async def test_removing_the_entry_removes_the_records(hass: HomeAssistant, sent: AsyncMock, inbox: AsyncMock) -> None:
    core = await setup_core(hass)
    entry = await setup_dropit(hass, core)
    entry.runtime_data.campaign.start_round()
    await entry.runtime_data.campaign.async_flush()
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_load() is None


async def test_scan_survives_odd_mails(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = Campaign(hass, "e1", catalog, mail, dict(PERSON))
    noon = datetime(2027, 1, 4, 12, tzinfo=dt_util.get_default_time_zone())
    assert await c.async_scan(noon) == 0  # nothing running: no search at all
    c.start_round(noon, broker_ids=["da-acme"])
    await c.async_tick(noon)
    mail.inbox += [
        {"uid": 1, "subject": None, "from": [], "message_id": None},
        {"uid": 2, "subject": "x", "from": [{}], "message_id": "<2>"},
        {"uid": 3, "subject": "Delivery failure", "from": [{"email": "postmaster@x.example"}], "message_id": "<3>"},
    ]
    mail.bodies[3] = "no reference in here"
    assert await c.async_scan(noon + timedelta(days=1)) == 0
    assert c.status("da-acme") == "sent"


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=300))
def test_find_refs_never_breaks(text: str) -> None:
    for ref in find_refs(text):
        assert ref.startswith("DI-") and len(ref) == 9
