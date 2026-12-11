from pathlib import Path

from pydantic import BaseModel, ConfigDict


class GlossaryDoc(BaseModel):
    model_config = ConfigDict(frozen=True)

    slug: str
    title: str
    body: str
    path: Path


def _parse(path: Path) -> GlossaryDoc:
    text = path.read_text(encoding="utf-8").strip()
    first, _, rest = text.partition("\n")
    if first.startswith("# "):
        return GlossaryDoc(slug=path.stem, title=first[2:].strip(), body=rest.strip(), path=path)
    return GlossaryDoc(slug=path.stem, title=path.stem, body=text, path=path)


def load_glossary(definitions_dir: Path) -> tuple[GlossaryDoc, ...]:
    if not definitions_dir.is_dir():
        raise FileNotFoundError(f"definitions directory not found: {definitions_dir}")
    return tuple(_parse(p) for p in sorted(definitions_dir.glob("*.md"), key=lambda p: p.name))
