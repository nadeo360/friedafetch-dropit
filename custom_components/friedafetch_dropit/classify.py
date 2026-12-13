"""Reading a company's reply with fixed, local rules: no AI, nothing leaves Home Assistant.

* auto: an automatic confirmation of receipt (ticket systems, "we received your request"): the request keeps running,
  the deadline and the reminder stay.
* tickets: the company's own ticket numbers, so later replies that only carry those are found as well.
  A second such mail that is only worded like one (not flagged in its headers) counts as the answer: ticket systems
  keep the subject of the confirmation for the agent's reply.
* suggest: what the reply most likely says (deleted, no_data, refused) or wants (verify, form). Only ever a suggestion:
  the user settles the request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# RFC 3834 and the headers of common auto-responders
AUTO_HEADERS = ("x-autoreply", "x-autorespond", "x-autoresponder", "x-auto-reply")

AUTO_SUBJECT = re.compile(
    r"auto(?:matic|matische|matische)?[ -]?(?:reply|response|antwort)|automatische antwort|abwesenheit|out of (?:the )?office"
    r"|request (?:has been )?received|we(?:'ve| have)? received your|received your (?:request|message|e-?mail)"
    r"|eingangsbest[äa]tigung|(?:anfrage|nachricht|e-?mail) (?:ist )?(?:bei uns )?eingegangen|anfrage erhalten"
    r"|ticket (?:has been )?(?:created|opened|erstellt|er[öo]ffnet)|new ticket|neues ticket|case (?:created|opened)"
    r"|thank you for (?:contacting|your (?:request|message|e-?mail|inquiry))"
    r"|(?:vielen )?dank f[üu]r ihre (?:anfrage|nachricht|e-?mail)|confirmation of receipt|acknowledg",
    re.IGNORECASE,
)

# "this mail was generated automatically" plus "someone will come back to you": a confirmation, not an answer
AUTO_BODY = re.compile(
    r"automated (?:message|response|reply|e-?mail)|automatically generated|automatisch (?:generiert|erstellt|versendet)"
    r"|do not reply|no-?reply|bitte (?:antworten sie )?nicht (?:auf diese|direkt)|antworten sie nicht auf diese",
    re.IGNORECASE,
)
# a confirmation of receipt in the words of the text alone (ABIS: "Ihre Nachricht ist bei uns eingegangen und wird unter
# der Ticketnummer … geführt")
RECEIPT_BODY = re.compile(
    r"(?:nachricht|anfrage|e-?mail|schreiben|antrag|request|message|e-?mail|inquiry) (?:ist|sind|has been|was) (?:bei uns |hiermit )?"
    r"(?:eingegangen|erhalten|received|logged)|wird unter (?:der|dem) (?:ticket|vorgangs|bearbeitungs)?(?:nummer|zeichen|ticket)"
    r"|we (?:have |hereby )?(?:received|acknowledge receipt of) your|this is (?:an|your) (?:automatic )?(?:confirmation|acknowledg)"
    r"|(?:ticket|case|reference) (?:number|id|no\.?) (?:is|has been)|eingangsbest[äa]tigung|best[äa]tigen (?:hiermit )?den eingang",
    re.IGNORECASE,
)
LATER_BODY = re.compile(
    r"(?:we|our team) will (?:get back|respond|reply|be in touch|contact you|process|review)|will be (?:processed|reviewed|handled)"
    r"|(?:wir|unser team) (?:werden|wird) (?:uns|ihre|ihnen|sich)|wird (?:umgehend |schnellstm[öo]glich )?bearbeitet"
    r"|wir melden uns|within (?:30|thirty|45) days|within (?:one|a|1) month|innerhalb (?:von |eines )?(?:30 tagen|einem monat|eines monats)"
    r"|has been (?:received|logged|forwarded)|in bearbeitung",
    re.IGNORECASE,
)

TICKET_PATTERNS = (
    re.compile(
        r"(?:ticket|case|request|anfrage|vorgang|fall|reference|referenz|aktenzeichen|ref)"
        r"[\s-]*(?:id|no\.?|nr\.?|number|nummer)?[\s:#-]*#?([A-Z0-9][A-Z0-9-]{3,20})",
        re.IGNORECASE,
    ),
    re.compile(r"\[#?([A-Z]{0,6}-?\d{4,12})\]"),
    re.compile(r"#(\d{4,12})\b"),
)

SUGGEST_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "verify",
        re.compile(
            r"please (?:verify|confirm) your|verify your (?:identity|e-?mail|request)|click (?:on )?(?:the|this) (?:link|button)"
            r"|verification (?:link|code)|proof of (?:identity|residence|address)|copy of your (?:id|passport|identity)"
            r"|bitte best[äa]tigen sie|klicken sie (?:bitte )?auf (?:den|diesen) link|identit[äa]tsnachweis|ausweiskopie"
            r"|kopie (?:ihres|des) (?:personal)?ausweis|verifizier",
            re.IGNORECASE,
        ),
    ),
    (
        "form",
        re.compile(
            r"(?:use|submit|complete|fill (?:in|out)) (?:our|the) (?:online |web |privacy |dsar )?(?:form|portal)"
            r"|privacy (?:request )?portal|web ?form|online[- ]formular|(?:über|ueber) unser (?:online-?)?formular"
            r"|opt[- ]?out (?:page|tool|link|site|form|portal)|opt-out-seite|visit our opt[- ]?out|(?:set|manage) your (?:privacy )?preferences"
            r"|kontaktformular|datenschutzportal",
            re.IGNORECASE,
        ),
    ),
    (
        "deleted",
        re.compile(
            r"(?:have|has been|have been|were|was) (?:permanently )?(?:deleted|erased|removed)|deleted (?:all )?your"
            r"|(?<!nicht )(?<!nicht mehr )gel[öo]scht|opted (?:you )?out|suppression list|sperrliste|do[- ]not[- ](?:contact|mail)"
            r"|werbesperre|widerspruch (?:wurde|haben wir)",
            re.IGNORECASE,
        ),
    ),
    (
        "no_data",
        re.compile(
            r"no (?:personal )?(?:data|information|records?) (?:about|on|of|relating to|for) you|(?:could|were) not (?:find|locate|identify)"
            r"|unable to (?:find|locate|identify)|no (?:matching )?records?|do not (?:hold|have|store) any"
            r"|keine (?:personenbezogenen )?(?:daten|informationen|eintr[äa]ge)|nicht in unser(?:er|en) (?:datenbank|systemen?)"
            r"|liegen (?:uns )?keine|sind bei uns nicht (?:gespeichert|gelistet)",
            re.IGNORECASE,
        ),
    ),
    (
        "refused",
        re.compile(
            r"(?:cannot|unable to|will not|are not able to) comply|we (?:must |have to )?decline|reject(?:ed)? your request"
            r"|abgelehnt|nicht nachkommen|legitimate interests? (?:outweigh|override)",
            re.IGNORECASE,
        ),
    ),
)

RULES = 2  # raised when the rules change: open replies are read once more with the new ones

OUR_REF = re.compile(r"^DI-", re.IGNORECASE)


@dataclass
class Reading:
    auto: bool = False
    marked: bool = False  # flagged as automatic in its headers, not only worded like it
    suggest: str | None = None
    tickets: list[str] = field(default_factory=list)


def tickets(text: str) -> list[str]:
    """The company's ticket numbers in a subject or the start of a mail; never our own reference."""
    found: list[str] = []
    for pattern in TICKET_PATTERNS:
        for match in pattern.finditer(text or ""):
            value = match.group(1).strip("-").upper()
            if len(value) >= 4 and any(c.isdigit() for c in value) and not OUR_REF.match(value) and value not in found:
                found.append(value)
    return found[:5]


def _auto_header(headers: str) -> bool:
    for line in (headers or "").splitlines():
        name, _, value = line.partition(":")
        name, value = name.strip().lower(), value.strip().lower()
        if name == "auto-submitted" and value and value != "no":
            return True
        if name in AUTO_HEADERS:
            return True
        if name == "precedence" and value in ("auto_reply", "auto-reply"):
            return True
    return False


def read(subject: str, body: str = "", headers: str = "") -> Reading:
    """What a reply is. The suggestion wins over "auto": an automatic mail that already says "deleted" is an answer."""
    text = f"{subject}\n{body[:20000]}"
    suggest = next((name for name, rule in SUGGEST_RULES if rule.search(text)), None)
    head = body[:2000]
    marked = _auto_header(headers)
    worded = bool(
        AUTO_SUBJECT.search(subject or "")
        or RECEIPT_BODY.search(head)
        or (AUTO_BODY.search(head) and LATER_BODY.search(head))
    )
    return Reading(
        auto=not suggest and (marked or worded), marked=marked, suggest=suggest, tickets=tickets(f"{subject}\n{head}")
    )
