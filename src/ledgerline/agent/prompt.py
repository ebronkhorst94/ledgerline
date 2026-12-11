from pathlib import Path


def load_prompt(version: str, prompts_dir: Path) -> str:
    path = prompts_dir / f"{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"prompt file not found: {path}")
    return path.read_text(encoding="utf-8")
