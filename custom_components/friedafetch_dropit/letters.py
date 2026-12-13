"""The letters: erasure or access request, reminder and the draft of a complaint.

The wording follows the request templates of datenanfragen.de (CC0-1.0), shortened and adapted. Every letter
carries a reference ([DI-XXXXXX]) in its subject; replies keep it, so they can be matched to the request.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .catalog import Broker

REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
REF_RE = re.compile(r"\[?\bDI-([A-HJ-NP-Z2-9]{6})\b\]?")


def new_ref() -> str:
    return "DI-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))


def find_refs(text: str) -> list[str]:
    return [f"DI-{m}" for m in REF_RE.findall(text or "")]


@dataclass(frozen=True, slots=True)
class Person:
    full_name: str
    address: str
    former_addresses: str = ""
    emails: tuple[str, ...] = ()

    @classmethod
    def from_options(cls, opts: dict[str, Any], fallback_email: str = "") -> Person:
        emails = [e.strip() for e in re.split(r"[\s,;]+", str(opts.get("emails") or "")) if "@" in e]
        if fallback_email and fallback_email.lower() not in {e.lower() for e in emails}:
            emails.insert(0, fallback_email)
        return cls(
            full_name=str(opts.get("full_name") or "").strip(),
            address=_lines(opts.get("address")),
            former_addresses=_lines(opts.get("former_addresses")),
            emails=tuple(emails),
        )

    @property
    def complete(self) -> bool:
        return bool(self.full_name and self.address)


def _lines(value: Any) -> str:
    return "\n".join(line.strip() for line in str(value or "").splitlines() if line.strip())


def _indent(text: str) -> str:
    return "\n".join(f"  {line}" for line in text.splitlines())


@dataclass(frozen=True, slots=True)
class Letter:
    to: str
    subject: str
    body: str
    language: str


def _identity(person: Person, lang: str) -> str:
    de = lang == "de"
    parts = [f"{'Name' if de else 'Name'}: {person.full_name}", f"{'Anschrift' if de else 'Postal address'}:"]
    parts.append(_indent(person.address))
    if person.former_addresses:
        parts.append(f"{'Frühere Anschriften' if de else 'Former addresses'}:")
        parts.append(_indent(person.former_addresses))
    if person.emails:
        parts.append(f"{'E-Mail-Adressen' if de else 'E-mail addresses'}: {', '.join(person.emails)}")
    return "\n".join(parts)


def _territorial(broker: Broker, lang: str) -> str:
    """Non-EU brokers: why the GDPR applies to them (Art. 3(2))."""
    if broker.region == "eu":
        return ""
    if lang == "de":
        return (
            "Ich lebe in der Europäischen Union. Soweit Sie Daten über mich verarbeiten, um mein Verhalten zu "
            "beobachten oder Waren und Dienstleistungen an Personen in der Union anzubieten, gilt für Sie nach "
            "Art. 3 Abs. 2 DSGVO die Datenschutz-Grundverordnung.\n\n"
        )
    return (
        "I live in the European Union. To the extent that you process personal data about me in order to monitor my "
        "behaviour or to offer goods or services to individuals in the Union, the General Data Protection Regulation "
        "applies to you under Article 3(2) GDPR.\n\n"
    )


def _date(value: str | None, lang: str) -> str:
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return str(value or "")
    return moment.strftime("%d.%m.%Y" if lang == "de" else "%d %B %Y")


# ---------------------------------------------------------------- templates
# Every request letter is a template with placeholders. The user may replace subject and text per kind and language
# (panel tab "Settings"); the defaults below stay the fallback. Placeholders are filled by a plain substitution of
# known names – never str.format, so a template cannot reach into Python objects.
PLACEHOLDERS: dict[str, tuple[str, ...]] = {
    "erasure": ("company", "name", "identity", "territorial", "ref"),
    "access": ("company", "name", "identity", "territorial", "ref"),
    "reminder": ("company", "name", "ref", "sent_date"),
}
REQUIRED = {"erasure": ("identity",), "access": ("identity",), "reminder": ()}
KINDS = tuple(PLACEHOLDERS)
LANGS = ("de", "en")
TEMPLATE_KEYS = tuple(f"{k}.{lang}" for k in KINDS for lang in LANGS)
MAX_SUBJECT = 300
MAX_BODY = 10000
_PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}")

DEFAULTS: dict[str, dict[str, str]] = {
    "erasure.de": {
        "subject": "Antrag auf Löschung und Widerspruch nach Art. 17 und 21 DSGVO",
        "body": (
            "Sehr geehrte Damen und Herren,\n\n"
            "hiermit beantrage ich die unverzügliche Löschung sämtlicher mich betreffender personenbezogener Daten "
            "gemäß Art. 17 Abs. 1 DSGVO. Eine etwa erteilte Einwilligung widerrufe ich. Zugleich widerspreche ich nach "
            "Art. 21 Abs. 2 DSGVO jeder Verarbeitung meiner Daten für Zwecke der Werbung, des Adresshandels und des "
            "Profilings.\n\n"
            "{territorial}\n\n"
            "Bitte nehmen Sie mich in Ihre interne Sperrliste auf, damit meine Daten nicht erneut erhoben, gekauft "
            "oder weitergegeben werden. Haben Sie meine Daten an Dritte übermittelt, teilen Sie diesen meinen Antrag "
            "nach Art. 19 DSGVO mit und nennen Sie mir die Empfänger.\n\n"
            "Nach Art. 12 Abs. 3 DSGVO bestätigen Sie mir die Löschung bitte unverzüglich, spätestens innerhalb eines "
            "Monats. Speichern Sie keine Daten über mich, teilen Sie mir auch das bitte mit.\n\n"
            "Zur Identifikation:\n"
            "{identity}\n\n"
            "Diese Angaben dienen nur dem Auffinden meiner Daten und der Sperrliste; bitte verwenden Sie sie zu keinem "
            "anderen Zweck.\n\n"
            "Mit freundlichen Grüßen\n"
            "{name}"
        ),
    },
    "erasure.en": {
        "subject": "Erasure request and objection under Articles 17 and 21 GDPR",
        "body": (
            "Dear Sir or Madam,\n\n"
            "I hereby request the erasure without undue delay of all personal data concerning me under Article 17(1) "
            "GDPR. I withdraw any consent I may have given. I also object under Article 21(2) GDPR to any processing of "
            "my data for direct marketing, list brokerage and profiling.\n\n"
            "{territorial}\n\n"
            "Please add me to your internal suppression list so that my data is not collected, bought or shared again. "
            "If you have disclosed my data to third parties, please inform them of this request under Article 19 GDPR "
            "and tell me who they are.\n\n"
            "Under Article 12(3) GDPR, please confirm the erasure without undue delay and at the latest within one "
            "month. If you hold no data about me, please tell me so as well.\n\n"
            "To identify me:\n"
            "{identity}\n\n"
            "These details are given only to find my data and for the suppression list; please do not use them for any "
            "other purpose.\n\n"
            "Yours faithfully,\n"
            "{name}"
        ),
    },
    "access.de": {
        "subject": "Auskunftsersuchen nach Art. 15 DSGVO",
        "body": (
            "Sehr geehrte Damen und Herren,\n\n"
            "nach Art. 15 DSGVO bitte ich um Auskunft, ob Sie mich betreffende personenbezogene Daten verarbeiten, "
            "und gegebenenfalls um eine Kopie dieser Daten (Art. 15 Abs. 3 DSGVO) sowie um Angaben zu den Zwecken, "
            "den Empfängern, der Speicherdauer, der Herkunft der Daten und zu etwaigen Score-Werten samt der dabei "
            "verwendeten Logik.\n\n"
            "{territorial}\n\n"
            "Zugleich widerspreche ich nach Art. 21 Abs. 2 DSGVO der Verwendung meiner Daten für Werbung.\n\n"
            "Bitte antworten Sie nach Art. 12 Abs. 3 DSGVO unverzüglich, spätestens innerhalb eines Monats.\n\n"
            "Zur Identifikation:\n"
            "{identity}\n\n"
            "Mit freundlichen Grüßen\n"
            "{name}"
        ),
    },
    "access.en": {
        "subject": "Subject access request under Article 15 GDPR",
        "body": (
            "Dear Sir or Madam,\n\n"
            "Under Article 15 GDPR, please confirm whether you process personal data concerning me and, if so, provide "
            "a copy of that data (Article 15(3) GDPR) together with the purposes, recipients, storage period, the "
            "source of the data and any scores including the logic involved.\n\n"
            "{territorial}\n\n"
            "I also object under Article 21(2) GDPR to the use of my data for direct marketing.\n\n"
            "Under Article 12(3) GDPR, please answer without undue delay and at the latest within one month.\n\n"
            "To identify me:\n"
            "{identity}\n\n"
            "Yours faithfully,\n"
            "{name}"
        ),
    },
    "reminder.de": {
        "subject": "Erinnerung: mein Antrag nach DSGVO ist unbeantwortet",
        "body": (
            "Sehr geehrte Damen und Herren,\n\n"
            "am {sent_date} habe ich Ihnen einen Antrag nach der DSGVO geschickt (Zeichen {ref}). Die Frist von einem "
            "Monat nach Art. 12 Abs. 3 DSGVO ist verstrichen, ohne dass ich eine Antwort erhalten habe.\n\n"
            "Ich bitte Sie, meinen Antrag innerhalb von 14 Tagen zu erledigen. Andernfalls werde ich mich bei der "
            "zuständigen Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO).\n\n"
            "Mit freundlichen Grüßen\n"
            "{name}"
        ),
    },
    "reminder.en": {
        "subject": "Reminder: my GDPR request is still unanswered",
        "body": (
            "Dear Sir or Madam,\n\n"
            "on {sent_date} I sent you a request under the GDPR (reference {ref}). The one-month deadline of "
            "Article 12(3) GDPR has passed without an answer.\n\n"
            "Please deal with my request within 14 days. Otherwise I will lodge a complaint with the competent data "
            "protection supervisory authority (Article 77 GDPR).\n\n"
            "Yours faithfully,\n"
            "{name}"
        ),
    },
}


class TemplateError(ValueError):
    """A template the user wrote cannot be used; ``code`` names why (for the panel), ``names`` what."""

    def __init__(self, code: str, names: tuple[str, ...] = ()) -> None:
        super().__init__(f"{code}: {', '.join(names)}" if names else code)
        self.code = code
        self.names = names


def check_template(key: str, subject: str, body: str) -> dict[str, str]:
    """The cleaned template, or TemplateError. Only known placeholders; the identity block must stay."""
    if key not in DEFAULTS:
        raise TemplateError("unknown_template", (key,))
    kind = key.split(".")[0]
    subject = " ".join(str(subject or "").split())
    body = str(body or "").replace("\r\n", "\n").strip()
    if not subject or not body:
        raise TemplateError("empty")
    if len(subject) > MAX_SUBJECT or len(body) > MAX_BODY:
        raise TemplateError("too_long")
    used = set(_PLACEHOLDER_RE.findall(subject)) | set(_PLACEHOLDER_RE.findall(body))
    if unknown := tuple(sorted(used - set(PLACEHOLDERS[kind]))):
        raise TemplateError("unknown_placeholder", unknown)
    if missing := tuple(p for p in REQUIRED[kind] if f"{{{p}}}" not in body):
        raise TemplateError("missing_placeholder", missing)
    return {"subject": subject, "body": body}


def _fill(text: str, values: dict[str, str]) -> str:
    return _PLACEHOLDER_RE.sub(lambda m: values.get(m[1], m[0]), text)


def render(key: str, values: dict[str, str], templates: dict[str, dict[str, str]] | None = None) -> tuple[str, str]:
    """Subject (always ending in the reference) and text of one letter."""
    template = (templates or {}).get(key) or DEFAULTS[key]
    subject = _fill(template["subject"], values)
    ref = values.get("ref", "")
    if ref and ref not in subject:
        subject = f"{subject} [{ref}]"  # replies are matched by it: it is never left out
    body = _fill(template["body"], values)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()  # an empty {territorial} leaves no gap
    return subject, body


def _values(broker: Broker, person: Person, lang: str, ref: str, sent_at: str | None = None) -> dict[str, str]:
    return {
        "company": broker.name,
        "name": person.full_name,
        "identity": _identity(person, lang),
        "territorial": _territorial(broker, lang).strip(),
        "ref": ref,
        "sent_date": _date(sent_at, lang),
    }


def request_letter(
    broker: Broker, person: Person, country: str, ref: str, templates: dict[str, dict[str, str]] | None = None
) -> Letter:
    lang = broker.language(country)
    subject, body = render(f"{broker.kind}.{lang}", _values(broker, person, lang, ref), templates)
    return Letter(broker.email, subject, body, lang)


def reminder_letter(
    broker: Broker,
    person: Person,
    country: str,
    ref: str,
    sent_at: str | None,
    templates: dict[str, dict[str, str]] | None = None,
) -> Letter:
    lang = broker.language(country)
    subject, body = render(f"reminder.{lang}", _values(broker, person, lang, ref, sent_at), templates)
    return Letter(broker.email, subject, body, lang)


def complaint_draft(broker: Broker, person: Person, ref: str, record: dict[str, Any], lang: str) -> Letter:
    """Text for a complaint to the supervisory authority (Art. 77 GDPR). Never sent by Drop It: the user does that."""
    sent = _date(record.get("sent_at"), lang)
    reminded = _date(record.get("reminded_at"), lang)
    if lang == "de":
        body = (
            "Sehr geehrte Damen und Herren,\n\n"
            "hiermit erhebe ich Beschwerde nach Art. 77 DSGVO gegen folgenden Verantwortlichen:\n\n"
            f"  {broker.name}\n  {broker.email or broker.webform}\n\n"
            f"Am {sent} habe ich dort einen Antrag nach der DSGVO gestellt (Zeichen {ref}) und am {reminded} daran "
            "erinnert. Bis heute habe ich keine Antwort erhalten. Damit verstößt der Verantwortliche gegen Art. 12 "
            "Abs. 3 DSGVO.\n\n"
            "Ich bitte Sie, den Fall zu prüfen und mich über das Ergebnis zu informieren. Kopien meiner Schreiben "
            "füge ich bei.\n\n"
            "Mit freundlichen Grüßen\n"
            f"{person.full_name}\n{person.address}"
        )
        title = f"Beschwerde nach Art. 77 DSGVO: {broker.name}"
    else:
        body = (
            "Dear Sir or Madam,\n\n"
            "I hereby lodge a complaint under Article 77 GDPR against the following controller:\n\n"
            f"  {broker.name}\n  {broker.email or broker.webform}\n\n"
            f"On {sent} I made a request under the GDPR there (reference {ref}) and sent a reminder on {reminded}. I "
            "have not received any answer to date, which infringes Article 12(3) GDPR.\n\n"
            "Please examine the case and inform me of the outcome. Copies of my letters are attached.\n\n"
            "Yours faithfully,\n"
            f"{person.full_name}\n{person.address}"
        )
        title = f"Complaint under Article 77 GDPR: {broker.name}"
    return Letter("", title, body, lang)
