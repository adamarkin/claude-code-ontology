"""Load the ontology YAML files and shared helpers (globs, class tree)."""

from __future__ import annotations

import functools
import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ONTOLOGY_DIR = ROOT / "ontology"
REGISTRY_DIR = ROOT / "registry"
ROOT_CLASSES = ("Extension", "Harness", "Knowledge", "Platform")
# Folders where a repo keeps tooling for its own development or docs, not content it ships to users.
DEV_DIRS = (".claude/", ".agents/", ".codex/", ".cursor/", ".gemini/", ".github/", "docs/", "doc/", "blog/", "website/", "site/",
            "examples/", "example/", "test/", "tests/", "fixtures/", "__tests__/")
# Source files that make up a program, and the folders where an extension keeps its own helpers.
SOURCE_FILE = re.compile(r"\.(py|tsx?|jsx?|mjs|go|rs|swift|kt|java|cs|cpp|cc|c|vue|svelte|rb|php|dart|ex|zig|scala|lua)$")
HELPER_PATH = re.compile(
    r"(^|/)(skills?|hooks?|agents|commands|scripts|references|assets|plugins|templates|evals?|tests?|\.claude-plugin)/|\.(test|spec)\.|\.d\.ts$"
)
EXCLUDED_DIRS = ("node_modules/", ".git/", "vendor/", "dist/", "build/", "__pycache__/", "site-packages/", "third_party/")


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def dump_yaml(data, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, width=140)
        os.replace(tmp, path)  # in one step: a failed run leaves the last good registry
    finally:
        tmp.unlink(missing_ok=True)


@functools.cache
def glob_regex(pattern: str) -> re.Pattern:
    """Glob to regex. Leading "/" anchors at the repo root; otherwise any directory prefix. ** spans dirs."""
    anchored = pattern.startswith("/")
    pat = pattern.lstrip("/")
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    prefix = "" if anchored else "(?:.*/)?"
    return re.compile("^" + prefix + "".join(out) + "$")


def count_paths(paths: list[str], pattern: str) -> int:
    rx = glob_regex(pattern)
    return sum(1 for p in paths if rx.match(p))


def count_any(paths: list[str], patterns: list[str]) -> int:
    """Number of distinct paths matching at least one pattern (overlapping globs count a path once)."""
    rxs = [glob_regex(p) for p in patterns]
    return sum(1 for p in paths if any(rx.match(p) for rx in rxs))


def clean_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if not any(d in "/" + p for d in ("/" + x for x in EXCLUDED_DIRS))]


def shipped_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if not any(d in "/" + p for d in ("/" + x for x in DEV_DIRS))]


def count_source(paths: list[str]) -> int:
    """Source files outside extension content: near 0 for a skill or plugin repo, large for an app that also ships a skill."""
    shipped = shipped_paths(paths)
    skill_dirs = tuple(p.removesuffix("SKILL.md") for p in shipped if p.endswith("/SKILL.md"))
    return sum(1 for p in shipped if SOURCE_FILE.search(p) and not HELPER_PATH.search(p) and not p.startswith(skill_dirs))


@dataclass
class Ontology:
    schema: dict
    rules: dict
    sources: dict

    @classmethod
    def load(cls, directory: Path = ONTOLOGY_DIR) -> Ontology:
        return cls(
            schema=load_yaml(directory / "schema.yaml"),
            rules=load_yaml(directory / "rules.yaml"),
            sources=load_yaml(directory / "sources.yaml"),
        )

    @property
    def classes(self) -> dict:
        return self.schema.get("classes", {})

    @property
    def primitives(self) -> dict:
        return self.schema.get("primitives", {})

    def root_of(self, cls_id: str) -> str | None:
        seen = set()
        while cls_id and cls_id not in seen:
            seen.add(cls_id)
            if cls_id in ROOT_CLASSES:
                return cls_id
            cls_id = self.classes.get(cls_id, {}).get("parent")
        return None

    def inherited(self, cls_id: str, key: str):
        seen = set()
        while cls_id and cls_id not in seen:
            seen.add(cls_id)
            node = self.classes.get(cls_id, {})
            if key in node:
                return node[key]
            cls_id = node.get("parent")
        return None
