import hashlib
from collections.abc import Iterable
from pathlib import Path


def compute_manifest_hash(manifest_path: Path, glossary_paths: Iterable[Path]) -> str:
    digest = hashlib.sha256(manifest_path.read_bytes())
    for path in sorted(glossary_paths, key=lambda p: p.name):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
