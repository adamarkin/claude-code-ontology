# CLAUDE.md — CCO-Claude-Code-Ontology

Public repo (github.com/adamarkin/claude-code-ontology): a dynamic YAML ontology of the GitHub repos that serve Claude Code.
Stack: Python 3.12 (uv), PyYAML, GitHub REST (stdlib urllib).

## Commands
- Install: `uv sync` · Test: `uv run pytest -q` · Lint: `ruff check src tests` · Consistency: `uv run cco validate`
- Refresh the registry (about 10 minutes, about 2.800 API calls): `uv run cco refresh` · Quick try: `--limit 50`
- Debug one repo: `uv run cco classify owner/name` · Query: `uv run cco show --class A3-marketplace` / `--facet execution_risk=3`

## Layout
- `ontology/`: T-Box (`schema.yaml`), `rules.yaml`, `sources.yaml`. Human-edited; bump `version` and update CHANGELOG.md.
- `registry/`: A-Box, generated only by `cco refresh`. Never hand-edit.
- `data/` is a local symlink to bulk storage (tree cache, logs), gitignored. CI uses `.cache/`.

## Rules
- Fix misclassifications in `rules.yaml` first. Change Python only when a new kind of condition is needed.
- Before changing the schema, read `registry/proposals.yaml`. Changes follow semver (see docs/dynamic-ontology.md).
- Public repo: no private paths, hostnames, emails or tokens in committed files.
- Run `pre-commit run --all-files` before committing.

## Learned (LGU)
<!-- lgu learn: one line per lesson, max 15; fold durable ones into the sections above -->
- 2026-12-17 [map] Check tools/map at phone width with a wrapper page holding a 390x844 iframe: BrowserOS neo ignores Emulation.setDeviceMetricsOverride, so a 390 px screenshot request silently comes back at desktop width. — 2026-12-17 map redesign: 390x844 override rendered at 1440x900; the iframe wrapper showed the squeezed controls
- 2026-12-17 [rules] Score rules.yaml changes offline before a refresh: uv run python data/reviews/eval/score.py -v (after a refresh, rebuild its input with dataset.py there). Tune on the tune half only; never read held-out errors. — 2026-12-17 fix/rules-accuracy: scorer had to be recovered from an old transcript; held-out 75.6 to 76.7 percent
