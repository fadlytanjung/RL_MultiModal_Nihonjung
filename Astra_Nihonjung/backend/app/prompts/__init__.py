"""Prompt templates live in `app/prompts/*.md` — never hardcode prompts in code (doc 23 §3).

`render(name, **kw)` loads the template and fills `{placeholders}`; `version(name)` returns a
short content hash so generated artifacts can be traced to the exact prompt that produced them.
Escape any literal braces in a template as `{{` / `}}`.
"""
import hashlib
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache(maxsize=64)
def _load(name: str, mtime_ns: int) -> tuple[str, str]:
    text = (_DIR / f"{name}.md").read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode()).hexdigest()[:12]


def _read(name: str) -> tuple[str, str]:
    path = _DIR / f"{name}.md"
    return _load(name, path.stat().st_mtime_ns)


def render(name: str, /, **kw) -> str:
    text, _ = _read(name)
    return text.format(**kw) if kw else text


def version(name: str) -> str:
    return _read(name)[1]
