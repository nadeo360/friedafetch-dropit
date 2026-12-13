"""The requests to the brokers: queue, sending, deadlines, replies and what the user decides.

One record per broker (``records[broker_id]``) holds where its request stands. Letters leave one at a time, only
between SEND_HOURS and at most ``daily_limit`` per 24 hours. In test mode every letter goes to the user's own
address instead of the broker's; switching test mode off forgets those test records, so nothing counts as sent that
never reached a broker.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import classify
from .catalog import Broker, Catalog
from .const import (
    ANSWER_MONTHS,
    CONF_COUNTRY,
    CONF_CREDIT,
    CONF_DAILY_LIMIT,
    CONF_REGION_EU,
    CONF_REGION_US,
    CONF_REPEAT_MONTHS,
    CONF_TEST_MODE,
    DEFAULT_COUNTRY,
    DEFAULT_CREDIT,
    DEFAULT_DAILY_LIMIT,
    DEFAULT_REGION_EU,
    DEFAULT_REGION_US,
    DEFAULT_REPEAT_MONTHS,
    DEFAULT_TEST_MODE,
    DOMAIN,
    EVENT,
    MAX_DAILY_LIMIT,
    OPEN,
    OUTCOMES,
    REMINDER_DAYS,
    SEND_HOURS,
    ST_ACTION,
    ST_ANSWERED,
    ST_DONE,
    ST_EXCLUDED,
    ST_FAILED,
    ST_FORM,
    ST_NEW,
    ST_OVERDUE,
    ST_QUEUED,
    ST_REMIND,
    ST_REMINDED,
    ST_SENT,
    STATUSES,
    STORE_VERSION,
    TODO,
)
from .letters import (
    DEFAULTS,
    PLACEHOLDERS,
    TEMPLATE_KEYS,
    Letter,
    Person,
    TemplateError,
    check_template,
    complaint_draft,
    find_refs,
    new_ref,
    reminder_letter,
    request_letter,
)

_LOGGER = logging.getLogger(__name__)

HISTORY_MAX = 30
SEEN_MAX = 1000
MAX_ATTEMPTS = 3  # a letter that fails this often is marked failed
PAUSE_AFTER_ERROR = timedelta(minutes=30)
MIN_GAP = timedelta(minutes=2)  # never two letters closer together, even when the user pushes single brokers
SCAN_LIMIT = 100
SKIP_SPECIAL = frozenset({"sent", "drafts", "flagged", "important"})  # own mail or views of other folders
SKIP_FOLDERS = frozenset({"Outbox", "Notes", "Sent", "Sent Messages", "Gesendet", "Drafts", "Entwürfe"})
MAX_SCAN_FOLDERS = 60  # one search per folder and scan; enough for any real mailbox
BOUNCE_SENDERS = ("mailer-daemon", "postmaster", "mail-daemon")
# a reply may still come after the reminder or after the user asked for an identity check
REPLY_STATUSES = (*OPEN, ST_OVERDUE, ST_ACTION)


class CampaignError(Exception):
    """A request of the user that cannot be carried out (unknown broker, wrong action)."""


def add_months(moment: datetime, months: int) -> datetime:
    """The same day ``months`` later (the last day of a shorter month)."""
    month = moment.month - 1 + months
    year = moment.year + month // 12
    month = month % 12 + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return moment.replace(year=year, month=month, day=min(moment.day, days[month - 1]))


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat(timespec="seconds") if moment else None


def _parse(value: Any) -> datetime | None:
    return dt_util.parse_datetime(str(value)) if value else None


def signal(entry_id: str) -> str:
    return f"{DOMAIN}_update_{entry_id}"


class Campaign:
    """Everything Drop It does for one Frieda account."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        catalog: Catalog,
        mail: Any,
        options: dict[str, Any],
        *,
        blocked: str | None = None,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.catalog = catalog
        self.mail = mail
        self.options = options
        self.core_blocked = blocked  # "read_only" / "mail_disabled": the Frieda account must not send
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}", private=True)
        self.records: dict[str, dict[str, Any]] = {}
        self.sent_log: list[str] = []
        self.seen: list[str] = []
        self.last_scan: str | None = None
        self.templates: dict[str, dict[str, str]] = {}  # the user's own wording, per kind and language
        self.last_error: str | None = None
        self.paused_until: datetime | None = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------ settings
    @property
    def own_address(self) -> str:
        return str(getattr(self.mail, "from_address", "") or "")

    @property
    def person(self) -> Person:
        return Person.from_options(self.options, self.own_address)

    @property
    def country(self) -> str:
        return str(self.options.get(CONF_COUNTRY) or DEFAULT_COUNTRY)

    @property
    def live(self) -> bool:
        return not self.options.get(CONF_TEST_MODE, DEFAULT_TEST_MODE)

    @property
    def daily_limit(self) -> int:
        return max(1, min(int(self.options.get(CONF_DAILY_LIMIT) or DEFAULT_DAILY_LIMIT), MAX_DAILY_LIMIT))

    @property
    def repeat_months(self) -> int:
        return int(self.options.get(CONF_REPEAT_MONTHS, DEFAULT_REPEAT_MONTHS) or 0)

    def scope(self) -> list[Broker]:
        return self.catalog.in_scope(
            country=self.country,
            eu=bool(self.options.get(CONF_REGION_EU, DEFAULT_REGION_EU)),
            us=bool(self.options.get(CONF_REGION_US, DEFAULT_REGION_US)),
            credit=bool(self.options.get(CONF_CREDIT, DEFAULT_CREDIT)),
        )

    def blocked(self, now: datetime | None = None) -> str | None:
        """Why no letter may leave right now (None: it may)."""
        if self.core_blocked:
            return self.core_blocked
        if not self.person.complete:
            return "person_incomplete"
        if self.paused_until and (now or dt_util.now()) < self.paused_until:
            return "paused"
        return None

    # ------------------------------------------------------------ storage
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.records = {k: v for k, v in (data.get("records") or {}).items() if isinstance(v, dict)}
        self.sent_log = list(data.get("sent_log") or [])
        self.seen = list(data.get("seen") or [])
        self.last_scan = data.get("last_scan")
        self.templates = {}
        for key, value in (data.get("templates") or {}).items():
            try:
                self.templates[key] = check_template(key, value.get("subject"), value.get("body"))
            except (TemplateError, AttributeError):
                _LOGGER.warning("Ignoring a stored letter template that is no longer valid: %s", key)
        if self.live:
            self._forget_tests()

    def _forget_tests(self) -> None:
        """Records of test letters never reached a broker: in live mode they start again from the beginning. So do the
        companies a test round queued: the user started that round to try it out, not to write to them for real."""
        tests = [
            k
            for k, r in self.records.items()
            if (r.get("test") or (r.get("queued_test") and r.get("status") == ST_QUEUED))
            and r.get("status") != ST_EXCLUDED
        ]
        for key in tests:
            del self.records[key]
        if tests:
            self.sent_log = []
            _LOGGER.info("Live mode: forgot %d test requests", len(tests))
            self._save()

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "records": self.records,
                "sent_log": self.sent_log,
                "seen": self.seen,
                "last_scan": self.last_scan,
                "templates": self.templates,
            },
            2,
        )
        async_dispatcher_send(self.hass, signal(self.entry_id))

    async def async_flush(self) -> None:
        await self._store.async_save(
            {
                "records": self.records,
                "sent_log": self.sent_log,
                "seen": self.seen,
                "last_scan": self.last_scan,
                "templates": self.templates,
            }
        )

    async def async_remove(self) -> None:
        await self._store.async_remove()

    # ------------------------------------------------------------ reading
    def status(self, broker_id: str) -> str:
        return str(self.records.get(broker_id, {}).get("status") or ST_NEW)

    def _history(self, record: dict[str, Any], event: str, now: datetime, note: str = "") -> None:
        entry = {"t": _iso(now), "ev": event}
        if note:
            entry["note"] = note[:200]
        record["history"] = [*(record.get("history") or []), entry][-HISTORY_MAX:]

    def sent_last_day(self, now: datetime) -> int:
        since = now - timedelta(hours=24)
        self.sent_log = [t for t in self.sent_log if (p := _parse(t)) and p > since]
        return len(self.sent_log)

    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = dict.fromkeys(STATUSES, 0)
        for broker in self.scope():
            counts[self.status(broker.id)] += 1
        return counts

    def summary(self, now: datetime | None = None) -> dict[str, Any]:
        now = now or dt_util.now()
        counts = self.counts()
        return {
            "counts": counts,
            "in_scope": sum(counts.values()),
            "open": sum(counts[s] for s in OPEN),
            "todo": sum(counts[s] for s in TODO),
            "done": counts[ST_DONE],
            "queued": counts[ST_QUEUED] + counts[ST_REMIND],
            "sent_today": self.sent_last_day(now),
            "daily_limit": self.daily_limit,
            "max_daily_limit": MAX_DAILY_LIMIT,
            "live": self.live,
            "blocked": self.blocked(now),
            "last_error": self.last_error,
            "paused_until": _iso(self.paused_until),
            "last_scan": self.last_scan,
            "repeat_months": self.repeat_months,
            "catalog": self.catalog.version,
            "send_hours": list(SEND_HOURS),
            "queue_next": self.queue()[:5],
            "waiting": self.waiting_for(now),
        }

    def rows(self) -> list[dict[str, Any]]:
        """The brokers in scope plus those with a record, for the panel."""
        scope = {b.id for b in self.scope()}
        ids = list(scope) + [k for k in self.records if k not in scope and self.catalog.get(k)]
        out = []
        for broker_id in ids:
            broker = self.catalog.get(broker_id)
            if broker is None:
                continue
            record = self.records.get(broker_id, {})
            out.append(
                {
                    **broker.as_dict(),
                    "in_scope": broker_id in scope,
                    "status": str(record.get("status") or ST_NEW),
                    "ref": record.get("ref"),
                    "round": record.get("round", 0),
                    "queued_at": record.get("queued_at"),
                    "sent_at": record.get("sent_at"),
                    "due_at": record.get("due_at"),
                    "reminded_at": record.get("reminded_at"),
                    "reminder_due": record.get("reminder_due"),
                    "done_at": record.get("done_at"),
                    "next_at": record.get("next_at"),
                    "outcome": record.get("outcome"),
                    "reply": record.get("reply"),
                    "ack": record.get("ack"),
                    "tickets": record.get("tickets") or [],
                    "error": record.get("error"),
                    "test": bool(record.get("test")),
                    "history": record.get("history") or [],
                }
            )
        return out

    def todo_rows(self) -> list[dict[str, Any]]:
        return [r for r in self.rows() if r["status"] in TODO]

    # ------------------------------------------------------------ rounds
    def start_round(self, now: datetime | None = None, *, broker_ids: list[str] | None = None) -> int:
        """Queue every broker in scope that has no running request ("Aus!"). Settled ones only when due again."""
        now = now or dt_util.now()
        wanted = set(broker_ids) if broker_ids else None
        queued = 0
        for broker in self.scope():
            if wanted is not None and broker.id not in wanted:
                continue
            record = self.records.get(broker.id)
            status = str((record or {}).get("status") or ST_NEW)
            if status == ST_DONE and not wanted:
                next_at = _parse((record or {}).get("next_at"))
                if next_at is None or next_at > now:
                    continue
            elif status not in (ST_NEW, ST_FAILED, ST_DONE):
                continue
            record = self.records.setdefault(broker.id, {})
            record.pop("error", None)
            record["attempts"] = 0
            if broker.email:
                record["status"] = ST_QUEUED
                record["queued_at"] = _iso(now)
                record["seq"] = queued  # the order of the scope within one round (Europe first)
                record["queued_test"] = not self.live  # a test round: never goes out for real later
                self._history(record, "queued", now)
                queued += 1
            else:
                record["status"] = ST_FORM
                self._history(record, "form", now)
        if queued or wanted is not None:
            self._save()
        return queued

    # ------------------------------------------------------------ the clock
    async def async_tick(self, now: datetime | None = None) -> str | None:
        """Deadlines, repeats and at most one letter. Returns what was sent (broker id) or None."""
        now = now or dt_util.now()
        async with self._lock:
            self._deadlines(now)
            return await self._send_next(now)

    def _deadlines(self, now: datetime) -> None:
        changed = False
        scope = {b.id for b in self.scope()}
        for broker_id, record in self.records.items():
            status = record.get("status")
            if status == ST_SENT and (due := _parse(record.get("due_at"))) and now > due:
                record["status"] = ST_REMIND
                self._history(record, "deadline", now)
                changed = True
            elif status == ST_REMINDED and (due := _parse(record.get("reminder_due"))) and now > due:
                record["status"] = ST_OVERDUE
                self._history(record, "overdue", now)
                self._fire("overdue", broker_id)
                changed = True
            elif (
                status == ST_DONE
                and self.repeat_months
                and (nxt := _parse(record.get("next_at")))
                and now >= nxt
                and broker_id in scope
            ):
                record["status"] = ST_QUEUED
                record["queued_at"] = _iso(now)
                record["attempts"] = 0
                self._history(record, "repeat", now)
                changed = True
        if changed:
            self._save()

    def queue(self) -> list[str]:
        """The letters still to go out, in the order they leave: pushed brokers, reminders, then the round."""

        def order(kr: tuple[str, dict[str, Any]]) -> tuple[str, int, str]:
            return (str(kr[1].get("queued_at") or ""), int(kr[1].get("seq") or 0), kr[0])

        items = list(self.records.items())
        pushed = sorted(((k, r) for k, r in items if r.get("status") == ST_QUEUED and r.get("priority")), key=order)
        reminders = [(k, r) for k, r in items if r.get("status") == ST_REMIND]
        rest = sorted(((k, r) for k, r in items if r.get("status") == ST_QUEUED and not r.get("priority")), key=order)
        return [k for k, _ in pushed + reminders + rest]

    def _next(self) -> tuple[str, dict[str, Any]] | None:
        queue = self.queue()
        return (queue[0], self.records[queue[0]]) if queue else None

    def waiting_for(self, now: datetime | None = None) -> str | None:
        """Why the next letter cannot go out right now (blocked, paused, hours, limit, gap), or None."""
        now = now or dt_util.now()
        if self.blocked(now):
            return "blocked"
        if not SEND_HOURS[0] <= dt_util.as_local(now).hour < SEND_HOURS[1]:
            return "hours"
        if self.sent_last_day(now) >= self.daily_limit:
            return "limit"
        if self.sent_log and (last := _parse(self.sent_log[-1])) and now - last < MIN_GAP:
            return "gap"
        return None

    async def async_push(self, broker_id: str, now: datetime | None = None) -> dict[str, Any]:
        """Put one broker at the front of the queue and send it at once if nothing holds sending back."""
        now = now or dt_util.now()
        self.mark(broker_id, "resend", now=now)
        wait = self.waiting_for(now)
        sent = None
        if wait is None:
            async with self._lock:
                sent = await self._send_next(now)
        return {
            "sent": sent == broker_id,
            "status": self.status(broker_id),
            "waiting": wait if sent != broker_id else None,
        }

    async def _send_next(self, now: datetime) -> str | None:
        if self.blocked(now):
            return None
        if not SEND_HOURS[0] <= dt_util.as_local(now).hour < SEND_HOURS[1]:
            return None
        if self.sent_last_day(now) >= self.daily_limit:
            return None
        if self.sent_log and (last := _parse(self.sent_log[-1])) and now - last < MIN_GAP:
            return None
        picked = self._next()
        if picked is None:
            return None
        broker_id, record = picked
        broker = self.catalog.get(broker_id)
        if broker is None or not broker.email:
            record["status"] = ST_FORM if broker else ST_FAILED
            self._save()
            return None
        reminder = record.get("status") == ST_REMIND
        if reminder:
            letter = reminder_letter(
                broker, self.person, self.country, record["ref"], record.get("sent_at"), self.templates
            )
        else:
            record["ref"] = new_ref()
            letter = request_letter(broker, self.person, self.country, record["ref"], self.templates)
        try:
            await self._deliver(letter)
        except Exception as err:  # noqa: BLE001 - every failure is reported in the panel; the queue goes on later
            record["attempts"] = int(record.get("attempts") or 0) + 1
            self.last_error = str(err)[:300]
            self.paused_until = now + PAUSE_AFTER_ERROR
            if record["attempts"] >= MAX_ATTEMPTS:
                record["status"] = ST_FAILED
                record["error"] = self.last_error
                self._history(record, "failed", now, self.last_error)
                self._fire("failed", broker_id)
            _LOGGER.warning("Drop It could not send to %s: %s", broker.name, err)
            self._save()
            return None
        self.last_error = None
        self.paused_until = None
        self.sent_log.append(_iso(now) or "")
        record["test"] = not self.live
        record["attempts"] = 0
        record.pop("priority", None)
        if reminder:
            record["status"] = ST_REMINDED
            record["reminded_at"] = _iso(now)
            record["reminder_due"] = _iso(now + timedelta(days=REMINDER_DAYS))
            self._history(record, "reminded", now, "test" if not self.live else "")
        else:
            record["status"] = ST_SENT
            record["round"] = int(record.get("round") or 0) + 1
            record["sent_at"] = _iso(now)
            record["due_at"] = _iso(add_months(now, ANSWER_MONTHS))
            for key in ("reminded_at", "reminder_due", "reply", "outcome", "done_at", "next_at"):
                record.pop(key, None)
            self._history(record, "sent", now, "test" if not self.live else "")
        self._save()
        if not reminder and not any(r.get("status") in (ST_QUEUED, ST_REMIND) for r in self.records.values()):
            self._fire("round_done", None)
        return broker_id

    async def _deliver(self, letter: Letter) -> None:
        if self.live:
            await self.mail.async_send(to=[letter.to], subject=letter.subject, body=letter.body)
            return
        own = self.own_address
        if not own:
            raise RuntimeError("test mode needs the address of the Frieda account")
        note = (
            f"[Drop It – Testmodus] Dieser Brief ginge an {letter.to}. Er wurde nur an dich geschickt.\n"
            f"[Drop It – test mode] This letter would go to {letter.to}. It was sent to you only.\n"
            "----------------------------------------------------------------\n\n"
        )
        await self.mail.async_send(to=[own], subject=f"[TEST → {letter.to}] {letter.subject}", body=note + letter.body)

    # ------------------------------------------------------------ replies
    async def async_scan(self, now: datetime | None = None) -> int:
        """Look for replies and bounces to running requests. Returns how many requests changed."""
        now = now or dt_util.now()
        async with self._lock:
            await self._reread_old_replies(now)
            self._save()
        waiting = {k: r for k, r in self.records.items() if r.get("status") in REPLY_STATUSES}
        if not waiting:
            self.last_scan = _iso(now)
            return 0
        oldest = min((_parse(r.get("sent_at")) or now) for r in waiting.values())
        since = oldest - timedelta(days=1)
        if (last := _parse(self.last_scan)) and last - timedelta(days=2) > since:
            since = last - timedelta(days=2)
        async with self._lock:
            summaries: list[dict[str, Any]] = []
            for mailbox in await self._scan_mailboxes():
                try:
                    found = await self.mail.async_search(mailbox, since=since, limit=SCAN_LIMIT)
                except Exception as err:  # noqa: BLE001 - another folder must never stop the inbox scan
                    if mailbox == "INBOX":
                        raise
                    _LOGGER.debug("Could not search %s: %s", mailbox, err)
                    continue
                summaries += [{**s, "mailbox": s.get("mailbox") or mailbox} for s in found]
            by_ref: dict[str, str] = {str(r["ref"]): k for k, r in waiting.items() if r.get("ref")}
            by_ticket: dict[str, str] = {str(x): k for k, r in waiting.items() for x in r.get("tickets") or []}
            by_domain: dict[str, str] = {}
            for key in waiting:
                broker = self.catalog.get(key)
                if broker and broker.domain:
                    by_domain.setdefault(broker.domain, key)
            mine = {self.own_address.lower(), *(e.lower() for e in self.person.emails)}
            seen = set(self.seen)
            changed = 0
            for summary in summaries:
                mid = str(summary.get("message_id") or f"{summary.get('mailbox')}:{summary.get('uid')}")
                if mid in seen:
                    continue
                seen.add(mid)
                self.seen.append(mid)
                sender = str(((summary.get("from") or [{}])[0] or {}).get("email") or "").lower()
                if not sender or sender in mine:
                    continue
                subject = str(summary.get("subject") or "")
                local, _, domain = sender.partition("@")
                if local in BOUNCE_SENDERS:
                    changed += await self._bounce(summary, by_ref, now)
                    continue
                key = next((by_ref[r] for r in find_refs(subject) if r in by_ref), None)
                if key is None:
                    key = next((by_ticket[x] for x in classify.tickets(subject) if x in by_ticket), None)
                if key is None:
                    key = next((k for d, k in by_domain.items() if domain == d or domain.endswith("." + d)), None)
                if key is None or self.records[key].get("status") not in REPLY_STATUSES:
                    continue
                changed += await self._reply(key, summary, sender, subject, now)
            self.seen = self.seen[-SEEN_MAX:]
            self.last_scan = _iso(now)
            self._save()
            return changed

    async def _reply(self, key: str, summary: dict[str, Any], sender: str, subject: str, now: datetime) -> int:
        """A mail of the company: read locally with fixed rules (the text is not stored). A confirmation of receipt
        keeps the request running with its deadline; an answer becomes a task, with a suggestion where the rules find
        one."""
        record = self.records[key]
        ack = record.get("ack") or {}
        if (summary.get("message_id") and summary.get("message_id") == ack.get("message_id")) or (
            summary.get("uid") == ack.get("uid") and (summary.get("mailbox") or "INBOX") == ack.get("mailbox")
        ):
            return 0  # the confirmation itself, found again
        body, headers = "", ""
        if summary.get("uid") is not None:
            try:
                message = await self.mail.async_get_message(
                    summary.get("mailbox") or "INBOX", int(summary["uid"]), max_chars=20000, include_headers=True
                )
                body = str(message.get("body") or "")
                headers = await self._auto_headers(summary.get("mailbox") or "INBOX", int(summary["uid"]), message)
            except Exception as err:  # noqa: BLE001 - unread, it still counts as a reply
                _LOGGER.debug("Could not read the reply: %s", err)
        reading = classify.read(subject, body, headers)
        known = record.get("tickets") or []
        record["tickets"] = list(dict.fromkeys([*known, *reading.tickets]))[:5]
        mail = {
            "from": sender,
            "subject": subject[:200],
            "date": summary.get("date"),
            "uid": summary.get("uid"),
            "message_id": summary.get("message_id"),
            "mailbox": summary.get("mailbox") or "INBOX",
            "suspicious": bool(summary.get("suspicious")),
        }
        if reading.auto and (reading.marked or not record.get("ack")):
            record["ack"] = mail
            self._history(record, "acknowledged", now)
            self._fire("acknowledged", key)
            return 1
        record["status"] = ST_ACTION if reading.suggest in ("verify", "form") else ST_ANSWERED
        record["reply"] = {**mail, "suggest": reading.suggest, "rules": classify.RULES}
        self._history(record, "answered", now)
        self._fire("reply", key)
        return 1

    async def _auto_headers(self, mailbox: str, uid: int, message: dict[str, Any]) -> str:
        """The headers that flag an automatic mail. Frieda's raw header block stops after 4000 characters, before
        Auto-Submitted in many mails (long Received and DKIM lines first): these come from the parsed message."""
        mail: Any = self.mail
        if hasattr(mail, "async_fetch_raw"):
            try:
                _item, msg = await mail.async_fetch_raw(mailbox, uid)
                return "\n".join(
                    f"{name}: {value}"
                    for name, value in msg.items()
                    if name.lower() in ("auto-submitted", "precedence", *classify.AUTO_HEADERS)
                )
            except Exception as err:  # noqa: BLE001 - the text and subject still decide
                _LOGGER.debug("Could not read the headers: %s", err)
        return str(message.get("raw_headers") or "")

    async def _reread_old_replies(self, now: datetime) -> None:
        """Open replies read by older rules (or none, before 0.3.0) are read once more, as a new one would be. A
        confirmation of receipt puts the request back to waiting, with its deadline and reminder as before."""
        for record in self.records.values():
            reply = record.get("reply")
            if (
                record.get("status") not in (ST_ANSWERED, ST_ACTION)
                or not reply
                or reply.get("rules") == classify.RULES
            ):
                continue
            if record.get("status") == ST_ACTION and reply.get("suggest") not in ("verify", "form"):
                continue  # the user put it there
            message = await self._fetch_reply(reply)
            body = str((message or {}).get("body") or "")
            headers = (
                await self._auto_headers(reply.get("mailbox") or "INBOX", int(reply["uid"]), message) if message else ""
            )
            reading = classify.read(str(reply.get("subject") or ""), body, headers)
            record["tickets"] = list(dict.fromkeys([*(record.get("tickets") or []), *reading.tickets]))[:5]
            if reading.auto and message is not None:
                record["ack"] = record.pop("reply")
                record["status"] = ST_REMINDED if record.get("reminded_at") else ST_SENT
                self._history(record, "acknowledged", now)
                continue
            reply["suggest"] = reading.suggest
            reply["rules"] = classify.RULES
            record["status"] = ST_ACTION if reading.suggest in ("verify", "form") else ST_ANSWERED

    async def _scan_mailboxes(self) -> list[str]:
        """Every folder a reply may end up in: the companies' answers come from ticket systems the provider often files
        as spam, the user may delete or archive one, and inbox rules (Frieda Postfach) move mail into folders. Left
        out: sent mail, drafts, the outbox and iCloud's notes. Where the provider has a folder with all mail (Gmail),
        that one plus spam and trash cover everything without searching each label."""
        mail: Any = self.mail
        if not hasattr(mail, "async_mailboxes"):
            return ["INBOX"]
        try:
            boxes = await mail.async_mailboxes()
        except Exception as err:  # noqa: BLE001 - without a folder list, the inbox alone
            _LOGGER.debug("Could not list the folders: %s", err)
            return ["INBOX"]
        everything = next((b["name"] for b in boxes if b.get("special_use") == "all"), None)
        if everything:
            wanted = [everything] + [b["name"] for b in boxes if b.get("special_use") in ("junk", "trash")]
        else:
            wanted = ["INBOX"] + [
                b["name"]
                for b in boxes
                if b.get("name") != "INBOX"
                and not b.get("virtual")
                and b.get("special_use") not in SKIP_SPECIAL
                and str(b.get("name")) not in SKIP_FOLDERS
            ]
        return list(dict.fromkeys(wanted))[:MAX_SCAN_FOLDERS]

    async def async_read_reply(self, broker_id: str, which: str = "reply") -> dict[str, Any]:
        """The company's reply as plain text, read from the mailbox only when the user opens it (nothing is stored).
        Moved since the scan (into a folder, the trash), it is looked up again by sender and found by its message id."""
        record = self.records.get(broker_id)
        reply = (record or {}).get("ack" if which == "ack" else "reply")
        if not record or not reply:
            raise CampaignError("No reply for this company")
        message = await self._fetch_reply(reply)
        if message is None:
            found = await self._find_reply(reply)
            if found:
                reply["mailbox"], reply["uid"] = found
                self._save()
                message = await self._fetch_reply(reply)
        if message is None:
            raise CampaignError("reply_gone")
        return {
            "from": reply.get("from"),
            "subject": message.get("subject") or reply.get("subject"),
            "date": message.get("date") or reply.get("date"),
            "mailbox": reply.get("mailbox"),
            "body": str(message.get("body") or ""),
            "truncated": bool(message.get("body_truncated")),
            "attachments": [
                str(a.get("filename") or "") for a in message.get("attachments") or [] if a.get("filename")
            ],
            "suspicious": bool(message.get("suspicious") or reply.get("suspicious")),
        }

    async def _fetch_reply(self, reply: dict[str, Any]) -> dict[str, Any] | None:
        if reply.get("uid") is None:
            return None
        try:
            message = await self.mail.async_get_message(
                reply.get("mailbox") or "INBOX", int(reply["uid"]), max_chars=50000
            )
        except Exception as err:  # noqa: BLE001 - moved or deleted: looked up again
            _LOGGER.debug("Could not read the reply: %s", err)
            return None
        wanted = reply.get("message_id")
        if wanted and message.get("message_id") and message.get("message_id") != wanted:
            return None  # another message got this uid
        return message

    async def _find_reply(self, reply: dict[str, Any]) -> tuple[str, int] | None:
        sender = str(reply.get("from") or "")
        if not sender:
            return None
        date = _parse(reply.get("date"))
        since = date - timedelta(days=1) if date else None
        for mailbox in await self._scan_mailboxes():
            try:
                found = await self.mail.async_search(mailbox, sender=sender, since=since, limit=50)
            except Exception as err:  # noqa: BLE001 - a folder that cannot be searched is skipped
                _LOGGER.debug("Could not search %s: %s", mailbox, err)
                continue
            for summary in found:
                same = (
                    summary.get("message_id") == reply["message_id"]
                    if reply.get("message_id")
                    else str(summary.get("subject") or "")[:200] == reply.get("subject")
                )
                if same and summary.get("uid") is not None:
                    return str(summary.get("mailbox") or mailbox), int(summary["uid"])
        return None

    async def _bounce(self, summary: dict[str, Any], by_ref: dict[str, str], now: datetime) -> int:
        try:
            message = await self.mail.async_get_message(
                summary.get("mailbox") or "INBOX", summary["uid"], max_chars=20000
            )
        except Exception as err:  # noqa: BLE001 - a bounce that cannot be read is skipped
            _LOGGER.debug("Could not read a bounce: %s", err)
            return 0
        text = f"{summary.get('subject') or ''}\n{message.get('body') or ''}"
        changed = 0
        for ref in find_refs(text):
            key = by_ref.get(ref)
            if key and self.records[key].get("status") in REPLY_STATUSES:
                record = self.records[key]
                record["status"] = ST_FAILED
                record["error"] = "bounced"
                self._history(record, "bounced", now)
                self._fire("failed", key)
                changed += 1
        return changed

    # ------------------------------------------------------------ the user's decisions
    def mark(self, broker_id: str, action: str, outcome: str | None = None, now: datetime | None = None) -> str:
        """done (with outcome), action, exclude, include, resend, reset. Returns the new status."""
        now = now or dt_util.now()
        broker = self.catalog.get(broker_id)
        if broker is None:
            raise CampaignError(f"Unknown broker: {broker_id}")
        record = self.records.setdefault(broker_id, {})
        if action == "done":
            if outcome not in OUTCOMES:
                raise CampaignError(f"Unknown outcome: {outcome}")
            record["status"] = ST_DONE
            record["outcome"] = outcome
            record["done_at"] = _iso(now)
            record["next_at"] = _iso(add_months(now, self.repeat_months)) if self.repeat_months else None
            self._history(record, f"done:{outcome}", now)
        elif action == "action":
            record["status"] = ST_ACTION
            self._history(record, "action", now)
        elif action == "exclude":
            record["status"] = ST_EXCLUDED
            self._history(record, "excluded", now)
        elif action in ("include", "reset"):
            self.records.pop(broker_id, None)
        elif action == "resend":
            if not broker.email:
                raise CampaignError("This broker only takes requests through its web form")
            if record.get("status") in (ST_SENT, ST_REMIND, ST_REMINDED):
                raise CampaignError("A request to this broker is already running")
            if record.get("status") == ST_EXCLUDED:
                raise CampaignError("This broker is excluded; include it again first")
            record["status"] = ST_QUEUED
            record["queued_at"] = _iso(now)
            record["priority"] = True  # the user asked for this one: it goes before the round
            record["queued_test"] = not self.live
            record["attempts"] = 0
            record.pop("error", None)
            self._history(record, "queued", now)
        else:
            raise CampaignError(f"Unknown action: {action}")
        self._save()
        return self.status(broker_id)

    def letter(self, broker_id: str, kind: str = "request") -> Letter:
        """The letter as it is (or would be) sent, for the preview in the panel."""
        broker = self.catalog.get(broker_id)
        if broker is None:
            raise CampaignError(f"Unknown broker: {broker_id}")
        record = self.records.get(broker_id, {})
        ref = str(record.get("ref") or "DI-XXXXXX")
        if kind == "request":
            return request_letter(broker, self.person, self.country, ref, self.templates)
        if kind == "reminder":
            return reminder_letter(broker, self.person, self.country, ref, record.get("sent_at"), self.templates)
        if kind == "complaint":
            lang = "de" if self.country in ("de", "at", "ch") else "en"
            return complaint_draft(broker, self.person, ref, record, lang)
        raise CampaignError(f"Unknown letter: {kind}")

    def use_catalog(self, catalog: Catalog) -> None:
        """A new broker list was applied: letters from now on go to its addresses."""
        self.catalog = catalog
        self._save()

    # ------------------------------------------------------------ letter templates
    def templates_view(self) -> list[dict[str, Any]]:
        """Every template: the default, the user's own (or None) and the placeholders it may use."""
        return [
            {
                "key": key,
                "kind": key.split(".")[0],
                "language": key.split(".")[1],
                "default": DEFAULTS[key],
                "custom": self.templates.get(key),
                "placeholders": list(PLACEHOLDERS[key.split(".")[0]]),
            }
            for key in TEMPLATE_KEYS
        ]

    def set_template(self, key: str, subject: str, body: str) -> None:
        self.templates[key] = check_template(key, subject, body)
        self._save()

    def reset_template(self, key: str) -> None:
        if key not in DEFAULTS:
            raise TemplateError("unknown_template", (key,))
        if self.templates.pop(key, None) is not None:
            self._save()

    def preview_template(self, key: str, subject: str, body: str) -> Letter:
        """The template applied to an example company (outside the EU for English: shows the Art. 3(2) paragraph)."""
        cleaned = check_template(key, subject, body)
        kind, lang = key.split(".")
        broker = Broker(
            id="example",
            name="Beispiel Daten GmbH" if lang == "de" else "Example Data Inc.",
            email="privacy@example.com",
            webform="",
            web="",
            countries=("de",) if lang == "de" else ("us",),
            region="eu" if lang == "de" else "us",
            categories=("credit",) if kind == "access" else ("addresses",),
            needs_id=False,
            verified=True,
            source="example",
        )
        country = "de" if lang == "de" else "other"
        sent_at = "2027-01-04T12:00:00"
        ref = "DI-ABC234"
        if kind == "reminder":
            return reminder_letter(broker, self.person, country, ref, sent_at, {key: cleaned})
        return request_letter(broker, self.person, country, ref, {key: cleaned})

    def _fire(self, kind: str, broker_id: str | None) -> None:
        broker = self.catalog.get(broker_id) if broker_id else None
        self.hass.bus.async_fire(
            EVENT,
            {
                "type": kind,
                "entry_id": self.entry_id,
                "broker_id": broker_id,
                "broker": broker.name if broker else None,
            },
        )


def listener(hass: HomeAssistant, entry_id: str, func: Callable[[], None]) -> Callable[[], None]:
    from homeassistant.helpers.dispatcher import async_dispatcher_connect  # noqa: PLC0415

    return async_dispatcher_connect(hass, signal(entry_id), func)
