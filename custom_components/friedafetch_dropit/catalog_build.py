"""Build the broker catalogue from its two open sources (stdlib only: used by the integration and by the script).

Sources (both may be redistributed; see NOTICE.md):
  * datenanfragen.de company database (github.com/datenanfragen/data, CC0-1.0): European data brokers,
    address brokers, ad-tech and credit agencies with their privacy contacts.
  * California Data Broker Registry (cppa.ca.gov/data_broker_registry, public record).

Only companies whose *only* categories are address trading, advertising data or credit reporting are taken from
datenanfragen.de. Mixed entries (Google, Payback, comparison portals, shops) are left out on purpose: an erasure
request there could close the user's own account.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable
from datetime import UTC, datetime

DATENANFRAGEN_TARBALL = "https://codeload.github.com/datenanfragen/data/tar.gz/refs/heads/master"
DATENANFRAGEN_GIT = "https://github.com/datenanfragen/data.git"
CPPA_CSV = "https://cppa.ca.gov/data_broker_registry/registry.csv"
SOURCES = {
    "datenanfragen": {"url": "https://github.com/datenanfragen/data", "license": "CC0-1.0"},
    "cppa": {"url": "https://cppa.ca.gov/data_broker_registry/", "license": "public record"},
}

BROKER_CATEGORIES = {"addresses": "addresses", "ads": "ads", "credit agency": "credit"}
# mixed entries that are data brokers all the same (checked by hand)
ALLOW_MIXED = {"neustar"}
EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
SLUG = re.compile(r"[^a-z0-9]+")


def clean_email(value: str) -> str:
    value = (value or "").strip().strip(".,;").replace(" [at] ", "@").replace("[at]", "@").replace(" ", "")
    value = value.removeprefix("mailto:")
    return value.lower() if EMAIL.match(value) else ""


def clean_url(value: str) -> str:
    value = (value or "").strip()
    if not value or " " in value or len(value) > 300:
        return ""
    if not value.startswith(("http://", "https://")):
        value = "https://" + value
    return value if re.match(r"^https?://[^\s/]+\.[^\s/]+", value) else ""


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1] if "@" in email else ""


def from_datenanfragen(files: Iterable[bytes | str]) -> list[dict]:
    """Brokers from the company records of datenanfragen.de (the JSON files of its companies/ folder)."""
    brokers = []
    for raw in files:
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or not data.get("slug") or not data.get("name"):
                continue
        except ValueError:
            continue
        cats = data.get("categories") or []
        ours = [BROKER_CATEGORIES[c] for c in cats if c in BROKER_CATEGORIES]
        if not ours:
            continue
        if any(c not in BROKER_CATEGORIES for c in cats) and data["slug"] not in ALLOW_MIXED:
            continue
        countries = [c.lower() for c in data.get("relevant-countries") or []]
        email = clean_email(data.get("email", ""))
        webform = clean_url(data.get("webform", ""))
        if not email and not webform:
            continue
        brokers.append(
            {
                "id": f"da-{data['slug']}",
                "name": data["name"].strip(),
                "email": email,
                "webform": webform,
                "web": clean_url(data.get("web", "")),
                "countries": countries,  # empty = relevant everywhere
                "region": "eu",
                "categories": sorted(set(ours)),
                "needs_id": bool(data.get("needs-id-document")),
                "verified": data.get("quality") == "verified",
                "source": "datenanfragen",
            }
        )
    return brokers


def from_cppa(text: str) -> list[dict]:
    """Brokers from the California Data Broker Registry (its CSV export)."""
    brokers = []
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):

        def get(prefix: str, row: dict[str, str] = row) -> str:
            return next((v for k, v in row.items() if k and k.startswith(prefix)), "")

        name = (get("Data broker name") or "").strip()
        if not name:
            continue
        dba = (get("Doing Business As") or "").strip()
        email = clean_email(get("Data broker primary contact email"))
        rights = clean_url(get("Data broker's primary website that contains details"))
        if not email and not rights:
            continue
        broker_id = (get("Broker ID") or "").strip() or SLUG.sub("-", name.lower()).strip("-")
        brokers.append(
            {
                "id": f"ca-{broker_id}",
                "name": f"{name} ({dba})" if dba and dba.lower() != name.lower() else name,
                "email": email,
                "webform": rights,
                "web": clean_url(get("Data broker primary website")),
                "countries": [],
                "region": "us",
                "categories": ["broker"],
                "needs_id": False,
                "verified": True,  # registered with the state agency
                "source": "cppa",
            }
        )
    return brokers


def merge(*lists: list[dict]) -> list[dict]:
    """Earlier lists win; a later broker is dropped when its e-mail domain or name is already known."""
    seen_domains: set[str] = set()
    seen_names: set[str] = set()
    seen_ids: set[str] = set()
    out = []
    for brokers in lists:
        for b in brokers:
            dom = domain_of(b["email"])
            name = SLUG.sub("", b["name"].lower())
            if b["id"] in seen_ids or (dom and dom in seen_domains) or name in seen_names:
                continue
            seen_ids.add(b["id"])
            seen_names.add(name)
            if dom:
                seen_domains.add(dom)
            out.append(b)
    return sorted(out, key=lambda b: (b["region"], b["name"].lower()))


def build(datenanfragen_files: Iterable[bytes | str], cppa_text: str, now: datetime | None = None) -> dict:
    """The catalogue as stored in data/brokers.json."""
    return {
        "version": (now or datetime.now(UTC)).strftime("%Y.%m.%d"),
        "sources": SOURCES,
        "brokers": merge(from_datenanfragen(datenanfragen_files), from_cppa(cppa_text)),
    }
