from contextlib import redirect_stdout
from io import StringIO
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from book_inventory import build_inventory, get_reading_state, main, summarize_inventory


def _typed(value_type: int, payload: bytes) -> bytes:
    return bytes([value_type]) + payload


def _utf_body(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return b"\x00" + len(encoded).to_bytes(2, "big") + encoded


def _utf(value: str) -> bytes:
    return _typed(3, _utf_body(value))


def _long(value: int) -> bytes:
    return _typed(2, value.to_bytes(8, "big", signed=True))


def _object(name: str, children: list[bytes]) -> bytes:
    return _typed(254, _utf_body(name) + b"".join(children) + b"\xff")


def _reading_state(position: str, timestamp_ms: int) -> bytes:
    objects = [
        _object(
            "updated_lpr",
            [_utf(position), _long(timestamp_ms), _long(-1), _utf(""), _utf("")],
        )
    ]
    return (
        b"\x00\x00\x00\x00\x00\x1a\xb1\x26"
        + _long(1)
        + _typed(1, len(objects).to_bytes(4, "big", signed=True))
        + b"".join(objects)
    )


class BookInventoryTests(unittest.TestCase):
    def test_reads_latest_saved_position_from_sidecar(self):
        timestamp_ms = 1_760_000_000_000
        with tempfile.TemporaryDirectory() as temp_dir:
            book = Path(temp_dir) / "Example.mobi"
            book.touch()
            sidecar_dir = Path(temp_dir) / "Example.sdr"
            sidecar_dir.mkdir()
            (sidecar_dir / "reader.mbp1").write_bytes(
                _reading_state("LOC:42", timestamp_ms)
            )

            position, updated_at = get_reading_state(book)

        self.assertEqual(position, "LOC:42")
        self.assertEqual(
            updated_at,
            datetime.fromtimestamp(timestamp_ms / 1000).strftime("%Y-%m-%d %H:%M:%S"),
        )

    def test_inventory_uses_file_modified_time(self):
        modified_timestamp = 1_760_000_000
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            book = root / "Example.mobi"
            book.touch()
            os.utime(book, (modified_timestamp, modified_timestamp))

            row = build_inventory(root)[0]

        self.assertEqual(
            row["Last Opened"],
            datetime.fromtimestamp(modified_timestamp).strftime("%Y-%m-%d %H:%M:%S"),
        )
        self.assertEqual(
            row["Last Opened Source"], "File modified time"
        )
        self.assertEqual(row["Reading Status"], "New")
        self.assertNotIn("Current Reading Position (raw)", row)
        self.assertEqual(row["File"], "Example.mobi")

    def test_inventory_uses_saved_position_time_and_marks_reading(self):
        position_timestamp = 1_760_000_000_000
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            book = root / "Example.mobi"
            book.touch()
            sidecar_dir = root / "Example.sdr"
            sidecar_dir.mkdir()
            (sidecar_dir / "reader.mbp1").write_bytes(
                _reading_state("LOC:42", position_timestamp)
            )

            row = build_inventory(root)[0]

        self.assertEqual(
            row["Last Opened"],
            datetime.fromtimestamp(position_timestamp / 1000).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
        )
        self.assertEqual(row["Last Opened Source"], "Kindle reading-position timestamp")
        self.assertEqual(row["Reading Status"], "Reading")

    def test_falls_back_to_modified_time_when_position_has_no_timestamp(self):
        modified_timestamp = 1_760_000_000
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            book = root / "Example.mobi"
            book.touch()
            os.utime(book, (modified_timestamp, modified_timestamp))
            sidecar_dir = root / "Example.sdr"
            sidecar_dir.mkdir()
            (sidecar_dir / "reader.mbp1").write_bytes(_reading_state("LOC:42", -1))

            row = build_inventory(root)[0]

        self.assertEqual(
            row["Last Opened"],
            datetime.fromtimestamp(modified_timestamp).strftime("%Y-%m-%d %H:%M:%S"),
        )
        self.assertEqual(row["Last Opened Source"], "File modified time")
        self.assertEqual(row["Reading Status"], "Reading")

    def test_summary_groups_duplicate_titles_and_lists_sample_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "The Book.mobi").touch()
            (root / "the   book.epub").touch()
            (root / "Sample_B0123456789_sample.kfx").touch()

            duplicates, sample_files = summarize_inventory(build_inventory(root))

        self.assertEqual(len(duplicates), 1)
        self.assertEqual(
            {book["Book Name"] for book in duplicates[0]},
            {"The Book", "the   book"},
        )
        self.assertEqual(len(sample_files), 1)
        self.assertEqual(sample_files[0]["Book Name"], "Sample")

    def test_main_prints_duplicate_and_sample_titles(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "The Book.mobi").touch()
            (root / "The Book.epub").touch()
            (root / "Sample_B0123456789_sample.kfx").touch()
            output_path = root / "inventory.csv"
            stdout = StringIO()
            with patch(
                "sys.argv",
                ["book_inventory.py", str(root), "--output", str(output_path)],
            ), redirect_stdout(stdout):
                result = main()

        self.assertEqual(result, 0)
        self.assertIn("Book files by format:", stdout.getvalue())
        self.assertIn("  - EPUB: 1\n\n", stdout.getvalue())
        self.assertIn("  - KFX: 1", stdout.getvalue())
        self.assertIn("  - MOBI: 1", stdout.getvalue())
        self.assertIn(
            "Potential duplicate titles: 1 groups (1 extra files).",
            stdout.getvalue(),
        )
        self.assertRegex(
            stdout.getvalue(),
            r"  - The Book \(2 files\): .+\n\n",
        )
        self.assertIn("Sample files: 1", stdout.getvalue())
        self.assertIn(
            "Sample [Sample_B0123456789_sample.kfx]\n\n",
            stdout.getvalue(),
        )
        self.assertEqual(stdout.getvalue().count("-" * 60), 5)

    def test_main_omits_empty_duplicate_and_sample_sections(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "One Book.mobi").touch()
            output_path = root / "inventory.csv"
            stdout = StringIO()
            with patch(
                "sys.argv",
                ["book_inventory.py", str(root), "--output", str(output_path)],
            ), redirect_stdout(stdout):
                result = main()

        self.assertEqual(result, 0)
        self.assertNotIn("Potential duplicate titles:", stdout.getvalue())
        self.assertNotIn("Sample files:", stdout.getvalue())

    def test_main_uses_accessible_default_directory_without_prompting(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "Default.mobi").touch()
            output_path = root / "inventory.csv"
            stdout = StringIO()
            with (
                patch("book_inventory.DEFAULT_SCAN_DIR", root),
                patch("sys.argv", ["book_inventory.py", "--output", str(output_path)]),
                patch("builtins.input") as input_mock,
                redirect_stdout(stdout),
            ):
                result = main()

        self.assertEqual(result, 0)
        input_mock.assert_not_called()
        self.assertIn(f"Scanned directory: {root}", stdout.getvalue())

    def test_main_prompts_when_default_directory_is_not_accessible(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            unavailable_default = root / "missing"
            selected_dir = root / "selected"
            selected_dir.mkdir()
            (selected_dir / "Selected.mobi").touch()
            output_path = root / "inventory.csv"
            stdout = StringIO()
            with (
                patch("book_inventory.DEFAULT_SCAN_DIR", unavailable_default),
                patch("sys.argv", ["book_inventory.py", "--output", str(output_path)]),
                patch("builtins.input", return_value=str(selected_dir)) as input_mock,
                redirect_stdout(stdout),
            ):
                result = main()

        self.assertEqual(result, 0)
        input_mock.assert_called_once()
        self.assertIn(str(unavailable_default), input_mock.call_args.args[0])
        self.assertIn(f"Scanned directory: {selected_dir}", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
