"""Index the local web thumbnails and their dominant packaging colors.

From the project root, run python -m tools.catalog.photo_palette after adding a
frontend/public/photos/<catalog id>.webp. Only maintenance needs Pillow.
No source image is modified. The hand-picked tints in packaging.json take
precedence, including the sprites and transparent cutouts.
"""
from colorsys import hsv_to_rgb, rgb_to_hsv
from collections import Counter
from pathlib import Path
import json

from PIL import Image

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def packaging_tint(path):
    with Image.open(path) as image:
        if image.format != "WEBP" or min(image.size) < 20:
            raise ValueError(f"Invalid thumbnail {path}")
        image.load()
        # Sample a grid rather than letting the white studio backdrop dominate.
        bins = Counter()
        samples = 0
        for y in range(0, image.height, max(1, image.height // 32)):
            for x in range(0, image.width, max(1, image.width // 32)):
                r, g, b, *alpha = image.getpixel((x, y))
                if alpha and alpha[0] < 160:
                    continue
                samples += 1
                hue, sat, value = rgb_to_hsv(r / 255, g / 255, b / 255)
                if sat >= 0.14 and value > 0.22:
                    bins[round(hue * 30) % 30] += sat * value
    if not bins or sum(bins.values()) < samples * 0.025:
        return None  # Neutral packaging. Use the scent instead.
    peak = max(bins, key=lambda h: 2 * bins[h] + bins[(h - 1) % 30] + bins[(h + 1) % 30])
    rgb = hsv_to_rgb(peak / 30, 0.27, 0.94 if peak < 5 or peak > 24 else 0.87)
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


if __name__ == "__main__":
    files = sorted((FRONTEND / "public/photos").glob("*.webp"))
    tints = {path.stem: packaging_tint(path) for path in files}
    (FRONTEND / "src/thumbnailTints.json").write_text(json.dumps(tints, indent=2) + "\n")
    print(f"Indexed {len(files)} photos, {sum(bool(x) for x in tints.values())} color matches")
