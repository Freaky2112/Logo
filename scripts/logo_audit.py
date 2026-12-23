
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

FORMAT_PRIORITY = {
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


def duplicate_priority(path):

    return (
        FORMAT_PRIORITY.get(path.suffix.lower(), 99),
        len(path.name),
        path.name.lower(),
        path.as_posix().lower()
    )


def main():

    parser = argparse.ArgumentParser(
        description="Freaky's Logo Collection Auditor"
    )

    parser.add_argument(
        "--remove-duplicates",
        action="store_true",
        help="Remove duplicate files"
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
    cleanup_report = []

    max_bytes = MAX_SIZE_MB * 1024 * 1024

    print("\n=== LOGO AUDIT ===\n")

    # Validate all images and calculate hashes.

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

    # Detect duplicates and select which file to keep.

    removed = set()

    print("\n=== DUPLICATE DETECTION ===\n")

    for digest, group in hashes.items():

        if len(group) < 2:
            continue

        ranked = sorted(
            group,
            key=duplicate_priority
        )

        keep = ranked[0]

        print(f"\nKEEP: {keep}")

        for duplicate in ranked[1:]:

            print(f"DUPLICATE: {duplicate}")

            cleanup_report.append({
                "kept": keep.as_posix(),
                "deleted": duplicate.as_posix(),
                "reason": "Identical SHA-256 content"
            })

            if args.remove_duplicates:

                duplicate.unlink()

                removed.add(duplicate)

                print(f"REMOVED: {duplicate}")

    # Generate inventory without deleted files.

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

    # Add cleanup history to inventory.

    lines.extend([
        "",
        "## Duplicate Cleanup Report",
        ""
    ])

    if cleanup_report:

        lines.extend([
            "| Kept | Deleted | Reason |",
            "|---|---|---|"
        ])

        for item in cleanup_report:

            lines.append(
                f"| {item['kept']} "
                f"| {item['deleted']} "
                f"| {item['reason']} |"
            )

    else:
        lines.append("No duplicates found.")

    INVENTORY.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    # Final report.

    print("\n=== SUMMARY ===")

    print(f"Images scanned: {len(files)}")
    print(f"Logos in inventory: {len(inventory)}")
    print(f"Duplicate files found: {len(cleanup_report)}")
    print(f"Duplicate files removed: {len(removed)}")

    if errors:

        print("\n=== ERRORS ===")

        for error in errors:
            print(f"ERROR: {error}")

        raise SystemExit(1)

    if cleanup_report and not args.remove_duplicates:
        print("\nDuplicates detected. Run with --remove-duplicates to clean them.")

    print("\nInventory generated!")
    print("Audit completed.")


if __name__ == "__main__":
    main()


