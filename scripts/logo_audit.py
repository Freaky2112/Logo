


#!/usr/bin/env python3

from pathlib import Path
from collections import defaultdict
from xml.etree import ElementTree as ET
from PIL import Image
import argparse
import hashlib

LOGO_DIR = Path("Logo")
INVENTORY = Path("LOGO-INVENTORY.md")
MAX_SIZE_MB = 5

EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif",
    ".webp", ".bmp", ".tif", ".tiff",
    ".ico", ".svg"
}


def sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()


def validate_image(path):
    if path.suffix.lower() == ".svg":
        root = ET.parse(path).getroot()

        if root.tag.split("}")[-1].lower() != "svg":
            raise ValueError("Invalid SVG root element")

        return "SVG", "Vector"

    with Image.open(path) as image:
        image.verify()

    with Image.open(path) as image:
        return (
            image.format,
            f"{image.width} x {image.height}"
        )


def human_size(size):
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024

    return f"{size:.1f} TB"


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--remove-duplicates",
        action="store_true"
    )

    args = parser.parse_args()

    if not LOGO_DIR.is_dir():
        raise SystemExit("ERROR: Logo directory not found")

    files = sorted(
        path for path in LOGO_DIR.rglob("*")
        if path.is_file()
        and path.suffix.lower() in EXTENSIONS
    )

    if not files:
        raise SystemExit("ERROR: No images found")

    errors = []
    hashes = defaultdict(list)
    inventory = []

    max_bytes = MAX_SIZE_MB * 1024 * 1024

    for path in files:
        relative = path.as_posix()
        size = path.stat().st_size

        if size == 0:
            errors.append(f"{relative}: Empty file")
            continue

        try:
            image_format, dimensions = validate_image(path)
        except Exception as error:
            errors.append(f"{relative}: {error}")
            continue

        digest = sha256(path)

        hashes[digest].append(path)

        if size > max_bytes:
            print(
                f"WARNING: {relative} is "
                f"{human_size(size)}"
            )

        inventory.append({
            "path": relative,
            "format": image_format,
            "dimensions": dimensions,
            "size": human_size(size),
            "hash": digest[:12]
        })

        print(f"OK: {relative}")


    # Detect and optionally remove duplicates.
    removed = set()

    # Preferred formats: lower number wins.
    format_priority = {
        ".svg": 0,
        ".png": 1,
        ".webp": 2,
        ".jpg": 3,
        ".jpeg": 3,
        ".gif": 4,
        ".ico": 5,
        ".bmp": 6,
        ".tif": 7,
        ".tiff": 7,
    }

    def duplicate_priority(path):
        return (
            format_priority.get(path.suffix.lower(), 99),
            len(path.name),
            path.name.lower(),
            path.as_posix().lower()
        )

    for digest, group in hashes.items():

        if len(group) < 2:
            continue

        # Best candidate is always first.
        ranked = sorted(group, key=duplicate_priority)

        keep = ranked[0]
        duplicates = ranked[1:]

        print("\nDUPLICATES FOUND:")
        print(f"KEEP: {keep}")

        for path in duplicates:
            print(f"DELETE: {path}")

        if args.remove_duplicates:
            for duplicate in duplicates:
                duplicate.unlink()
                removed.add(duplicate)
                print(f"REMOVED: {duplicate}")


    # Generate inventory without removed files.
    inventory = [
        item for item in inventory
        if Path(item["path"]) not in removed
    ]

    lines = [
        "# Logo Inventory",
        "",
        "<!-- Automatically generated. Do not edit manually. -->",
        "",
        f"Total logos: {len(inventory)}",
        "",
        "| File | Format | Dimensions | Size | SHA-256 |",
        "|---|---|---|---|---|"
    ]

    for item in inventory:
        lines.append(
            f"| {item['path']} "
            f"| {item['format']} "
            f"| {item['dimensions']} "
            f"| {item['size']} "
            f"| `{item['hash']}` |"
        )

    INVENTORY.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    print("\nInventory generated!")
    print(f"Logos: {len(inventory)}")
    print(f"Duplicates removed: {len(removed)}")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")

        raise SystemExit(1)

    print("\nAll checks passed!")


if __name__ == "__main__":
    main()
