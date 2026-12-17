"""Build the interactive repo map (graph + outline) from the registry.

Usage: uv run python tools/map/build_map.py OUT_DIR [--pending instances.yaml]

Star changes come from earlier versions of registry/instances.yaml in git (a shallow clone has none: no Trending view).
Writes OUT_DIR/cco-map.html (one file, opens from disk) and OUT_DIR/web/ (index.html + repos.json, for hosting).
--pending: another instances file; its repos that are seeds but not in the registry yet are added and marked pending.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
INSTANCES = "registry/instances.yaml"
RECENT = 11  # earlier snapshots kept for the star line, besides the ones the periods need


def parse(text: str) -> dict:
    return yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def load(path: Path) -> dict:
    return parse(path.read_text(encoding="utf-8"))


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def period_dates(earlier: list[str], today: str) -> list[str]:
    """Dates to compare with, newest first: the previous snapshot, about a week, a month and a year ago, and the oldest."""
    if not earlier:
        return []
    age = {d: (date.fromisoformat(today) - date.fromisoformat(d)).days for d in earlier}
    picks = {max(earlier), min(earlier)}
    for want, low, high in ((7, 5, 10), (30, 24, 38), (365, 330, 400)):
        near = [d for d in earlier if low <= age[d] <= high]
        if near:
            picks.add(min(near, key=lambda d: abs(age[d] - want)))
    return sorted(picks, reverse=True)


def star_history(today: str) -> tuple[list[str], list[str], list[dict[str, int]]]:
    """Earlier snapshot dates (oldest first), the period dates, and the stars per repo for each snapshot."""
    texts: dict[str, str] = {}
    try:
        for commit in git("log", "--format=%H", "--", INSTANCES).split():  # newest first: the last commit of a day wins
            text = git("show", f"{commit}:{INSTANCES}")
            made = re.search(r"^generated: '?(\d{4}-\d\d-\d\d)", text, re.MULTILINE)
            if made and made[1] < today:
                texts.setdefault(made[1], text)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"no star history from git: {error}")
        return [], [], []
    periods = period_dates(sorted(texts), today)
    dates = sorted({*periods, *sorted(texts)[-RECENT:]})
    return dates, periods, [{i["id"].lower(): i["stars"] for i in parse(texts[d])["instances"]} for d in dates]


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

    registry = load(ROOT / INSTANCES)
    instances, today = registry["instances"], str(registry["generated"])
    rows = [record(i, False) for i in instances]
    if args.pending:
        known = {i["id"].lower() for i in instances}
        seeds = {s.lower() for s in load(ROOT / "ontology/sources.yaml")["seeds"]}
        rows += [record(i, True) for i in load(args.pending)["instances"] if i["id"].lower() in seeds - known]

    dates, periods, stars = star_history(today)
    for row in rows:
        past = [s.get(row["id"].lower()) for s in stars]
        if any(v is not None for v in past):
            row["h"] = past

    head = json.dumps({"snaps": [*dates, today], "periods": [dates.index(d) for d in periods]})
    data = head[:-1] + ', "repos": [\n' + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]}"
    html = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    web = args.out / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "index.html").write_text(html.replace("<!--DATA-->\n", ""), encoding="utf-8")
    (web / "repos.json").write_text(data, encoding="utf-8")
    inline = "<script>window.MAP=" + data.replace("<", "\\u003c") + "</script>"
    (args.out / "cco-map.html").write_text(html.replace("<!--DATA-->", inline), encoding="utf-8")
    print(f"{len(rows)} repos ({sum('n' in r for r in rows)} pending), star periods since {', '.join(periods) or 'none'} -> {args.out}")


if __name__ == "__main__":
    main()
