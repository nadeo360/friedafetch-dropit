"""The requests: queue, test mode, limits, deadlines, replies, bounces and the user's decisions."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.friedafetch_dropit.campaign import Campaign, CampaignError, add_months
from custom_components.friedafetch_dropit.catalog import Catalog

from .conftest import PERSON, FakeMail

NOON = datetime(2027, 1, 4, 12, 0)


@pytest.fixture(autouse=True)
def _noon(hass: HomeAssistant) -> None:
    """Noon in the time zone of the test instance (letters leave only by day)."""
    global NOON  # noqa: PLW0603
    NOON = datetime(2027, 1, 4, 12, 0, tzinfo=dt_util.get_default_time_zone())


def make(hass: HomeAssistant, catalog: Catalog, mail: FakeMail | None = None, **opts: Any) -> Campaign:
    # the tests run in test mode unless they ask for live=True
    opts.setdefault("test_mode", not opts.pop("live", False))
    return Campaign(hass, "e1", catalog, mail or FakeMail(), {**PERSON, **opts})


async def send_all(c: Campaign, now: datetime, n: int = 20) -> list[str]:
    out = []
    for i in range(n):
        sent = await c.async_tick(now + timedelta(minutes=3 * i))
        if sent:
            out.append(sent)
    return out


def test_add_months() -> None:
    assert add_months(datetime(2027, 1, 31), 1) == datetime(2027, 2, 28)
    assert add_months(datetime(2028, 1, 31), 1) == datetime(2028, 2, 29)
    assert add_months(datetime(2027, 11, 15), 3) == datetime(2028, 2, 15)


async def test_round_queues_scope_and_test_mode_sends_to_me(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    assert c.start_round(NOON) == 3  # acme, adtech, people finder; the form-only one becomes a task
    assert c.status("da-formonly") == "form"
    assert c.status("da-credit") == "new" and c.status("da-gb-only") == "new"  # out of scope
    sent = await send_all(c, NOON)
    assert sent == ["da-acme", "da-adtech", "ca-1"]
    assert all(m["to"] == ["me@icloud.com"] for m in mail.sent)  # test mode: never to the broker
    assert mail.sent[0]["subject"].startswith("[TEST → datenschutz@acme.example] Antrag auf Löschung")
    assert "Testmodus" in mail.sent[0]["body"] and "Erika Mustermann" in mail.sent[0]["body"]
    record = c.records["da-acme"]
    assert record["status"] == "sent" and record["test"] and record["ref"].startswith("DI-")
    assert record["due_at"].startswith("2027-02-04")
    assert c.start_round(NOON) == 0  # nothing new while requests run


async def test_live_mode_sends_to_the_broker_and_forgets_tests(hass: HomeAssistant, catalog: Catalog) -> None:
    c = make(hass, catalog)
    c.start_round(NOON)
    await send_all(c, NOON)
    await c.async_flush()
    mail = FakeMail()
    live = make(hass, catalog, mail, live=True)
    await live.async_load()
    assert live.records.get("da-acme") is None  # test letters never reached anybody
    assert live.status("da-formonly") == "form"  # not a test record: kept
    live.start_round(NOON)
    await send_all(live, NOON)
    assert mail.sent[0]["to"] == ["datenschutz@acme.example"]
    assert not mail.sent[0]["subject"].startswith("[TEST")


async def test_a_test_round_still_queued_never_goes_out_for_real(hass: HomeAssistant, catalog: Catalog) -> None:
    """A round started in test mode, then test mode switched off: the waiting companies must not get real letters."""
    c = make(hass, catalog)
    assert c.start_round(NOON) == 3
    assert await c.async_tick(NOON)  # one test letter went out, two still wait
    await c.async_flush()
    mail = FakeMail()
    live = make(hass, catalog, mail, live=True)
    await live.async_load()
    assert live.queue() == []
    assert await send_all(live, NOON) == [] and mail.sent == []
    live.start_round(NOON)  # a round started in live mode stays after a restart
    await live.async_flush()
    again = make(hass, catalog, FakeMail(), live=True)
    await again.async_load()
    assert len(again.queue()) == 3


async def test_daily_limit_and_send_hours(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail, daily_limit=2)
    c.start_round(NOON)
    assert len(await send_all(c, NOON)) == 2
    assert c.summary(NOON)["sent_today"] == 2
    night = NOON.replace(hour=23)
    assert await c.async_tick(night + timedelta(days=1)) is None  # nothing at night
    assert await c.async_tick(NOON + timedelta(days=1, minutes=5)) == "ca-1"  # the next day


async def test_nothing_leaves_without_a_person_or_from_a_read_only_account(
    hass: HomeAssistant, catalog: Catalog
) -> None:
    mail = FakeMail()
    c = Campaign(hass, "e1", catalog, mail, {"country": "de"})
    c.start_round(NOON)
    assert await c.async_tick(NOON) is None
    assert c.summary(NOON)["blocked"] == "person_incomplete"
    ro = Campaign(hass, "e2", catalog, mail, dict(PERSON), blocked="read_only")
    ro.start_round(NOON)
    assert await ro.async_tick(NOON) is None and not mail.sent


async def test_deadlines_reminder_and_overdue(hass: HomeAssistant, catalog: Catalog) -> None:
    events = async_capture_events(hass, "friedafetch_dropit_event")
    mail = FakeMail()
    c = make(hass, catalog, mail, region_us=False)
    c.start_round(NOON, broker_ids=["da-acme"])
    await c.async_tick(NOON)
    later = NOON + timedelta(days=32)
    assert await c.async_tick(later) == "da-acme"  # the reminder leaves first
    assert c.status("da-acme") == "reminded"
    assert "Erinnerung" in mail.sent[-1]["subject"]
    assert c.records["da-acme"]["ref"] in mail.sent[-1]["subject"]  # same reference
    await c.async_tick(later + timedelta(days=15))
    assert c.status("da-acme") == "overdue"
    await hass.async_block_till_done()
    assert [e.data["type"] for e in events] == ["round_done", "overdue"]
    complaint = c.letter("da-acme", "complaint")
    assert "Art. 77" in complaint.body and complaint.to == ""


async def test_replies_by_reference_and_by_domain(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    ref = c.records["da-acme"]["ref"]
    mail.reply(1, "noreply@helpdesk.example", f"AW: Antrag [{ref}]")  # other domain, but the reference
    mail.reply(2, "privacy@mail.adtech.example", "Your request")  # a subdomain of the broker
    mail.reply(3, "me@icloud.com", f"[TEST → x] Antrag [{c.records['ca-1']['ref']}]")  # my own test letter
    mail.reply(4, "news@shop.example", "Angebote")
    assert await c.async_scan(NOON + timedelta(days=2)) == 2
    assert c.status("da-acme") == "answered" and c.status("da-adtech") == "answered"
    assert c.status("ca-1") == "sent"
    assert c.records["da-acme"]["reply"]["from"] == "noreply@helpdesk.example"
    assert await c.async_scan(NOON + timedelta(days=3)) == 0  # the same mails are not counted twice
    assert {r["id"] for r in c.todo_rows()} == {"da-acme", "da-adtech", "da-formonly"}


async def test_replies_and_bounces_in_the_spam_folder_count(hass: HomeAssistant, catalog: Catalog) -> None:
    """Providers often file the answers of ticket systems as spam: Drop It looks there, too."""
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    mail.reply(
        1, "privacy@zendesk.example", f"[Support Request received] [{c.records['da-acme']['ref']}]", mailbox="Junk"
    )
    mail.reply(2, "postmaster@x.example", "Delivery failure", mailbox="Junk")
    mail.bodies[2] = f"Subject: Erasure request [{c.records['ca-1']['ref']}] 550 unknown user"
    assert await c.async_scan(NOON + timedelta(days=1)) == 2
    # a ticket system's confirmation of receipt: the request keeps running, the confirmation is kept
    assert c.status("da-acme") == "sent" and c.records["da-acme"]["ack"]["mailbox"] == "Junk"
    assert c.status("ca-1") == "failed"


async def test_replies_in_trash_and_own_folders_count_but_not_sent_mail(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    mail.reply(1, "privacy@adtech.example", "Re: your request", mailbox="Deleted Messages")
    mail.reply(2, "datenschutz@acme.example", "AW: Antrag", mailbox="Shop")  # moved there by an inbox rule
    mail.reply(3, "privacy@peoplefinder.example", "Re", mailbox="Sent Messages")  # sent mail is never read
    assert await c._scan_mailboxes() == ["INBOX", "Junk", "Deleted Messages", "Shop"]
    assert await c.async_scan(NOON + timedelta(days=1)) == 2
    assert c.records["da-adtech"]["reply"]["mailbox"] == "Deleted Messages"


async def test_with_an_all_mail_folder_only_that_spam_and_trash(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    mail.folders = [
        {"name": "INBOX", "special_use": None, "virtual": False},
        {"name": "[Gmail]/All Mail", "special_use": "all", "virtual": True},
        {"name": "[Gmail]/Spam", "special_use": "junk", "virtual": False},
        {"name": "[Gmail]/Trash", "special_use": "trash", "virtual": False},
        {"name": "Label", "special_use": None, "virtual": False},
    ]
    c = make(hass, catalog, mail)
    assert await c._scan_mailboxes() == ["[Gmail]/All Mail", "[Gmail]/Spam", "[Gmail]/Trash"]


async def test_without_a_spam_folder_the_inbox_alone(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()

    async def broken() -> list[dict[str, Any]]:
        raise RuntimeError("LIST failed")

    mail.async_mailboxes = broken  # type: ignore[method-assign,assignment]
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    mail.reply(1, "privacy@adtech.example", "Re: your request")
    assert await c.async_scan(NOON + timedelta(days=1)) == 1


async def test_bounce_marks_failed(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    ref = c.records["ca-1"]["ref"]
    mail.reply(9, "MAILER-DAEMON@icloud.com", "Undelivered Mail Returned to Sender")
    mail.bodies[9] = f"... Subject: Erasure request [{ref}] ... 550 no such user"
    assert await c.async_scan(NOON + timedelta(days=1)) == 1
    assert c.status("ca-1") == "failed" and c.records["ca-1"]["error"] == "bounced"


async def test_send_errors_pause_and_fail_after_three_tries(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    mail.fail = RuntimeError("SMTP down")
    c = make(hass, catalog, mail, region_us=False)
    c.start_round(NOON, broker_ids=["da-acme"])
    now = NOON
    for _ in range(3):
        assert await c.async_tick(now) is None
        assert c.summary(now)["blocked"] == "paused"
        now += timedelta(minutes=31)
    assert c.status("da-acme") == "failed"
    mail.fail = None
    assert c.start_round(now, broker_ids=["da-acme"]) == 1  # a failed one can be queued again


async def test_user_decisions_and_repeat(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail, repeat_months=6, region_us=False)
    c.start_round(NOON, broker_ids=["da-acme"])
    await c.async_tick(NOON)
    assert c.mark("da-acme", "done", "deleted", NOON) == "done"
    assert c.records["da-acme"]["next_at"].startswith("2027-07-04")
    assert c.start_round(NOON + timedelta(days=30)) == 1  # acme is not due again yet, adtech is new
    await c.async_tick(NOON + timedelta(days=200))
    assert c.status("da-acme") == "queued"  # repeated on its own after six months
    with pytest.raises(CampaignError):
        c.mark("da-acme", "done", "great")
    with pytest.raises(CampaignError):
        c.mark("nope", "exclude")
    with pytest.raises(CampaignError):
        c.mark("da-formonly", "resend")
    assert c.mark("da-adtech", "exclude") == "excluded"
    assert c.start_round(NOON + timedelta(days=400), broker_ids=["da-adtech"]) == 0
    assert c.mark("da-adtech", "include") == "new"


async def test_rows_and_summary(hass: HomeAssistant, catalog: Catalog) -> None:
    c = make(hass, catalog, credit_agencies=True)
    rows = {r["id"]: r for r in c.rows()}
    assert set(rows) == {"da-acme", "da-adtech", "da-credit", "da-formonly", "ca-1"}
    assert rows["da-credit"]["kind"] == "access"
    s = c.summary(NOON)
    assert s["in_scope"] == 5 and s["live"] is False and s["counts"]["new"] == 5


async def test_push_one_broker_goes_first_and_at_once(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail, daily_limit=3)
    c.start_round(NOON)
    result = await c.async_push("ca-1", NOON)  # last in the round, pushed: out at once
    assert result == {"sent": True, "status": "sent", "waiting": None}
    assert "priority" not in c.records["ca-1"]
    # right after a letter the gap holds the next one back; pushed brokers still go first
    result = await c.async_push("da-adtech", NOON + timedelta(seconds=30))
    assert result == {"sent": False, "status": "queued", "waiting": "gap"}
    assert await c.async_tick(NOON + timedelta(minutes=1)) is None  # the gap also binds the clock
    assert await c.async_tick(NOON + timedelta(minutes=3)) == "da-adtech"
    assert await c.async_tick(NOON + timedelta(minutes=6)) == "da-acme"
    # the daily limit holds even pushed brokers back
    c.mark("da-acme", "done", "deleted", now=NOON + timedelta(minutes=7))
    assert (await c.async_push("da-acme", NOON + timedelta(minutes=9)))["waiting"] == "limit"
    with pytest.raises(CampaignError):
        await c.async_push("ca-1", NOON + timedelta(minutes=10))  # a request is running
    night = NOON.replace(hour=22)
    c2 = make(hass, catalog, FakeMail())
    assert (await c2.async_push("da-acme", night))["waiting"] == "hours"


async def test_queue_order_in_the_summary(hass: HomeAssistant, catalog: Catalog) -> None:
    c = make(hass, catalog)
    c.start_round(NOON)
    assert c.summary(NOON)["queue_next"] == ["da-acme", "da-adtech", "ca-1"]
    c.mark("ca-1", "resend", now=NOON)  # pushed: first
    summary = c.summary(NOON)
    assert summary["queue_next"][0] == "ca-1" and summary["waiting"] is None
    assert c.summary(NOON.replace(hour=23))["waiting"] == "hours"


async def test_reading_a_reply_and_finding_it_again_after_it_was_moved(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    mail.reply(7, "privacy@adtech.example", "Re: your request")
    mail.bodies[7] = "We deleted your data."
    await c.async_scan(NOON + timedelta(days=1))
    read = await c.async_read_reply("da-adtech")
    assert read["body"] == "We deleted your data." and read["attachments"] == ["Bestaetigung.pdf"]
    assert read["from"] == "privacy@adtech.example" and read["mailbox"] == "INBOX"
    # the user files it away: the uid of the scan is gone, the reply is found again by its message id
    moved = mail.inbox.pop()
    mail.inbox.append({**moved, "uid": 42, "mailbox": "Shop"})
    mail.bodies[42] = mail.bodies.pop(7)
    read = await c.async_read_reply("da-adtech")
    assert read["mailbox"] == "Shop" and read["body"] == "We deleted your data."
    assert c.records["da-adtech"]["reply"]["uid"] == 42
    # deleted for good
    mail.inbox.clear()
    mail.bodies.clear()
    with pytest.raises(CampaignError, match="reply_gone"):
        await c.async_read_reply("da-adtech")
    with pytest.raises(CampaignError):
        await c.async_read_reply("da-acme")  # no reply at all


async def test_a_confirmation_of_receipt_keeps_the_request_running(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    ref = c.records["da-adtech"]["ref"]
    mail.reply(11, "support@helpdesk.example", f"[Support Request received] Re: Antrag [{ref}] - Ticket #778899")
    mail.bodies[11] = "This is an automated message. Our team will get back to you."
    assert await c.async_scan(NOON + timedelta(days=1)) == 1
    record = c.records["da-adtech"]
    assert record["status"] == "sent" and record["ack"]["from"] == "support@helpdesk.example"
    assert record["tickets"] == ["778899"] and "reply" not in record
    assert next(r for r in c.rows() if r["id"] == "da-adtech")["ack"]
    # the agent answers later, only with the ticket number in the subject
    mail.reply(12, "agent@helpdesk.example", "Update on ticket #778899")
    mail.bodies[12] = "We have deleted all data about you."
    assert await c.async_scan(NOON + timedelta(days=5)) == 1
    assert record["status"] == "answered" and record["reply"]["suggest"] == "deleted"
    assert (await c.async_read_reply("da-adtech", "ack"))["from"] == "support@helpdesk.example"


async def test_a_second_mail_worded_like_a_confirmation_is_the_answer(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    ref = c.records["da-adtech"]["ref"]
    mail.reply(21, "support@helpdesk.example", f"Request received [{ref}]")
    await c.async_scan(NOON + timedelta(days=1))
    mail.reply(22, "support@helpdesk.example", f"Re: Request received [{ref}]")
    mail.bodies[22] = "Thanks, we looked into it."
    await c.async_scan(NOON + timedelta(days=2))
    assert c.records["da-adtech"]["status"] == "answered"
    assert c.records["da-adtech"]["reply"]["suggest"] is None


async def test_a_reply_that_wants_a_confirmation_needs_the_user(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    mail.reply(31, "privacy@adtech.example", "Your privacy request")
    mail.bodies[31] = "Please verify your email address by clicking the link below."
    await c.async_scan(NOON + timedelta(days=1))
    assert c.records["da-adtech"]["status"] == "action"
    assert c.records["da-adtech"]["reply"]["suggest"] == "verify"


async def test_replies_of_older_versions_are_read_once(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    for key, uid, subject in (("da-adtech", 41, "[Support Request received] Antrag"), ("da-acme", 42, "AW: Antrag")):
        record = c.records[key]
        record["status"] = "answered"
        record["reply"] = {"from": "x@y.example", "subject": subject, "uid": uid, "mailbox": "INBOX"}
        mail.reply(uid, "x@y.example", subject)
    mail.bodies[42] = "Ihre Daten wurden gelöscht."
    await c.async_scan(NOON + timedelta(days=1))
    assert c.status("da-adtech") == "sent" and c.records["da-adtech"]["ack"]["subject"].startswith("[Support")
    assert c.status("da-acme") == "answered" and c.records["da-acme"]["reply"]["suggest"] == "deleted"


async def test_auto_submitted_is_read_from_the_parsed_headers(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    ref = c.records["da-adtech"]["ref"]
    mail.reply(51, "privacy@adtech.example", f"Re: Antrag [{ref}]")
    mail.bodies[51] = "Thanks."
    mail.headers[51] = "Received: x\nAuto-Submitted: auto-replied"
    await c.async_scan(NOON + timedelta(days=1))
    assert c.status("da-adtech") == "sent" and c.records["da-adtech"]["ack"]


async def test_newer_rules_read_open_replies_once_more(hass: HomeAssistant, catalog: Catalog) -> None:
    mail = FakeMail()
    c = make(hass, catalog, mail)
    c.start_round(NOON)
    await send_all(c, NOON)
    record = c.records["da-adtech"]
    record["status"] = "answered"
    record["reply"] = {
        "from": "d@adtech.example",
        "subject": "(T-516) Antrag",
        "uid": 61,
        "mailbox": "INBOX",
        "suggest": None,
    }
    mail.reply(61, "d@adtech.example", "(T-516) Antrag")
    mail.bodies[61] = "Ihre Nachricht ist bei uns eingegangen und wird unter der Ticketnummer T-516 geführt."
    manual = c.records["da-acme"]
    manual["status"] = "action"
    manual["reply"] = {"from": "x@acme.example", "subject": "AW", "uid": 62, "mailbox": "INBOX", "suggest": None}
    await c.async_scan(NOON + timedelta(days=1))
    assert c.status("da-adtech") == "sent" and record["ack"]
    assert c.status("da-acme") == "action"  # put there by the user: left alone
