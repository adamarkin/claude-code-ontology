# How the ontology stays dynamic

CCO keeps two layers apart.

| Layer | Files | Changed by | When |
|---|---|---|---|
| T-Box (the vocabulary) | `ontology/schema.yaml` classes, primitives, facets, relations | A person, through a reviewed commit | When the proposals show a real new kind |
| Rules (how to read a repo) | `ontology/rules.yaml` weighted conditions, keyword maps | A person; no code change needed | When repos are misclassified |
| Sources (where to look) | `ontology/sources.yaml` topics, queries, seeds, followed marketplaces | A person | When new topics or names appear |
| A-Box (the facts) | `registry/instances.yaml`, `stats.yaml` | `cco refresh` (weekly GitHub Action) | Every run |
| Drift signals | `registry/proposals.yaml`, `registry/changes/<date>.md` | `cco refresh` | Every run |

## The loop

1. **Crawl.** Topic searches, keyword searches and seed repos. Seeds skip the relevance filter. Every plugin repo listed by a followed marketplace (`anthropics/claude-plugins-official`) is also added, even with few stars.
2. **Observe.** Fetch each repo's file tree, which is cached by `pushed_at`. Detect primitives from path globs. Folders a repo keeps for its own development (`.claude/`, `.agents/`, `docs/`, `tests/`, …) do not count as shipped content. Read every `marketplace.json` found to record `lists` edges and the number of plugins.
3. **Classify.** Every rule in `rules.yaml` whose conditions hold adds its weight to its class. The best class wins. Bundled files count in full only when the repo is not an app (few source files outside extension folders), and the name plus the start of the description counts more than topics. The record also keeps the runner-up, a confidence (best / sum of scores) and the rule ids that fired, so you can see why a repo got its class. Below `min_score` the repo is `unclassified`.
4. **Derive facets.** Packaging, coupling, execution risk (the maximum primitive risk, raised to the class's risk floor), authority, curation, portability, function, domain and script.
5. **Diff.** Compare with the previous registry and list repos added, removed, reclassified and growing fastest.
6. **Propose.** Write signals that the vocabulary should change:
   - categories used in marketplaces that the `domain` facet lacks
   - marketplace entry keys or plugin source types that the schema does not know (for example a new component type)
   - frequent terms among `unclassified` repos, which are candidates for a new class
   - schema examples that land in another class
   - low-confidence classifications, which are candidates for rule fixes
7. **Promote (human).** Move a proposal into `schema.yaml` or `rules.yaml`. Bump `version` (semver: new class or facet value = minor, rename or removal = major), add a CHANGELOG entry, and let the next refresh reclassify everything.

`cco validate` keeps the layers consistent:
- every rule targets a known class
- every class reaches one of the 4 roots
- every facet value in the registry is allowed, unless the facet is `open`
- every regex compiles

## Why the schema is not rewritten automatically

A crawler can see that something new exists. It cannot decide what it means. Auto-growing classes from word counts would make the vocabulary unstable and the diffs meaningless. So the machine updates the facts and proposes vocabulary changes, and a person makes them.
