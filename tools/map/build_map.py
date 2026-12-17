"""Build the interactive repo map (graph + outline) from the registry.

Usage: uv run python tools/map/build_map.py OUT_DIR [--pending instances.yaml]

Writes OUT_DIR/cco-map.html (one file, opens from disk) and OUT_DIR/web/ (index.html + repos.json, for hosting).
--pending: another instances file; its repos that are seeds but not in the registry yet are added and marked pending.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def record(inst: dict, pending: bool) -> dict:
    facets = inst["facets"]
    topics = [t for t in dict.fromkeys(facets["function"] + facets["domain"]) if t != "unspecified"]
    rec = {"id": inst["id"], "c": inst["class"], "g": inst["root"], "s": inst["stars"], "d": inst["description"] or "", "f": inst["confidence"],
           "k": facets["execution_risk"], "t": ", ".join(topics), "p": (inst["pushed_at"] or "")[:10]}
    if pending:
        rec["n"] = 1
    if inst.get("archived"):
        rec["a"] = 1
    if inst.get("lists"):
        rec["l"] = inst["lists"]
    return rec


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pending", type=Path)
    args = parser.parse_args()

    instances = load(ROOT / "registry/instances.yaml")["instances"]
    rows = [record(i, False) for i in instances]
    if args.pending:
        known = {i["id"].lower() for i in instances}
        seeds = {s.lower() for s in load(ROOT / "ontology/sources.yaml")["seeds"]}
        rows += [record(i, True) for i in load(args.pending)["instances"] if i["id"].lower() in seeds - known]

    data = "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]"
    html = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    web = args.out / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "index.html").write_text(html.replace("<!--DATA-->\n", ""), encoding="utf-8")
    (web / "repos.json").write_text(data, encoding="utf-8")
    inline = "<script>window.MAP=" + data.replace("<", "\\u003c") + "</script>"
    (args.out / "cco-map.html").write_text(html.replace("<!--DATA-->", inline), encoding="utf-8")
    print(f"{len(rows)} repos ({sum('n' in r for r in rows)} pending) -> {args.out}")


if __name__ == "__main__":
    main()
