# Changelog

All schema/rules/sources versions follow semver. Registry refreshes are not listed here (see `registry/changes/`).

## 0.2.0 (2026-12-16)
Based on a review of all 1,807 registry entries by 20 LLM agents, which judged 34% of them misclassified. The main cause: a few bundled skills or hooks outweighed what a repo is for.

Schema
- New class `D3-agent` (standalone agent / runtime), under Platform.
- `A2-plugin` and `A3-marketplace` definitions now match the rules: packaging wins when the plugin or marketplace is the product.
- Examples replaced where they contradicted that policy. `registry/proposals.yaml` now lists any schema example that lands in another class.

Rules
- New conditions `code_min` / `code_max`: source files outside skills, hooks, agents, commands, tests and docs. An app that also ships a skill or plugin is classed by what the app does.
- New conditions `headline` / `no_headline`: the repo name plus the first 100 characters of the description. Topics and late mentions now count less than the headline.
- The `ui` function no longer matches the end of "guide".
- Agreement with the review verdicts, on the half of the repos not used for tuning: 67.7% before, 75.5% after. The verdicts are LLM judgments, not ground truth.

Sources
- Seeds skip the relevance filter, which had dropped `ccusage/ccusage`.
- 10 promotional repos excluded (payment cards, subscription resale, API reseller rankings).

## sources 0.1.1 (2026-12-16)
- New seed: `RitOnchain/awesome-claude-certifications` (guide to the Claude certifications and badges). Its topics (`anthropic`, `awesome-list`) are not among the discovery topics, so a seed keeps it in every refresh.

## rules 0.1.1 (2026-12-14)
- The router rule no longer fires on model names (deepseek, kimi, glm) or "any model". After the first crawl it had pulled in 143 repos, many of them not routers.
- The bridge rule matches "wrap…".
- Confidence is now winner / (winner + runner-up) instead of winner / all scores.

## 0.1.0 (2026-12-14)
- First release of the T-Box:
  - 4 roots: Extension, Harness, Knowledge, Platform
  - 11 primitives
  - 26 leaf classes
  - 9 facets
  - 10 relations
- Classification rules (weighted, data-driven), plus discovery sources and the weekly refresh workflow.
- Differences from the first draft ontology (chat note of the same date):
  - "localized curation" is a facet (`script`), not a class
  - "function" is a facet, so harness purposes such as memory or routing can also describe plugins
  - a repo whose marketplace.json lists a single plugin is classified as a self-hosted plugin (A2), not a marketplace (A3)
- Verified facts:
  - plugin layout from `anthropics/claude-code/plugins/README.md`
  - marketplace entry keys, source types (path, git-subdir, url, command) and categories from `anthropics/claude-plugins-official/.claude-plugin/marketplace.json` (316 plugins on 2026-12-14)
