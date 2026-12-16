# Changelog

All schema/rules/sources versions follow semver. Registry refreshes are not listed here (see `registry/changes/`).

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
