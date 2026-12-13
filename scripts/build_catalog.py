#!/usr/bin/env python3
"""Build the broker catalogue of Frieda Drop It from open sources (logic: custom_components/.../catalog_build.py).

Usage:
  scripts/build_catalog.py --datenanfragen PATH/TO/data-checkout --cppa PATH/TO/registry.csv
  scripts/build_catalog.py --fetch          # downloads both sources into a temporary folder first

The result is written to custom_components/friedafetch_dropit/data/brokers.json (sorted, stable, reviewable diff).
The integration can also update its list itself (panel, tab Settings); this script refreshes the shipped one.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess  # noqa: S404 - only for "git clone" of a fixed public URL in --fetch
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "custom_components" / "friedafetch_dropit"
OUT = PACKAGE / "data" / "brokers.json"

# the build module has no Home Assistant imports; load it without importing the integration package
_spec = importlib.util.spec_from_file_location("catalog_build", PACKAGE / "catalog_build.py")
if _spec is None or _spec.loader is None:
    raise SystemExit("catalog_build.py not found")
cb = importlib.util.module_from_spec(_spec)
sys.modules["catalog_build"] = cb
_spec.loader.exec_module(cb)


def fetch(tmp: Path) -> tuple[Path, Path]:
    da = tmp / "datenanfragen"
    subprocess.run(["git", "clone", "-q", "--depth", "1", cb.DATENANFRAGEN_GIT, str(da)], check=True)  # noqa: S603, S607
    csv_path = tmp / "registry.csv"
    with urllib.request.urlopen(cb.CPPA_CSV, timeout=60) as resp:  # noqa: S310 - fixed https URL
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
        files = [f.read_bytes() for f in sorted((args.datenanfragen / "companies").glob("*.json"))]
        catalog = cb.build(files, args.cppa.read_text(encoding="utf-8-sig", errors="replace"))
    args.out.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    by: dict[tuple[str, str], int] = {}
    for b in catalog["brokers"]:
        key = (b["region"], "email" if b["email"] else "form")
        by[key] = by.get(key, 0) + 1
    print(
        f"{len(catalog['brokers'])} brokers → {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}"
    )
    for key, n in sorted(by.items()):
        print(f"  {key[0]} {key[1]}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
