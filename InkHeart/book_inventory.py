#!/usr/bin/env python3
"""Create a CSV inventory of ebook files in a directory."""

import argparse
import csv
from collections import Counter
import os
import re
import struct
import sys
from datetime import datetime
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_SCAN_DIR = Path(r"D:\documents")
BOOK_EXTENSIONS = {
    ".azw",
    ".azw3",
    ".azw4",
    ".cbz",
    ".cbr",
    ".djvu",
    ".doc",
    ".docx",
    ".epub",
    ".fb2",
    ".kfx",
    ".mobi",
    ".pdf",
    ".txt",
}
SOURCE_MARKER = " (z-library.sk"
ASIN_SUFFIX = re.compile(r"_B[A-Z0-9]{10}(?:_sample)?$", re.IGNORECASE)
KRDS_SIGNATURE = b"\x00\x00\x00\x00\x00\x1a\xb1\x26"
KRDS_EXTENSIONS = {".azw3f", ".azw3r", ".mbp1", ".mbs", ".yjf", ".yjr"}


def _trailing_parenthetical_start(text: str) -> int:
    if not text.endswith(")"):
        return -1

    depth = 0
    for index in range(len(text) - 1, -1, -1):
        if text[index] == ")":
            depth += 1
        elif text[index] == "(":
            depth -= 1
            if depth == 0:
                return index
    return -1


def get_title_and_author(filename: str) -> tuple[str, str]:
    stem = Path(filename).stem
    author = "Not listed in filename"

    marker_at = stem.casefold().find(SOURCE_MARKER.casefold())
    if marker_at >= 0:
        clean_stem = stem[:marker_at].rstrip()
        group_at = _trailing_parenthetical_start(clean_stem)
        if group_at >= 0:
            candidate = clean_stem[group_at + 1 : -1].strip()
            if candidate:
                author = candidate
                stem = clean_stem[:group_at].rstrip()
            else:
                stem = clean_stem
        else:
            stem = clean_stem
    else:
        title, separator, candidate = stem.rpartition(" - ")
        if separator and title.strip() and candidate.strip():
            stem = title.strip()
            author = candidate.strip()

    stem = ASIN_SUFFIX.sub("", stem)
    if stem.casefold().endswith("_sample"):
        stem = stem[: -len("_sample")]

    return stem.strip(), author


def _normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip().casefold()


def iter_book_files(scan_dir: Path):
    def raise_walk_error(error: OSError) -> None:
        raise error

    for current_dir, directories, filenames in os.walk(
        scan_dir, topdown=True, onerror=raise_walk_error, followlinks=False
    ):
        directories[:] = [
            name for name in directories if not name.casefold().endswith(".sdr")
        ]
        for filename in filenames:
            path = Path(current_dir) / filename
            if filename.startswith("._"):
                continue
            if path.suffix.casefold() in BOOK_EXTENSIONS:
                yield path


class _KrdsReader:
    def __init__(self, data: bytes):
        self.data = data
        self.offset = 0

    def _take(self, size: int) -> bytes:
        end = self.offset + size
        if size < 0 or end > len(self.data):
            raise ValueError("truncated Kindle sidecar record")
        value = self.data[self.offset:end]
        self.offset = end
        return value

    def _unpack(self, fmt: str):
        return struct.unpack(fmt, self._take(struct.calcsize(fmt)))[0]

    def _utf(self) -> str:
        is_empty = self.read(0)
        if is_empty:
            return ""
        length = self._unpack(">H")
        return self._take(length).decode("utf-8")

    def read(self, value_type: int | None = None):
        if value_type is None:
            value_type = self._unpack(">b")

        if value_type == 0:
            value = self._unpack(">b")
            if value not in (0, 1):
                raise ValueError("invalid boolean in Kindle sidecar record")
            return value == 1
        if value_type == 1:
            return self._unpack(">i")
        if value_type == 2:
            return self._unpack(">q")
        if value_type == 3:
            return self._utf()
        if value_type == 4:
            return self._unpack(">d")
        if value_type == 5:
            return self._unpack(">h")
        if value_type == 6:
            return self._unpack(">f")
        if value_type == 7:
            return self._unpack(">b")
        if value_type == 9:
            return self._take(1).decode("utf-8")
        if value_type == -2:
            name = self._utf()
            values = []
            while self.offset < len(self.data):
                next_type = struct.unpack_from(">b", self.data, self.offset)[0]
                if next_type == -1:
                    self.offset += 1
                    return name, values
                values.append(self.read())
            raise ValueError("unterminated Kindle sidecar object")

        raise ValueError(f"unsupported Kindle sidecar value type: {value_type}")


def _parse_krds(data: bytes) -> list[tuple[str, list]]:
    if not data.startswith(KRDS_SIGNATURE):
        return []

    reader = _KrdsReader(data)
    reader.offset = len(KRDS_SIGNATURE)
    version = reader.read()
    if version != 1:
        raise ValueError(f"unsupported Kindle sidecar version: {version}")
    object_count = reader.read()
    if not isinstance(object_count, int) or not 0 <= object_count <= 10000:
        raise ValueError("invalid object count in Kindle sidecar record")

    objects = []
    for _ in range(object_count):
        value = reader.read()
        if not isinstance(value, tuple) or len(value) != 2:
            raise ValueError("unexpected top-level value in Kindle sidecar record")
        objects.append(value)
    if reader.offset != len(data):
        raise ValueError("unexpected trailing data in Kindle sidecar record")
    return objects


def _format_millis(value) -> str:
    if not isinstance(value, int) or value < 0:
        return ""
    try:
        return datetime.fromtimestamp(value / 1000).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return ""


def get_reading_state(book_path: Path) -> tuple[str, str]:
    sidecar_dir = book_path.with_name(f"{book_path.stem}.sdr")
    if not sidecar_dir.is_dir():
        return "", ""

    candidates = []
    for sidecar_path in sidecar_dir.rglob("*"):
        if not sidecar_path.is_file() or sidecar_path.suffix.casefold() not in KRDS_EXTENSIONS:
            continue

        try:
            objects = _parse_krds(sidecar_path.read_bytes())
        except (UnicodeDecodeError, ValueError, struct.error) as error:
            print(
                f"Warning: could not read Kindle progress data in {sidecar_path}: {error}",
                file=sys.stderr,
            )
            continue

        for name, values in objects:
            position = ""
            timestamp = None
            priority = 0

            if name == "updated_lpr" and len(values) >= 2:
                position, timestamp, priority = values[0], values[1], 3
            elif name == "lpr" and len(values) >= 3 and isinstance(values[0], int):
                position, timestamp, priority = values[1], values[2], 2
            elif name == "lpr" and values and isinstance(values[0], str):
                position, priority = values[0], 2
            elif name == "erl" and values:
                position, priority = values[0], 1

            if isinstance(position, str) and position:
                candidates.append(
                    (timestamp if isinstance(timestamp, int) and timestamp >= 0 else -1,
                     priority,
                     position,
                     _format_millis(timestamp),
                     sidecar_path.suffix[1:].upper())
                )

    if not candidates:
        return "", ""

    _, _, position, updated_at, _source = max(candidates)
    return position, updated_at


def build_inventory(scan_dir: Path) -> list[dict[str, str]]:
    rows = []
    for book_path in iter_book_files(scan_dir):
        title, author = get_title_and_author(book_path.name)
        reading_position, reading_position_updated = get_reading_state(book_path)
        if reading_position and reading_position_updated:
            last_opened = reading_position_updated
            last_opened_source = "Kindle reading-position timestamp"
        else:
            last_opened = datetime.fromtimestamp(book_path.stat().st_mtime).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            last_opened_source = "File modified time"

        rows.append(
            {
                "Book Name": title,
                "Author": author,
                "Last Opened": last_opened,
                "Last Opened Source": last_opened_source,
                "Reading Status": "Reading" if reading_position else "New",
                "Format": book_path.suffix[1:].upper(),
                "File": str(book_path.relative_to(scan_dir)),
            }
        )

    return sorted(
        rows,
        key=lambda row: (row["Book Name"].casefold(), row["Author"].casefold()),
    )


def summarize_inventory(
    rows: list[dict[str, str]],
) -> tuple[list[list[dict[str, str]]], list[dict[str, str]]]:
    books_by_title: dict[str, list[dict[str, str]]] = {}
    sample_files = []
    for row in rows:
        title_key = _normalize_title(row["Book Name"])
        books_by_title.setdefault(title_key, []).append(row)
        if Path(row["File"]).stem.casefold().endswith("_sample"):
            sample_files.append(row)

    duplicates = [
        books for books in books_by_title.values() if len(books) > 1
    ]
    return duplicates, sample_files


def resolve_input_path(value: str) -> Path:
    path = Path(value.strip().strip('"'))
    if not path.is_absolute():
        path = PROJECT_DIR / path
    return path.resolve()


def is_accessible_directory(path: Path) -> bool:
    try:
        with os.scandir(path):
            return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scan a folder for ebook files and save a CSV inventory."
    )
    parser.add_argument(
        "directory",
        nargs="?",
        help="Folder to scan. Relative paths are resolved from this project folder.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="CSV output path. Relative paths are resolved from this project folder.",
    )
    args = parser.parse_args()

    if args.directory is not None:
        directory_input = args.directory
    elif is_accessible_directory(DEFAULT_SCAN_DIR):
        directory_input = str(DEFAULT_SCAN_DIR)
    else:
        directory_input = input(
            f"Default folder is not accessible: {DEFAULT_SCAN_DIR}\n"
            f"Enter the folder to scan (relative to {PROJECT_DIR} or an absolute path): "
        )
    scan_dir = resolve_input_path(directory_input)
    if not scan_dir.is_dir():
        print(f"Error: scan directory does not exist: {scan_dir}", file=sys.stderr)
        return 2
    if scan_dir.name.casefold().endswith(".sdr"):
        print("Error: a Kindle .sdr sidecar folder is not a book directory.", file=sys.stderr)
        return 2

    if args.output:
        output_path = resolve_input_path(args.output)
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = PROJECT_DIR / f"BookInventory_{stamp}.csv"

    if output_path.resolve() == scan_dir:
        print("Error: output path must be a CSV file, not the scan directory.", file=sys.stderr)
        return 2
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows = build_inventory(scan_dir)
    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "Book Name",
                "Author",
                "Last Opened",
                "Last Opened Source",
                "Reading Status",
                "Format",
                "File",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    duplicates, sample_files = summarize_inventory(rows)
    extra_duplicate_files = sum(len(books) - 1 for books in duplicates)
    divider = "-" * 60
    print(f"Scanned directory: {scan_dir}")
    print(f"Found {len(rows)} book files.")
    print(divider)
    print("Book files by format:")
    format_counts = Counter(row["Format"] for row in rows)
    if format_counts:
        for book_format, count in sorted(format_counts.items()):
            print(f"  - {book_format}: {count}")
            print()
    else:
        print("  - none")
        print()

    if duplicates:
        print(divider)
        print(
            f"Potential duplicate titles: {len(duplicates)} groups "
            f"({extra_duplicate_files} extra files)."
        )
        for books in duplicates:
            title = books[0]["Book Name"]
            files = "; ".join(book["File"] for book in books)
            print(f"  - {title} ({len(books)} files): {files}")
            print()

    if sample_files:
        print(divider)
        print(
            f"Sample files: {len(sample_files)} "
            "(filename ends in _sample; Kindle/Amazon availability cannot be checked locally)."
        )
        for book in sample_files:
            print(f"  - {book['Book Name']} [{book['File']}]")
            print()

    print(divider)
    print(f"CSV saved to: {output_path.resolve()}")
    print(divider)
    print(
        "Last Opened uses the Kindle reading-position timestamp when available, "
        "otherwise the book file's modified time. New means no supported saved "
        "reading position was found; it does not prove the book was never opened."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
