"""cco: command line for the Claude Code Ontology."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import listed_plugins, refresh
from .classify import classify
from .github import GitHub
from .ontology import REGISTRY_DIR, ROOT, Ontology, load_yaml
from .validate import validate


def _cache_dir() -> Path:
    data = ROOT / "data"
    return (data if data.exists() else ROOT / ".cache") / "cache"


def cmd_refresh(args) -> int:
    onto = Ontology.load()
    errors = validate(onto, registry=None)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    gh = GitHub(cache_dir=None if args.no_cache else _cache_dir(), log=lambda m: print(m, flush=True))
    if not gh.token:
        print("warning: no GitHub token (GITHUB_TOKEN, GH_TOKEN or gh auth); search limits will be very low", file=sys.stderr)
    out = refresh(onto, gh, limit=args.limit, log=lambda m: print(m, flush=True))
    print(json.dumps(out, indent=2))
    errors = validate(onto)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


def cmd_classify(args) -> int:
    onto = Ontology.load()
    gh = GitHub(cache_dir=_cache_dir())
    meta = gh.repo(args.repo)
    if not meta:
        print(f"repo not found: {args.repo}", file=sys.stderr)
        return 1
    tree = gh.tree(meta["full_name"], meta.get("default_branch") or "main", meta.get("pushed_at") or "")
    if ".claude-plugin/marketplace.json" in (tree or {}).get("paths", []):
        manifest = gh.file_json(meta["full_name"], ".claude-plugin/marketplace.json")
        if manifest is not None:
            meta["_plugins_listed"] = len(listed_plugins(manifest))
    print(json.dumps(classify(onto, meta, tree), indent=2, ensure_ascii=False))
    return 0


def cmd_validate(_args) -> int:
    errors = validate(Ontology.load())
    print("\n".join(errors) if errors else "ok: schema, rules, sources and registry are consistent")
    return 1 if errors else 0


def cmd_show(args) -> int:
    data = load_yaml(REGISTRY_DIR / "instances.yaml").get("instances", [])
    rows = [r for r in data if (not args.cls or r["class"] == args.cls) and (not args.facet or _facet_match(r, args.facet))]
    for r in rows[: args.limit]:
        print(f"{r['class']:<20} {r['stars']:>7}  {r['id']:<55} {r['description'][:70]}")
    print(f"({len(rows)} matching)")
    return 0


def _facet_match(r: dict, spec: str) -> bool:
    key, _, val = spec.partition("=")
    v = r["facets"].get(key)
    return val in [str(x) for x in v] if isinstance(v, list) else str(v) == val


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cco", description="Claude Code Ontology: crawl, classify and query GitHub repos that serve Claude Code.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refresh", help="crawl GitHub, classify, rewrite registry/ (instances, stats, proposals, changes)")
    r.add_argument("--limit", type=int, help="keep only the N most-starred candidates (for quick runs)")
    r.add_argument("--no-cache", action="store_true", help="do not reuse cached file trees")
    r.set_defaults(fn=cmd_refresh)
    c = sub.add_parser("classify", help="classify one repo live (owner/name) and print the instance record")
    c.add_argument("repo")
    c.set_defaults(fn=cmd_classify)
    v = sub.add_parser("validate", help="check schema, rules, sources and registry consistency")
    v.set_defaults(fn=cmd_validate)
    s = sub.add_parser("show", help="list registry instances")
    s.add_argument("--class", dest="cls")
    s.add_argument("--facet", help="facet=value, e.g. execution_risk=3 or domain=security")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(fn=cmd_show)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
