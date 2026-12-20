"""Build the care thumbnails from local copies of the selected listing photos.

Run python -m tools.catalog.build_thumbnails PATH_TO_JPEGS with Pillow installed.
Keep the original filenames from catalog/amazon_care.json in that directory.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "frontend/public"


def thumbnail(source, target, side):
    with Image.open(source) as image:
        if min(image.size) < 20 or max(image.size) > 6000:
            raise ValueError(f"Unexpected image dimensions {image.size}")
        image = ImageOps.exif_transpose(image)
        image.thumbnail((side, side), Image.Resampling.LANCZOS)
        image.save(target, "WEBP", quality=85, method=5)


def build(folder):
    rows = json.loads((ROOT / "catalog/amazon_care.json").read_bytes())
    output = PUBLIC / "care"
    output.mkdir(exist_ok=True)
    failed = []
    for row in rows:
        parent = row["amazonParent"]
        if not re.fullmatch("[A-Z0-9]{10}", parent) or row["id"] != "care-amz-" + parent:
            raise ValueError(row["id"])
        name = Path(urlsplit(row["image"]).path).name
        try:
            thumbnail(folder / name, output / (parent + ".webp"), 384)
        except (OSError, ValueError) as exc:
            failed.append(f"{parent} ({name}) {exc}")
    print(f"Built {len(rows) - len(failed)} of {len(rows)} care thumbnails.")
    if failed:
        raise SystemExit("\n".join(failed))
    thumbnail(PUBLIC / "discover.webp", PUBLIC / "discover-mobile.webp", 960)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
