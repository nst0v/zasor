"""Build responsive copies of existing illustrations and a social preview.

Run from any directory with the project's Python/Pillow environment. Original
assets are preserved. No customer uploads or database records are changed.
"""

from pathlib import Path

from PIL import Image, ImageOps

IMAGES = Path(__file__).resolve().parents[1] / "static" / "img"


def main():
    for name in ("rakovina", "house", "commerce", "road"):
        source = IMAGES / "work-scenarios" / f"{name}.webp"
        with Image.open(source) as original:
            for width in (320, 640):
                height = round(original.height * width / original.width)
                result = original.resize((width, height), Image.Resampling.LANCZOS)
                destination = source.with_name(f"{name}-{width}.webp")
                result.save(destination, "WEBP", quality=80, method=6)
                print(f"{destination.relative_to(IMAGES)}: {destination.stat().st_size} bytes")
    with Image.open(IMAGES / "hero-service-van.png") as original:
        result = ImageOps.fit(original.convert("RGB"), (1200, 630), Image.Resampling.LANCZOS)
        destination = IMAGES / "social-preview.jpg"
        result.save(destination, "JPEG", quality=85, optimize=True, progressive=True)
        print(f"{destination.name}: {destination.stat().st_size} bytes")


if __name__ == "__main__":
    main()
