"""AGENTS.md is the context every coding agent starts from. Stale context is
worse than none — an agent told to edit a file that moved will invent one —
so every repo path it names must exist."""
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
AGENTS_MD = REPO_ROOT / "AGENTS.md"

# Backticked tokens that look like repo paths: contain a "/" or a known file
# extension, and are not commands, globs or URLs.
_PATH = re.compile(r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]*)+|[A-Za-z0-9_\-]+\.(?:py|js|ts|mjs|md|yml|yaml|json))`")


def _paths() -> list[str]:
    text = AGENTS_MD.read_text(encoding="utf-8")
    return sorted({m for m in _PATH.findall(text) if not m.startswith(("http", "./")) and "*" not in m})


def test_agents_md_names_paths():
    assert len(_paths()) >= 15  # the map is actually there


def test_every_path_in_agents_md_exists():
    missing = [p for p in _paths() if not (REPO_ROOT / p).exists() and not any(REPO_ROOT.glob(f"**/{p}"))]
    assert missing == [], f"AGENTS.md points at paths that no longer exist: {missing}"
