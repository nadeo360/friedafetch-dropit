#!/usr/bin/env python3
"""Build the dev preview of the Drop It panel with example data (no real person, no real letters).

    python3 tools/preview/build.py                       # expects ~/ha-icloud-mcp (Frieda) or FRIEDA_DIR
    python3 -m http.server -d tools/preview/dist 8768    # then open http://127.0.0.1:8768/dropit.html

?dark=1 dark theme, ?tab=brokers|tasks start tab, ?live=1 live mode, ?empty=1 a fresh entry.
"""

from __future__ import annotations

import json
import os
import random
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIST = HERE / "dist"
FRIEDA = Path(os.environ.get("FRIEDA_DIR", Path.home() / "ha-icloud-mcp"))
STATUSES = (
    ["sent"] * 30
    + ["queued"] * 25
    + ["done"] * 12
    + ["reminded"] * 5
    + ["answered", "answered", "overdue", "failed", "action", "excluded"]
)


def iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def rows() -> list[dict]:
    catalog = json.loads((ROOT / "custom_components/friedafetch_dropit/data/brokers.json").read_text(encoding="utf-8"))
    rnd = random.Random(7)  # noqa: S311 - example data only
    now = datetime.now(UTC)
    out = []
    for i, b in enumerate(catalog["brokers"]):
        if b["region"] == "eu" and not ({"de", "all"} & set(b["countries"]) or not b["countries"]):
            continue
        if "credit" in b["categories"]:
            continue
        status = STATUSES[i] if i < len(STATUSES) else ("form" if not b["email"] else "new")
        sent = now - timedelta(days=rnd.randint(3, 40))
        row = {
            **{k: b.get(k, "") for k in ("id", "name", "email", "webform", "web", "region", "categories", "source")},
            "needs_id": False,
            "kind": "erasure",
            "in_scope": True,
            "status": status,
            "ref": None,
            "round": 0,
            "test": False,
            "history": [],
            "reply": None,
            "error": None,
        }
        if status not in ("new", "queued", "form", "excluded"):
            row.update(
                ref=f"DI-{rnd.choice('ABCDEFGHJKLMN')}{rnd.randint(10000, 99999)}"[:9],
                round=1,
                sent_at=iso(sent),
                due_at=iso(sent + timedelta(days=30)),
            )
            row["history"] = [{"t": iso(sent - timedelta(minutes=5)), "ev": "queued"}, {"t": iso(sent), "ev": "sent"}]
        if status == "queued":
            row["queued_at"] = iso(now - timedelta(hours=1))
        if status == "reminded":
            row.update(reminded_at=iso(sent + timedelta(days=31)), reminder_due=iso(sent + timedelta(days=45)))
        if status in ("answered",):
            row["reply"] = {
                "from": "datenschutz@" + (b["email"].split("@")[-1] or "example.org"),
                "subject": "AW: Ihr Antrag " + (row["ref"] or ""),
                "date": iso(now - timedelta(days=1)),
                "suspicious": False,
                "suggest": rnd.choice(["deleted", "no_data", None, "deleted"]),
            }
            row["history"].append({"t": iso(now - timedelta(days=1)), "ev": "answered"})
        if status == "sent" and rnd.random() < 0.3:
            row["ack"] = {
                "from": "support@" + (b["email"].split("@")[-1] or "example.org"),
                "subject": "[Support Request received] " + (row["ref"] or ""),
                "date": iso(sent + timedelta(hours=1)),
                "suspicious": False,
            }
            row["tickets"] = [str(rnd.randint(100000, 999999))]
            row["history"].append({"t": iso(sent + timedelta(hours=1)), "ev": "acknowledged"})
        if status == "done":
            row.update(
                outcome=rnd.choice(["deleted", "no_data"]),
                done_at=iso(now - timedelta(days=2)),
                next_at=iso(now + timedelta(days=180)),
            )
            row["history"].append({"t": iso(now - timedelta(days=2)), "ev": f"done:{row['outcome']}"})
        if status == "failed":
            row["error"] = "bounced"
        out.append(row)
    return out


def main() -> None:
    shutil.rmtree(DIST, ignore_errors=True)
    (DIST / "friedafetch_static").mkdir(parents=True)
    shutil.copytree(ROOT / "custom_components/friedafetch_dropit/frontend", DIST / "dropit")
    shutil.copy(FRIEDA / "custom_components/friedafetch/frontend/ui.js", DIST / "friedafetch_static/ui.js")
    shutil.copy(HERE / "dropit.html", DIST / "dropit.html")
    (DIST / "rows.json").write_text(json.dumps(rows(), ensure_ascii=False), encoding="utf-8")
    print(f"built {DIST}")


if __name__ == "__main__":
    main()
