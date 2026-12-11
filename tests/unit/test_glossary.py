from pathlib import Path

import pytest

from ledgerline.dbt_metadata.glossary import load_glossary

DEFINITIONS_DIR = Path(__file__).parent.parent / "fixtures" / "definitions"


def test_sorted_by_filename_and_md_only(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text("# B\n\nbody")
    (tmp_path / "a.md").write_text("# A\n\nbody")
    (tmp_path / "c.txt").write_text("ignored")
    assert [d.slug for d in load_glossary(tmp_path)] == ["a", "b"]


def test_title_from_heading_and_body_excludes_it() -> None:
    doc = next(d for d in load_glossary(DEFINITIONS_DIR) if d.slug == "revenue")
    assert doc.title == "Revenue"
    assert not doc.body.startswith("#  ") and "Revenue" not in doc.body.splitlines()[0]


def test_untitled_glossary_uses_stem(tmp_path: Path) -> None:
    (tmp_path / "net_sales.md").write_text("No heading here.")
    assert load_glossary(tmp_path)[0].title == "net_sales"


def test_missing_directory_raises(tmp_path: Path) -> None:
    missing = tmp_path / "definitions"
    with pytest.raises(FileNotFoundError, match="definitions"):
        load_glossary(missing)
