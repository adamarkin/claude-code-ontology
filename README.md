# CCO — Claude Code Ontology

A **dynamic YAML ontology** of the GitHub repos that serve [Claude Code](https://github.com/anthropics/claude-code): plugins, marketplaces, skills, subagents, hooks, statuslines, routers, usage trackers, front ends, awesome lists, SDKs and more.

- **T-Box** ([`ontology/schema.yaml`](ontology/schema.yaml)): classes, primitives, facets, relations. Hand-curated and versioned.
- **Rules** ([`ontology/rules.yaml`](ontology/rules.yaml)): weighted, data-driven classification. Tune it without touching code.
- **A-Box** ([`registry/instances.yaml`](registry/instances.yaml)): every classified repo. A GitHub Action rebuilds it weekly.
- **Drift** ([`registry/proposals.yaml`](registry/proposals.yaml), [`registry/changes/`](registry/changes)): what is new, what moved, and what the vocabulary is missing.

Why "dynamic" and how the loop works: [docs/dynamic-ontology.md](docs/dynamic-ontology.md).

## The model in one picture

```
Repo ──instanceOf──▶ Class
 ├─ Extension   (Claude Code loads it in-process)
 │    A1 single primitive: skill · skill collection · subagent pack · command pack · hook · statusline · MCP server
 │    A2 plugin   (.claude-plugin/plugin.json, or a marketplace.json that lists only itself)
 │    A3 marketplace (.claude-plugin/marketplace.json listing 2+ plugins) ──lists──▶ Repo
 │    A4 framework / kit (3+ primitive kinds, a working method)
 ├─ Harness     (outside process that drives, wraps or reads Claude Code)
 │    B1 router/proxy · B2 usage/cost · B3 memory/session · B4 orchestrator · B5 front end
 │    B6 observability · B7 bridge (MCP/ACP) · B8 installer · B9 sandbox
 ├─ Knowledge   (read by people)
 │    C1 awesome list · C2 automated index · C3 guide/docs · C4 template
 └─ Platform    D1 SDK · D2 open standard

Primitives: skill · skill-script · command · subagent · hook · mcp-server · lsp-server · output-style · statusline · memory · settings
Facets:     packaging · coupling · execution_risk (0-3) · authority · curation · portability · function* · domain* · script   (* multi-valued)
```

## First crawl (2026-12-14, rules 0.1.1)

1.810 repos classified. The crawl kept repos with 100+ stars, plus every repo the official marketplace lists. It made about 2.800 GitHub API calls.

| Root | Repos | Largest classes |
|---|---|---|
| Extension | 1.281 | A2 plugin 598 · A1 skill collection 194 · A1 skill 161 · A3 marketplace 157 |
| Harness | 335 | B1 router 101 · B5 front end 73 · B2 usage 66 |
| Knowledge | 159 | C1 awesome list 81 · C3 guide 58 · C2 auto index 12 |
| Platform | 3 | D1 SDK 2 · D2 standard 1 |
| unclassified | 32 | see `registry/proposals.yaml` |

The full distributions are in [`registry/stats.yaml`](registry/stats.yaml).

**Known limits of v0.1:**
- 756 repos have confidence below 0.6, meaning their winning class barely beats the runner-up.
- Harness classes are keyword-driven, so a repo's own description can mislead them.
- Primitive detection reads file paths, not file contents.

Corrections to `rules.yaml` are welcome.

## Use

```bash
uv sync
uv run cco validate                           # schema / rules / registry consistency
uv run cco show --class A3-marketplace        # query the registry
uv run cco show --facet execution_risk=3      # every repo that runs network-facing code
uv run cco classify owner/repo                # classify one repo live (prints why: signals, runner-up)
uv run cco refresh [--limit 50]               # crawl + classify + diff + proposals (needs a GitHub token)
```

The token comes from `GITHUB_TOKEN`, then `GH_TOKEN`, then `gh auth token`.

## Contributing

- **Misclassified repo?** Add or adjust a rule in `ontology/rules.yaml`, run `uv run cco classify owner/repo` to check, and open a PR.
- **Missing kind of repo?** Look at `registry/proposals.yaml`, then propose a class or facet value in `ontology/schema.yaml` (semver bump + CHANGELOG).
- Never hand-edit `registry/`: it is regenerated.

## Sources and verification

- Plugin layout: [anthropics/claude-code/plugins](https://github.com/anthropics/claude-code/tree/main/plugins).
- Marketplace entry keys, source types and categories: [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) `.claude-plugin/marketplace.json`, checked 2026-12-14.
- Repo data: the GitHub REST API. Stars are as of each crawl date.

License: MIT.
