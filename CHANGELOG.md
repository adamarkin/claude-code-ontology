# Changelog

All schema/rules/sources versions follow semver. Registry refreshes are not listed here (see `registry/changes/`).

## sources 0.2.2 (2026-12-19)
- 10 new seeds: skill repos with 100+ stars that discovery missed, mostly because they are not tagged or described as Claude Code. Each has skills that Claude Code can load:
  - `earthtojake/text-to-cad`, `majidmanzarpour/blender-game-skills`, `mrgoonie/claudekit-skills`, `raphaelsalaja/web-kits`, `remotion-dev/skills`
  - `openai/skills`, `openai/plugins`, `vercel-labs/agent-browser`, `vercel-labs/skills`
  - `OpenMontageInc/OpenMontage` (in the registry until 2026-12-16, then no longer found)

## classifier (2026-12-19)
- Portability: a repo that ships a Codex plugin manifest (`.codex-plugin/plugin.json` or `/.agents/plugins/marketplace.json`) is `multi-agent`, even when its description names no other agent. About 105 repos in the 2026-12-16 review set change from `claude-code-only` (for example `obra/superpowers`). Classes are unchanged.
- Tried and dropped: a rule that classes Codex marketplaces as A3 (to fix `openai/plugins`, now A4-framework). Every variant lowered agreement on the held-out half (76.7% to 76.1-76.5%).

## rules 0.2.1 (2026-12-17)
- Skills bundled with an app no longer win a tie against what the app does (`*-skills-app` rules weigh 3.5; weights may now be decimals).
- New rules for repos that had no class or the wrong one: source-code analyses and courses (C3), prompt-only subagent packs (A1), skill suites (A1), AI gateways (B1), task boards (B4), session devtools (B6), repos named `...mcp` (A1).
- More words for status bars, terminal UIs, launchers, remote sessions and one-click setups. "Tool usage" no longer counts as cost tracking.
- On the registry of 2026-12-17: 96 repos change class, and unclassified drops from 47 to 26. Many of those 26 are apps with no real link to Claude Code, so no class is forced on them.
- Agreement with the LLM review of 2026-12-16, on the half of the repos not used for tuning: 75.6% before, 76.7% after. The verdicts are LLM judgments, not ground truth.
- The registry shows the new classes after the next refresh.

## map (2026-12-17)
- `tools/map`: nested bubbles (group, type, topic) replace the spoke layout. Click to zoom in, breadcrumbs or Esc to go back, and a side panel follows the current bubble.
- Regroup by type, topic or risk with animated dots; colour by type, risk or last update; click the legend to filter. Respects the reduced-motion setting.
- UI review fixes: the address follows the bubble on screen (Back, reload and copied links work), keyboard focus is kept, controls fit on phones, the repo card no longer covers the zoom buttons, clearer last-update colours, and a message when the data cannot load. Small bubbles carry a name tag, the panel waits until a pinch ends, and short windows get a one-row header.
- New Trending view: the repos whose star count changed most, as a flat field of bubbles (size: how much, colour and arrow: gained or lost). Period buttons resize the bubbles, and search, risk and the legend filter them. The repo card shows the change per period, and a star line once there are 4 snapshots.
- Star changes come from the git history of `registry/instances.yaml`, so `build_map.py` needs a full clone. Only periods with a real snapshot are offered, and repos without an earlier count are not ranked.
- The map is published to GitHub Pages by `.github/workflows/pages.yml`, and rebuilt after each registry refresh.
- Risk level 0 now reads "none detected" on the map. It only means the scan found no hooks, skill scripts or MCP setup.

## sources 0.2.1 (2026-12-17)
- 10 new seeds: Claude courses, including Vietnamese ones. Most have fewer than 100 stars, so discovery skips them:
  - `anthropics/courses`
  - `https-deeplearning-ai/sc-agent-skills-files`
  - `carlvellotti/free-ai-courses`
  - `ShipWithAI/claude-code-mastery`
  - `cc4-marketing/cc4.marketing`
  - `hoanglinhdigital/claude-101-from-zero-to-hero-vietnamese`
  - `ammar-khan/claude-tutorial`
  - `ritualspm/claude-101`
  - `claude-cowork-training/cowork-course`
  - `nbhson/tutorial-claude-code`
- 230 more seeds from a gap review. Discovery keeps only the top `max_per_seed` (100) repos per topic or query, so a wider search (up to 1,000 each) found 5,490 repos outside the registry. LLM agents judged 3,828 of them from name, description and topics: 2,058 are about Claude Code. Added: 169 with 1,000+ stars and 61 smaller ones in thinly covered classes. The verdicts are LLM judgments, not ground truth.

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
