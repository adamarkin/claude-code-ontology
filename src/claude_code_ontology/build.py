"""Crawl GitHub, classify, write the registry (A-Box), the change log and the schema proposals."""

from __future__ import annotations

import collections
import datetime as dt
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .classify import classify, is_relevant, repo_text
from .github import GitHub
from .ontology import REGISTRY_DIR, Ontology, dump_yaml, load_yaml

STOP = {
    "a",
    "an",
    "and",
    "the",
    "for",
    "of",
    "to",
    "in",
    "on",
    "with",
    "your",
    "you",
    "from",
    "by",
    "as",
    "is",
    "it",
    "its",
    "that",
    "this",
    "are",
    "be",
    "or",
    "at",
    "into",
    "via",
    "any",
    "all",
    "more",
    "claude",
    "code",
    "claude-code",
    "anthropic",
    "ai",
    "agent",
    "agents",
    "tool",
    "tools",
    "based",
    "using",
    "use",
    "plugin",
    "plugins",
    "skill",
    "skills",
}


def listed_plugins(manifest) -> list:
    """The plugins of a marketplace.json. Anyone can write that file, so it may hold any JSON."""
    plugins = manifest.get("plugins") if isinstance(manifest, dict) else None
    return plugins if isinstance(plugins, list) else []


def _marketplace_key(observed: dict, full_name: str) -> str:
    """Find an observed marketplace key without regard to GitHub name casing."""
    lists = observed["lists"]
    if full_name in lists:
        return full_name
    folded = full_name.lower()
    for key in lists:
        if isinstance(key, str) and key.lower() == folded:
            return key
    return full_name


def _proposal_dict(values: dict, limit: int) -> dict:
    """Bound untrusted manifest-derived keys and the number of proposals."""
    grouped = collections.Counter()
    for key, count in values.items():
        grouped[str(key)[:60]] += count
    return dict(grouped.most_common(limit))


def _github_repo_from_source(src) -> str | None:
    if not isinstance(src, dict):
        return None  # a string is a relative path inside the marketplace repo
    url = str(src.get("url") or src.get("repo") or "")
    # an owner has no dots: "../user" would become another API path (/repos/../user)
    m = re.search(r"github\.com[/:](\w[\w-]*/[\w.-]+?)(?:\.git)?/?$", url) or re.fullmatch(r"(\w[\w-]*/[\w.-]+)", url)
    return m.group(1) if m and m.group(1).split("/")[1] not in (".", "..") else None


def crawl(onto: Ontology, gh: GitHub, log=print, limit: int | None = None) -> tuple[dict, dict]:
    """Return (candidates by full_name -> repo meta, marketplace observations)."""
    src = onto.sources
    min_stars = src.get("min_stars", 0)
    per_seed = src.get("max_per_seed", 100)
    cands: dict[str, dict] = {}
    observed = {"lists": {}, "plugin_counts": {}, "categories": collections.Counter(), "manifest_keys": collections.Counter(), "source_types": collections.Counter()}

    def add(items, keep_low=False):
        for it in items or []:
            if it and (keep_low or it.get("stargazers_count", 0) >= min_stars) and not it.get("fork"):
                cands.setdefault(it["full_name"], it)

    for topic in src.get("topics", []):
        log(f"topic:{topic}")
        add(gh.search_repos(f"topic:{topic} stars:>={min_stars}", per_seed))
    for query in src.get("queries", []):
        log(f"query:{query}")
        add(gh.search_repos(f"{query} in:name,description,topics stars:>={min_stars}", per_seed))
    for seed in src.get("seeds", []):
        meta = gh.repo(seed)
        if meta:
            add([meta], keep_low=True)
            cands.setdefault(meta["full_name"], meta)["_seed"] = True  # a person chose it: skip the relevance filter

    for mk in src.get("follow_marketplaces", []):
        manifest = gh.file_json(mk, ".claude-plugin/marketplace.json")
        if manifest is None:
            log(f"marketplace {mk}: manifest unavailable")
            continue
        listed = _read_marketplace(manifest, observed)
        plugin_count = len(listed_plugins(manifest))
        observed["plugin_counts"][mk] = plugin_count
        observed["lists"][mk] = sorted(listed)
        log(f"marketplace {mk}: {plugin_count} plugins, {len(listed)} external GitHub repos")
        for full in sorted(listed):
            if full not in cands:
                add([gh.repo(full)], keep_low=True)

    excl = {e.lower() for e in src.get("exclude", [])}
    cands = {k: v for k, v in cands.items() if k.lower() not in excl}
    if limit:
        cands = dict(sorted(cands.items(), key=lambda kv: -kv[1].get("stargazers_count", 0))[:limit])
    return cands, observed


def _read_marketplace(manifest, observed: dict) -> set[str]:
    listed = set()
    for plugin in listed_plugins(manifest):
        if not isinstance(plugin, dict):
            continue
        observed["manifest_keys"].update(str(key)[:60] for key in plugin)
        if plugin.get("category"):
            category = str(plugin["category"]).lower()[:60]
            observed["categories"][category] += 1
        source = plugin.get("source")
        source_type = "path" if isinstance(source, str) else str(source.get("source") if isinstance(source, dict) else None)
        observed["source_types"][source_type[:60]] += 1
        full = _github_repo_from_source(source)
        if full:
            listed.add(full)
    return listed


def classify_all(onto: Ontology, gh: GitHub, cands: dict, observed: dict, workers: int = 8, log=print) -> tuple[list[dict], int]:
    def work(meta):
        full_name = meta["full_name"]
        tree = gh.tree(full_name, meta.get("default_branch") or "main", meta.get("pushed_at") or "")
        paths = (tree or {}).get("paths", [])
        if not meta.get("_seed") and not is_relevant(onto, meta, paths):
            return None
        marketplace_key = _marketplace_key(observed, full_name)
        if ".claude-plugin/marketplace.json" in paths and marketplace_key not in observed["lists"]:
            manifest = gh.file_json(full_name, ".claude-plugin/marketplace.json")
            if manifest is not None:
                plugin_count = len(listed_plugins(manifest))
                meta = {**meta, "_plugins_listed": plugin_count}
                observed.setdefault("plugin_counts", {})[full_name] = plugin_count
                manifests[full_name] = manifest
        elif marketplace_key in observed["lists"]:
            plugin_count = observed.get("plugin_counts", {}).get(marketplace_key)
            if plugin_count is not None:
                meta = {**meta, "_plugins_listed": plugin_count}
        inst = classify(onto, meta, tree)
        if "_plugins_listed" in meta:
            inst["plugins_listed"] = meta["_plugins_listed"]
        return inst

    manifests: dict[str, object] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(work, cands.values()))
    instances = [r for r in results if r]
    noise = sum(1 for r in results if r is None)

    if onto.sources.get("record_marketplace_edges"):
        for full, manifest in manifests.items():
            key = _marketplace_key(observed, full)
            observed["lists"][key] = sorted(_read_marketplace(manifest, observed) - {full})
    for inst in instances:
        marketplace_key = _marketplace_key(observed, inst["id"])
        if inst["class"] == "A3-marketplace" and observed["lists"].get(marketplace_key):
            inst["lists"] = observed["lists"][marketplace_key]
    log(f"classified {len(instances)} repos, dropped {noise} as not relevant")
    return instances, noise


def _order(onto: Ontology, instances: list[dict]) -> list[dict]:
    order = {c: i for i, c in enumerate(onto.classes)}
    return sorted(instances, key=lambda r: (order.get(r["class"], 999), -r["stars"], r["id"].lower()))


def stats(onto: Ontology, instances: list[dict], noise: int, gh_calls: int) -> dict:
    by_class = collections.Counter(r["class"] for r in instances)
    by_root = collections.Counter(r["root"] for r in instances)
    facets = {}
    for f in ("packaging", "coupling", "execution_risk", "authority", "curation", "portability", "script"):
        facets[f] = dict(collections.Counter(r["facets"][f] for r in instances).most_common())
    for f in ("function", "domain"):
        facets[f] = dict(collections.Counter(v for r in instances for v in r["facets"][f]).most_common())
    prim = collections.Counter()
    for r in instances:
        prim.update({k: 1 for k in r["primitives"]})
    return {
        "repos": len(instances),
        "dropped_not_relevant": noise,
        "github_api_calls": gh_calls,
        "by_root": dict(by_root.most_common()),
        "by_class": {c: by_class[c] for c in onto.classes if by_class.get(c)},
        "repos_with_primitive": dict(prim.most_common()),
        "facets": facets,
        "low_confidence": sum(1 for r in instances if 0 < r["confidence"] < 0.6),
    }


def proposals(onto: Ontology, instances: list[dict], observed: dict) -> dict:
    """Signals that the T-Box should change. A human promotes them into schema.yaml / rules.yaml."""
    schema = onto.schema
    domains = set(schema["facets"]["domain"]["values"])
    out: dict = {}
    new_cats = {c: n for c, n in observed["categories"].items() if c not in domains and n >= 10}
    if new_cats:
        out["new_domain_values_from_marketplaces"] = _proposal_dict(new_cats, 40)  # used by 10+ plugins; long tail omitted
    known_keys = set(schema.get("known_manifest_keys", []))
    new_keys = {k: n for k, n in observed["manifest_keys"].items() if k not in known_keys}
    if new_keys:
        out["new_marketplace_entry_keys"] = _proposal_dict(new_keys, 200)  # anyone can write a manifest: no megabyte of keys in the public file
    known_src = set(schema.get("known_source_types", []))
    new_src = {k: n for k, n in observed["source_types"].items() if k not in known_src}
    if new_src:
        out["new_plugin_source_types"] = _proposal_dict(new_src, 200)

    unc = [r for r in instances if r["class"] == "unclassified"]
    terms = collections.Counter()
    for r in unc:
        words = [w for w in re.findall(r"[a-z][a-z0-9+-]{2,}", repo_text({"name": "", "description": r["description"], "topics": []})) if w not in STOP]
        terms.update(set(words))
    out["unclassified"] = {
        "count": len(unc),
        "frequent_terms": {t: n for t, n in terms.most_common(25) if n >= 3},
        "top_repos": [f"{r['id']} ({r['stars']}) {r['description'][:90]}" for r in sorted(unc, key=lambda r: -r["stars"])[:20]],
    }
    by_id = {r["id"].lower(): r["class"] for r in instances}
    out["schema_examples_in_another_class"] = {
        e: f"example of {c}, classified {by_id.get(e.lower(), 'not in registry')}"
        for c, node in onto.classes.items() for e in node.get("examples") or [] if by_id.get(e.lower()) != c
    }
    low = sorted((r for r in instances if 0 < r["confidence"] < 0.6), key=lambda r: -r["stars"])[:25]
    out["low_confidence"] = [f"{r['id']}: {r['class']} vs {r['runner_up']} ({r['confidence']})" for r in low]
    return out


def diff(old: list[dict], new: list[dict]) -> dict:
    o = {r["id"]: r for r in old}
    n = {r["id"]: r for r in new}
    added = sorted(set(n) - set(o), key=lambda k: -n[k]["stars"])
    removed = sorted(set(o) - set(n), key=lambda k: -o[k]["stars"])
    moved = sorted((k for k in set(o) & set(n) if o[k]["class"] != n[k]["class"]), key=lambda k: -n[k]["stars"])
    growth = sorted(((k, n[k]["stars"] - o[k]["stars"]) for k in set(o) & set(n)), key=lambda kv: -kv[1])[:15]
    return {
        "added": [f"{k} -> {n[k]['class']} ({n[k]['stars']})" for k in added],
        "removed": [f"{k} (was {o[k]['class']})" for k in removed],
        "reclassified": [f"{k}: {o[k]['class']} -> {n[k]['class']}" for k in moved],
        "star_growth": [f"{k} +{d}" for k, d in growth if d > 0],
    }


def write_changes(path: Path, today: str, d: dict, st: dict) -> None:
    lines = [f"# Registry changes {today}", "", f"Repos: {st['repos']} · dropped as not relevant: {st['dropped_not_relevant']}", ""]
    for key, title in (("added", "Added"), ("removed", "Removed"), ("reclassified", "Reclassified"), ("star_growth", "Top star growth")):
        items = d[key]
        lines.append(f"## {title} ({len(items)})")
        lines += [f"- {x}" for x in items[:100]] or ["- none"]
        if len(items) > 100:
            lines.append(f"- … {len(items) - 100} more")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def refresh(onto: Ontology, gh: GitHub, registry: Path = REGISTRY_DIR, limit: int | None = None, log=print) -> dict:
    today = dt.date.today().isoformat()
    cands, observed = crawl(onto, gh, log=log, limit=limit)
    log(f"{len(cands)} candidates")
    instances, noise = classify_all(onto, gh, cands, observed, log=log)
    instances = _order(onto, instances)

    prev_file = registry / "instances.yaml"
    previous = (load_yaml(prev_file) or {}).get("instances", []) if prev_file.exists() else []
    st = stats(onto, instances, noise, gh.calls)
    d = diff(previous, instances)
    meta = {"generated": today, "schema_version": onto.schema.get("version"), "rules_version": onto.rules.get("version"),
            "sources_version": onto.sources.get("version")}
    dump_yaml({**meta, "count": len(instances), "instances": instances}, prev_file)
    dump_yaml({**meta, **st}, registry / "stats.yaml")
    dump_yaml({**meta, **proposals(onto, instances, observed)}, registry / "proposals.yaml")
    if previous:
        write_changes(registry / "changes" / f"{today}.md", today, d, st)
    return {"stats": st, "diff": {k: len(v) for k, v in d.items()}}
