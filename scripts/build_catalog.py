#!/usr/bin/env python3
"""Build the broker catalogue of Frieda Drop It from open sources.

Sources (both may be redistributed; see NOTICE.md):
  * datenanfragen.de company database (github.com/datenanfragen/data, CC0-1.0): European data brokers,
    address brokers, ad-tech and credit agencies with their privacy contacts.
  * California Data Broker Registry (cppa.ca.gov/data_broker_registry, public record): data brokers registered
    with the California Privacy Protection Agency, with their contact e-mail and privacy-rights page.

Only companies whose *only* categories are address trading, advertising data or credit reporting are taken from
datenanfragen.de. Mixed entries (Google, Payback, comparison portals, shops) are left out on purpose: an erasure
request there could close the user's own account.

Usage:
  scripts/build_catalog.py --datenanfragen PATH/TO/data-checkout --cppa PATH/TO/registry.csv
  scripts/build_catalog.py --fetch          # downloads both sources into a temporary folder first

The result is written to custom_components/friedafetch_dropit/data/brokers.json (sorted, stable, reviewable diff).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess  # noqa: S404 - only for "git clone" of a fixed public URL in --fetch
import sys
import tempfile
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "custom_components" / "friedafetch_dropit" / "data" / "brokers.json"
DATENANFRAGEN_GIT = "https://github.com/datenanfragen/data.git"
CPPA_CSV = "https://cppa.ca.gov/data_broker_registry/registry.csv"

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


def from_datenanfragen(path: Path) -> list[dict]:
    brokers = []
    for file in sorted((path / "companies").glob("*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))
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


def from_cppa(path: Path) -> list[dict]:
    brokers = []
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):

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


def fetch(tmp: Path) -> tuple[Path, Path]:
    da = tmp / "datenanfragen"
    subprocess.run(["git", "clone", "-q", "--depth", "1", DATENANFRAGEN_GIT, str(da)], check=True)  # noqa: S603, S607
    csv_path = tmp / "registry.csv"
    with urllib.request.urlopen(CPPA_CSV, timeout=60) as resp:  # noqa: S310 - fixed https URL
        csv_path.write_bytes(resp.read())
    return da, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datenanfragen", type=Path)
    parser.add_argument("--cppa", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.fetch:
            args.datenanfragen, args.cppa = fetch(Path(tmp))
        if not args.datenanfragen or not args.cppa:
            parser.error("give --datenanfragen and --cppa, or --fetch")
        brokers = merge(from_datenanfragen(args.datenanfragen), from_cppa(args.cppa))
    catalog = {
        "version": datetime.now(UTC).strftime("%Y.%m.%d"),
        "sources": {
            "datenanfragen": {"url": "https://github.com/datenanfragen/data", "license": "CC0-1.0"},
            "cppa": {"url": "https://cppa.ca.gov/data_broker_registry/", "license": "public record"},
        },
        "brokers": brokers,
    }
    args.out.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    by = {}
    for b in brokers:
        key = (b["region"], "email" if b["email"] else "form")
        by[key] = by.get(key, 0) + 1
    print(f"{len(brokers)} brokers → {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    for key, n in sorted(by.items()):
        print(f"  {key[0]} {key[1]}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
