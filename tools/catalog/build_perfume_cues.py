"""Regenerate the deployment weights from a local perfume CSV. No network or database."""
import argparse
import json
import os
from pathlib import Path

from model.cold_start import BUNDLE, build, perfume_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("perfumes", type=Path)
    parser.add_argument("--out", type=Path, default=BUNDLE)
    args = parser.parse_args()
    # Rebuilding must also work when the current bundle is absent or stale.
    os.environ["SCENTBOOK_QUIZ_NOTES"] = "catalog"
    from backend.library_api import CATALOG
    bundle = perfume_bundle(CATALOG, build(CATALOG, args.perfumes))
    args.out.write_text(json.dumps(bundle, sort_keys=True, indent=2) + "\n", encoding="utf8")
    print(f"Updated cues for {len(bundle['updates'])} perfumes in {args.out}")


if __name__ == "__main__":
    main()
