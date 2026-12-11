from pathlib import Path

from ledgerline.ingest.hashing import compute_manifest_hash


def _setup(tmp_path: Path) -> tuple[Path, Path, Path]:
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_text("alpha")
    b.write_text("beta")
    return manifest, a, b


def test_hash_is_stable_and_order_independent(tmp_path: Path) -> None:
    manifest, a, b = _setup(tmp_path)
    h = compute_manifest_hash(manifest, [a, b])
    assert h == compute_manifest_hash(manifest, [b, a])
    assert h == compute_manifest_hash(manifest, [a, b])
    assert len(h) == 64


def test_hash_changes_when_glossary_changes(tmp_path: Path) -> None:
    manifest, a, b = _setup(tmp_path)
    before = compute_manifest_hash(manifest, [a, b])
    b.write_text("beta changed")
    assert compute_manifest_hash(manifest, [a, b]) != before


def test_hash_changes_when_manifest_changes(tmp_path: Path) -> None:
    manifest, a, b = _setup(tmp_path)
    before = compute_manifest_hash(manifest, [a, b])
    manifest.write_text('{"x": 1}')
    assert compute_manifest_hash(manifest, [a, b]) != before
