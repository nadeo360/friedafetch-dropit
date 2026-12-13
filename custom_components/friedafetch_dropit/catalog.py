"""The broker catalogue shipped with the integration (built by scripts/build_catalog.py from open sources)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CATALOG_FILE = Path(__file__).parent / "data" / "brokers.json"
GERMAN = {"de", "at", "ch", "li"}


@dataclass(frozen=True, slots=True)
class Broker:
    id: str
    name: str
    email: str
    webform: str
    web: str
    countries: tuple[str, ...]
    region: str  # "eu" or "us"
    categories: tuple[str, ...]
    needs_id: bool
    verified: bool
    source: str

    @property
    def credit(self) -> bool:
        """Credit agencies get an access request only: deleting their records is rarely allowed or wise."""
        return "credit" in self.categories

    @property
    def kind(self) -> str:
        return "access" if self.credit else "erasure"

    @property
    def domain(self) -> str:
        return self.email.rsplit("@", 1)[-1] if "@" in self.email else ""

    def relevant_for(self, country: str) -> bool:
        return not self.countries or "all" in self.countries or country in self.countries or country == "other"

    def language(self, country: str) -> str:
        """German for German-speaking brokers when the user lives there, English otherwise."""
        if self.region != "eu" or country not in GERMAN:
            return "en"
        return "de" if any(c in GERMAN for c in self.countries) else "en"

    def as_stored(self) -> dict[str, Any]:
        """The broker as in data/brokers.json."""
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "webform": self.webform,
            "web": self.web,
            "countries": list(self.countries),
            "region": self.region,
            "categories": list(self.categories),
            "needs_id": self.needs_id,
            "verified": self.verified,
            "source": self.source,
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "webform": self.webform,
            "web": self.web,
            "region": self.region,
            "categories": list(self.categories),
            "needs_id": self.needs_id,
            "source": self.source,
            "kind": self.kind,
        }


class Catalog:
    """All brokers, indexed by id."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.version = str(data.get("version") or "")
        self.sources = dict(data.get("sources") or {})
        self.brokers: dict[str, Broker] = {}
        for raw in data.get("brokers") or []:
            broker = Broker(
                id=str(raw["id"]),
                name=str(raw["name"]),
                email=str(raw.get("email") or ""),
                webform=str(raw.get("webform") or ""),
                web=str(raw.get("web") or ""),
                countries=tuple(raw.get("countries") or ()),
                region=str(raw.get("region") or "eu"),
                categories=tuple(raw.get("categories") or ()),
                needs_id=bool(raw.get("needs_id")),
                verified=bool(raw.get("verified")),
                source=str(raw.get("source") or ""),
            )
            self.brokers[broker.id] = broker

    @classmethod
    def load(cls, path: Path = CATALOG_FILE) -> Catalog:
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def get(self, broker_id: str) -> Broker | None:
        return self.brokers.get(broker_id)

    def in_scope(self, *, country: str, eu: bool, us: bool, credit: bool) -> list[Broker]:
        """The brokers a round writes to, in a stable order (European first: they answer fastest)."""
        out = []
        for b in self.brokers.values():
            if b.region == "eu" and not (eu and b.relevant_for(country)):
                continue
            if b.region == "us" and not us:
                continue
            if b.credit and not credit:
                continue
            out.append(b)
        return sorted(out, key=lambda b: (b.region != "eu", b.name.lower()))

    def by_domain(self) -> dict[str, list[str]]:
        index: dict[str, list[str]] = {}
        for b in self.brokers.values():
            if b.domain:
                index.setdefault(b.domain, []).append(b.id)
        return index
