import re
import sqlite3
import unittest

from kobo_notes_exporter.cli import (
    build_markdown,
    fetch_rows,
    load_chapter_map,
    load_chapter_order_map,
    load_volume_index_title_maps,
)

BOOK = "book-1"


def cid(path: str) -> str:
    return f"{BOOK}!OEBPS!{path}"


def exported_headings(
    spine: list[str], toc: list[tuple[str, str]], highlights: list[str]
) -> list[str]:
    """Build an in-memory Kobo database and return the exported chapter headings."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute(
            "CREATE TABLE content "
            "(ContentID TEXT, BookID TEXT, ContentType TEXT, VolumeIndex INTEGER, Title TEXT)"
        )
        conn.execute(
            "CREATE TABLE Bookmark "
            "(VolumeID TEXT, ContentID TEXT, DateCreated TEXT, StartContainerPath TEXT, "
            "StartContainerChildIndex INTEGER, StartOffset INTEGER, Text TEXT, Annotation TEXT)"
        )
        conn.execute("INSERT INTO content VALUES (?, NULL, '6', 0, 'Book')", (BOOK,))
        conn.executemany(
            "INSERT INTO content VALUES (?, ?, '9', ?, ?)",
            [(cid(path), BOOK, i, path) for i, path in enumerate(spine)],
        )
        conn.executemany(
            "INSERT INTO content VALUES (?, ?, '899', ?, ?)",
            [(cid(path), BOOK, i, title) for i, (path, title) in enumerate(toc)],
        )
        conn.executemany(
            "INSERT INTO Bookmark VALUES (?, ?, '2026-01-01', 'span#kobo\\.1\\.1', 0, 0, 'text', NULL)",
            [(BOOK, cid(path)) for path in highlights],
        )
        volume_ids = {BOOK}
        markdown = build_markdown(
            fetch_rows(conn),
            load_chapter_map(conn, volume_ids),
            load_chapter_order_map(conn, volume_ids),
            {},
            *load_volume_index_title_maps(conn, volume_ids),
        )
    finally:
        conn.close()
    return re.findall(r"^## (.+)$", markdown, flags=re.MULTILINE)


class ChapterOrderTests(unittest.TestCase):
    def test_epilogue_sorts_after_chapters_with_separate_title_pages(self) -> None:
        # Chapter bodies have only a spine index, while the epilogue file is
        # also a TOC target with a much smaller TOC index.
        headings = exported_headings(
            spine=["cover.xhtml", "nav.xhtml", "t1.xhtml", "b1.xhtml", "t2.xhtml", "b2.xhtml", "end.xhtml"],
            toc=[
                ("t1.xhtml#toc-1", "Chapter One"),
                ("t2.xhtml#toc-1", "Chapter Two"),
                ("end.xhtml#toc-1", "Epilogue"),
            ],
            highlights=["end.xhtml#toc_index_1", "b2.xhtml", "b1.xhtml"],
        )
        self.assertEqual(headings, ["Chapter One", "Chapter Two", "Epilogue"])

    def test_chapters_sharing_a_file_keep_toc_order(self) -> None:
        headings = exported_headings(
            spine=["cover.xhtml", "all.xhtml"],
            toc=[("all.xhtml#a", "Zebra"), ("all.xhtml#b", "Apple")],
            highlights=["all.xhtml#b", "all.xhtml#a"],
        )
        self.assertEqual(headings, ["Zebra", "Apple"])

    def test_toc_order_is_used_when_spine_entries_are_missing(self) -> None:
        headings = exported_headings(
            spine=[],
            toc=[("z.xhtml", "Zebra"), ("a.xhtml", "Apple")],
            highlights=["a.xhtml", "z.xhtml"],
        )
        self.assertEqual(headings, ["Zebra", "Apple"])


if __name__ == "__main__":
    unittest.main()
