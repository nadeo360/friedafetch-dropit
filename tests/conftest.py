"""Shared fixtures: a loaded Frieda account to attach Drop It to, and a mail account that only records."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.friedafetch_dropit.catalog import Catalog

pytest_plugins = "pytest_homeassistant_custom_component"

APPLE_ID = "test@icloud.com"
APP_PASSWORD = "abcd-efgh-ijkl-mnop"
PERSON = {
    "full_name": "Erika Mustermann",
    "address": "Heidestraße 17\n51147 Köln",
    "former_addresses": "",
    "emails": "erika@example.org",
    "country": "de",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    return


@pytest.fixture(autouse=True)
def no_network() -> Generator[None]:
    """Frieda's CalDAV discovery, contacts, the unread count and the folder list succeed without network."""
    with (
        patch(
            "custom_components.friedafetch.caldav_client.ICloudCalDav.async_discover",
            new_callable=AsyncMock,
            return_value="https://p01-caldav.icloud.com/1/calendars/",
        ),
        patch("custom_components.friedafetch.carddav_client.ICloudCardDav.async_search", AsyncMock(return_value=[])),
        patch("custom_components.friedafetch.mail.ICloudMail.async_search_uids", AsyncMock(return_value=[])),
        # the reply scan lists the folders first; unpatched, it would try a real IMAP login
        patch(
            "custom_components.friedafetch.mail.ICloudMail.async_mailboxes",
            AsyncMock(return_value=[{"name": "INBOX", "special_use": None}]),
        ),
    ):
        yield


@pytest.fixture
def sent() -> Generator[AsyncMock]:
    """Every letter that would leave through SMTP."""
    with patch(
        "custom_components.friedafetch.mail.ICloudMail.async_send", AsyncMock(return_value={"message_id": "<x>"})
    ) as send:
        yield send


@pytest.fixture
def inbox() -> Generator[AsyncMock]:
    with patch("custom_components.friedafetch.mail.ICloudMail.async_search", AsyncMock(return_value=[])) as search:
        yield search


def core_entry(**options: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain="friedafetch",
        title=APPLE_ID,
        unique_id=APPLE_ID,
        data={"apple_id": APPLE_ID, "app_password": APP_PASSWORD},
        options=options,
    )


async def setup_core(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    entry = core_entry(**options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def setup_dropit(hass: HomeAssistant, core: MockConfigEntry, **options: Any) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain="friedafetch_dropit",
        title="Drop It (test)",
        unique_id=core.entry_id,
        data={"account": core.entry_id},
        options={**PERSON, "test_mode": True, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class FakeMail:
    """Stands in for Frieda's ICloudMail in the unit tests of the campaign."""

    def __init__(self, address: str = "me@icloud.com") -> None:
        self.from_address = address
        self.sent: list[dict[str, Any]] = []
        self.inbox: list[dict[str, Any]] = []
        self.bodies: dict[int, str] = {}
        self.headers: dict[int, str] = {}
        self.fail: Exception | None = None

    async def async_send(self, *, to: list[str], subject: str, body: str, **_: Any) -> dict[str, Any]:
        if self.fail:
            raise self.fail
        self.sent.append({"to": to, "subject": subject, "body": body})
        return {"message_id": f"<{len(self.sent)}@x>"}

    async def async_search(self, mailbox: str = "INBOX", **_: Any) -> list[dict[str, Any]]:
        return [m for m in self.inbox if m.get("mailbox", "INBOX") == mailbox]

    folders = [
        {"name": "INBOX", "special_use": None, "virtual": False},
        {"name": "Junk", "special_use": "junk", "virtual": False},
        {"name": "Deleted Messages", "special_use": "trash", "virtual": False},
        {"name": "Sent Messages", "special_use": "sent", "virtual": False},
        {"name": "Drafts", "special_use": "drafts", "virtual": False},
        {"name": "Notes", "special_use": None, "virtual": False},
        {"name": "Shop", "special_use": None, "virtual": False},
    ]

    async def async_mailboxes(self) -> list[dict[str, Any]]:
        return self.folders

    async def async_get_message(self, mailbox: str, uid: int, **_: Any) -> dict[str, Any]:
        found = next((m for m in self.inbox if m["uid"] == uid and m.get("mailbox", "INBOX") == mailbox), None)
        if found is None and uid not in self.bodies:
            raise LookupError("no such message")
        return {
            **(found or {}),
            "body": self.bodies.get(uid, ""),
            "raw_headers": self.headers.get(uid, ""),
            "attachments": [{"filename": "Bestaetigung.pdf"}] if found else [],
        }

    async def async_fetch_raw(self, mailbox: str, uid: int) -> tuple[Any, Any]:
        from email.message import Message  # noqa: PLC0415

        await self.async_get_message(mailbox, uid)  # raises like Frieda for a message that is gone
        msg = Message()
        for line in self.headers.get(uid, "").splitlines():
            name, _, value = line.partition(":")
            msg[name.strip()] = value.strip()
        return None, msg

    def reply(
        self, uid: int, sender: str, subject: str, date: str = "2027-01-10T10:00:00+01:00", mailbox: str = "INBOX"
    ) -> None:
        self.inbox.append(
            {
                "uid": uid,
                "mailbox": mailbox,
                "subject": subject,
                "from": [{"name": "", "email": sender}],
                "date": date,
                "message_id": f"<reply-{uid}@x>",
            }
        )


SMALL_CATALOG = {
    "version": "2026.12.13",
    "sources": {},
    "brokers": [
        {
            "id": "da-acme",
            "name": "ACME Adressen GmbH",
            "email": "datenschutz@acme.example",
            "countries": ["de"],
            "region": "eu",
            "categories": ["addresses"],
        },
        {
            "id": "da-adtech",
            "name": "AdTech Ltd",
            "email": "privacy@adtech.example",
            "countries": ["all"],
            "region": "eu",
            "categories": ["ads"],
        },
        {
            "id": "da-gb-only",
            "name": "UK Lists",
            "email": "dpo@uklists.example",
            "countries": ["gb"],
            "region": "eu",
            "categories": ["addresses"],
        },
        {
            "id": "da-credit",
            "name": "Auskunftei AG",
            "email": "datenschutz@auskunftei.example",
            "countries": ["de"],
            "region": "eu",
            "categories": ["credit"],
        },
        {
            "id": "da-formonly",
            "name": "Formular GmbH",
            "email": "",
            "webform": "https://form.example/privacy",
            "countries": ["de"],
            "region": "eu",
            "categories": ["ads"],
        },
        {
            "id": "ca-1",
            "name": "People Finder Inc.",
            "email": "privacy@peoplefinder.example",
            "region": "us",
            "categories": ["broker"],
        },
    ],
}


@pytest.fixture
def catalog() -> Catalog:
    return Catalog(SMALL_CATALOG)
