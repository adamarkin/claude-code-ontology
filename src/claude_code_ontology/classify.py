"""Classify one repo against the ontology: primitives, class scores and facets. Pure function, no network."""

from __future__ import annotations

import re

from .ontology import Ontology, clean_paths, count_any, count_paths, count_source, shipped_paths


def _range(lo: int, hi: int) -> str:
    return chr(lo) + "-" + chr(hi)


CJK = re.compile("[" + _range(0x3040, 0x30FF) + _range(0x3400, 0x9FFF) + _range(0xAC00, 0xD7AF) + "]")
HEADLINE_CHARS = 100
CYRILLIC = re.compile("[" + _range(0x0400, 0x04FF) + "]")


def repo_text(meta: dict) -> str:
    topics = " ".join(meta.get("topics") or [])
    return f"{meta.get('name', '')} {meta.get('description') or ''} {topics}".lower()


def headline(meta: dict) -> str:
    """Repo name plus the start of its description: what the repo says it is, without topics and later details."""
    return f"{meta.get('name', '')}: {(meta.get('description') or '')[:HEADLINE_CHARS]}".lower().replace("_", "-")


def _detect(onto: Ontology, paths: list[str], text: str, weak: bool) -> dict[str, int]:
    found: dict[str, int] = {}
    for name, prim in onto.primitives.items():
        if bool(prim.get("weak")) != weak:
            continue
        det = prim.get("detect", {})
        n = count_any(paths, det.get("paths", []))
        if n == 0 and det.get("text") and re.search(det["text"], text, re.IGNORECASE):
            n = 1
        if n:
            found[name] = n
    return found


def detect_primitives(onto: Ontology, paths: list[str], text: str) -> dict[str, int]:
    """Shipped primitives come from paths outside dev/docs folders. A repo that ships only a .claude/ folder
    (a shared config) falls back to all paths. Weak primitives (CLAUDE.md, settings) are read from all paths."""
    found = _detect(onto, shipped_paths(paths), text, weak=False)
    if not found:
        found = _detect(onto, [p for p in paths if p.startswith(".claude/")], text, weak=False)
    found.update(_detect(onto, paths, text, weak=True))
    return found


def _holds(cond: dict, onto: Ontology, meta: dict, paths: list[str], prims: dict, text: str, code: int) -> bool:
    if code < cond.get("code_min", 0) or ("code_max" in cond and code > cond["code_max"]):
        return False
    if "headline" in cond and not re.search(cond["headline"], headline(meta), re.IGNORECASE):
        return False
    if "no_headline" in cond and re.search(cond["no_headline"], headline(meta), re.IGNORECASE):
        return False
    if "path" in cond and count_paths(paths, cond["path"]) < cond.get("min", 1):
        return False
    if "no_path" in cond and count_paths(paths, cond["no_path"]) > 0:
        return False
    if "primitive" in cond:
        n = prims.get(cond["primitive"], 0)
        if n < cond.get("min", 0) or ("max" in cond and n > cond["max"]):
            return False
    if "kinds_min" in cond:
        kinds = [k for k in prims if not onto.primitives.get(k, {}).get("weak")]
        if len(kinds) < cond["kinds_min"]:
            return False
    if "text" in cond and not re.search(cond["text"], text, re.IGNORECASE):
        return False
    if "name" in cond and not re.search(cond["name"], (meta.get("name") or "").lower(), re.IGNORECASE):
        return False
    listed = meta.get("_plugins_listed")
    if "listed_min" in cond and listed is not None and listed < cond["listed_min"]:
        return False
    if "listed_max" in cond and (listed is None or listed > cond["listed_max"]):
        return False
    owner = (meta.get("owner") or {}).get("login", "").lower()
    return not ("owner" in cond and owner not in [o.lower() for o in cond["owner"]])


def _multi(keywords: dict | None, text: str) -> list[str]:
    return [k for k, rx in (keywords or {}).items() if re.search(rx, text, re.IGNORECASE)]


def is_relevant(onto: Ontology, meta: dict, paths: list[str]) -> bool:
    if count_paths(paths, "/.claude-plugin/marketplace.json") or count_paths(paths, ".claude-plugin/plugin.json"):
        return True
    return bool(re.search(onto.sources.get("relevance_regex", "claude"), repo_text(meta), re.IGNORECASE))


def _packaging(paths: list[str], root: str | None, prims: dict) -> str:
    if count_paths(paths, "/.claude-plugin/marketplace.json"):
        return "marketplace"
    if count_paths(paths, ".claude-plugin/plugin.json"):
        return "plugin"
    if root == "Extension" and prims:
        return "loose"
    manifests = ("package.json", "pyproject.toml", "Cargo.toml", "go.mod")
    if root in ("Harness", "Platform") or any(count_paths(paths, f"/{f}") for f in manifests):
        return "package"
    return "none"


def classify(onto: Ontology, meta: dict, tree: dict | None) -> dict:
    """Return an instance record for repo `meta` (GitHub repo JSON) with file `tree` ({paths, truncated})."""
    paths = clean_paths((tree or {}).get("paths", []))
    text = repo_text(meta)
    prims = detect_primitives(onto, paths, text)
    code = count_source(paths)

    scores: dict[str, int] = {}
    signals: list[str] = []
    for rule in onto.rules.get("rules", []):
        if _holds(rule.get("when", {}), onto, meta, paths, prims, text, code):
            scores[rule["class"]] = scores.get(rule["class"], 0) + rule["weight"]
            signals.append(rule["id"])

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best, best_score = ranked[0] if ranked else ("unclassified", 0)
    if best_score < onto.rules.get("min_score", 4):
        best = "unclassified"
    runner_up, runner_score = next(((c, s) for c, s in ranked if c != best), (None, 0))
    # confidence: share of the winner against the runner-up (1.0 = no competing class)
    confidence = round(best_score / (best_score + runner_score), 2) if best != "unclassified" else 0.0

    root = onto.root_of(best)
    risk = max([onto.primitives[p].get("risk", 0) for p in prims] + [onto.inherited(best, "risk_floor") or 0])

    owner = (meta.get("owner") or {}).get("login", "")
    if owner.lower() in [o.lower() for o in onto.rules.get("official_owners", [])]:
        authority = "official"
    elif (meta.get("owner") or {}).get("type") == "Organization":
        authority = "organization"
    else:
        authority = "individual"

    if best == "C2-auto-index":
        curation = "auto-crawled"
    elif max(prims.get("skill", 0), prims.get("subagent", 0), prims.get("command", 0)) >= 50:
        curation = "bulk"
    elif best == "C1-awesome-list":
        curation = "hand-picked"
    else:
        curation = "n/a"

    codex_manifest = count_paths(paths, "/.agents/plugins/marketplace.json") or count_paths(paths, ".codex-plugin/plugin.json")
    if codex_manifest or re.search(onto.rules.get("multi_agent_regex", "$^"), text, re.IGNORECASE):
        portability = "multi-agent"
    elif set(prims) - {"memory", "settings"} == {"mcp-server"} or best in ("A1-mcp-server", "B7-bridge"):
        portability = "mcp-client"
    else:
        portability = "claude-code-only"

    desc = meta.get("description") or ""
    if CJK.search(desc):
        script = "cjk"
    elif CYRILLIC.search(desc):
        script = "cyrillic"
    elif desc.isascii() or not desc:
        script = "latin"
    else:
        script = "other"

    return {
        "id": meta["full_name"],
        "class": best,
        "root": root or "unclassified",
        "confidence": confidence,
        "runner_up": runner_up,
        "stars": meta.get("stargazers_count", 0),
        "description": desc[:200],
        "primitives": prims,
        "facets": {
            "packaging": _packaging(paths, root, prims),
            "coupling": onto.inherited(best, "coupling") or "none",
            "execution_risk": risk,
            "authority": authority,
            "curation": curation,
            "portability": portability,
            "function": _multi(onto.rules.get("function_keywords"), text),
            "domain": _multi(onto.rules.get("domain_keywords"), text) or ["unspecified"],
            "script": script,
        },
        "signals": signals,
        "tree_truncated": bool((tree or {}).get("truncated")),
        "pushed_at": meta.get("pushed_at"),
        "archived": bool(meta.get("archived")),
    }
