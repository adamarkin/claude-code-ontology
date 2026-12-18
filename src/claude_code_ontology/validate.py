"""Integrity checks across schema, rules, sources and the registry."""

from __future__ import annotations

import re
from pathlib import Path

from .ontology import REGISTRY_DIR, ROOT_CLASSES, Ontology, load_yaml

COND_KEYS = {"path", "no_path", "min", "max", "primitive", "kinds_min", "text", "name", "owner", "listed_min", "listed_max", "code_min", "code_max",
             "headline", "no_headline"}


def _regex_ok(rx: str, where: str, errors: list[str]) -> None:
    try:
        re.compile(rx)
    except re.error as exc:
        errors.append(f"{where}: bad regex {rx!r}: {exc}")


def validate(onto: Ontology, registry: Path | None = REGISTRY_DIR) -> list[str]:
    errors: list[str] = []
    classes, prims, facets = onto.classes, onto.primitives, onto.schema.get("facets", {})

    for root in ROOT_CLASSES:
        if root not in classes:
            errors.append(f"schema: root class {root} missing")
    for cid, node in classes.items():
        parent = node.get("parent")
        if parent and parent not in classes:
            errors.append(f"schema: class {cid} has unknown parent {parent}")
        if cid not in ROOT_CLASSES and cid != "unclassified" and onto.root_of(cid) is None:
            errors.append(f"schema: class {cid} does not reach a root class")
        cp = node.get("coupling")
        if cp and cp not in facets["coupling"]["values"]:
            errors.append(f"schema: class {cid} coupling {cp} not a facet value")
    for pid, prim in prims.items():
        if prim.get("risk") not in facets["execution_risk"]["values"]:
            errors.append(f"schema: primitive {pid} risk {prim.get('risk')} invalid")
        if prim.get("detect", {}).get("text"):
            _regex_ok(prim["detect"]["text"], f"schema primitive {pid}", errors)

    seen = set()
    for rule in onto.rules.get("rules", []):
        rid = rule.get("id")
        if rid in seen:
            errors.append(f"rules: duplicate id {rid}")
        seen.add(rid)
        if rule.get("class") not in classes:
            errors.append(f"rules: {rid} targets unknown class {rule.get('class')}")
        if not isinstance(rule.get("weight"), int | float) or rule["weight"] <= 0:
            errors.append(f"rules: {rid} weight must be a positive number")
        when = rule.get("when", {})
        if not when:
            errors.append(f"rules: {rid} has no conditions")
        for key in set(when) - COND_KEYS:
            errors.append(f"rules: {rid} unknown condition {key}")
        if "primitive" in when and when["primitive"] not in prims:
            errors.append(f"rules: {rid} unknown primitive {when['primitive']}")
        for key in ("text", "name", "headline", "no_headline"):
            if key in when:
                _regex_ok(when[key], f"rules {rid}", errors)
    for group, allowed in (("function_keywords", "function"), ("domain_keywords", "domain")):
        for key, rx in (onto.rules.get(group) or {}).items():
            if key not in facets[allowed]["values"]:
                errors.append(f"rules: {group}.{key} is not a {allowed} facet value")
            _regex_ok(rx, f"rules {group}.{key}", errors)
    _regex_ok(onto.sources.get("relevance_regex", ""), "sources relevance_regex", errors)

    inst_file = registry / "instances.yaml" if registry else None
    if inst_file and inst_file.exists():
        data = load_yaml(inst_file)
        ids = set()
        for inst in data.get("instances", []):
            iid = inst.get("id")
            if iid in ids:
                errors.append(f"registry: duplicate instance {iid}")
            ids.add(iid)
            if inst.get("class") not in classes:
                errors.append(f"registry: {iid} has unknown class {inst.get('class')}")
            for prim in inst.get("primitives", {}):
                if prim not in prims:
                    errors.append(f"registry: {iid} unknown primitive {prim}")
            for fname, value in inst.get("facets", {}).items():
                spec = facets.get(fname)
                if spec is None:
                    errors.append(f"registry: {iid} unknown facet {fname}")
                    continue
                values = value if isinstance(value, list) else [value]
                if not spec.get("open"):
                    for v in values:
                        if v not in spec["values"]:
                            errors.append(f"registry: {iid} facet {fname}={v} not allowed")
        if data.get("count") != len(data.get("instances", [])):
            errors.append("registry: count does not match the number of instances")
    return errors
