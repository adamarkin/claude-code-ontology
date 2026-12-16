from claude_code_ontology.build import classify_all
from claude_code_ontology.classify import classify, detect_primitives
from claude_code_ontology.github import GitHub
from claude_code_ontology.ontology import Ontology, count_paths, count_source, glob_regex
from claude_code_ontology.validate import validate

ONTO = Ontology.load()


def meta(name, desc="", owner="someone", otype="User", topics=None, **extra):
    return {"full_name": f"{owner}/{name}", "name": name, "description": desc, "topics": topics or [],
            "owner": {"login": owner, "type": otype}, "stargazers_count": 10, **extra}


def test_ontology_files_are_consistent():
    assert validate(ONTO, registry=None) == []


def test_glob_anchoring():
    assert glob_regex("/.claude-plugin/marketplace.json").match(".claude-plugin/marketplace.json")
    assert not glob_regex("/.claude-plugin/marketplace.json").match("x/.claude-plugin/marketplace.json")
    assert count_paths(["a/b/SKILL.md", "SKILL.md", "SKILL.md.bak"], "SKILL.md") == 2
    assert count_paths(["skills/x/scripts/run.py"], "skills/**/scripts/*.py") == 1


def test_marketplace_vs_self_hosted_plugin():
    tree = {"paths": [".claude-plugin/marketplace.json", "plugins/a/.claude-plugin/plugin.json"]}
    assert classify(ONTO, meta("mk", "claude code marketplace", _plugins_listed=5), tree)["class"] == "A3-marketplace"
    assert classify(ONTO, meta("one", "claude code plugin", _plugins_listed=1), tree)["class"] == "A2-plugin"


def test_skill_collection_and_risk():
    tree = {"paths": [f"skills/s{i}/SKILL.md" for i in range(5)] + ["skills/s0/scripts/x.py"]}
    rec = classify(ONTO, meta("my-skills", "claude skills"), tree)
    assert rec["class"] == "A1-skill-collection"
    assert rec["facets"]["execution_risk"] == 1


def test_dev_folders_do_not_count_as_shipped():
    paths = [".agents/skills/a/SKILL.md", "docs/agents/x.md", "src/main.ts", "package.json"]
    assert "skill" not in detect_primitives(ONTO, paths, "")
    assert "subagent" not in detect_primitives(ONTO, paths, "")
    # a repo that ships only a .claude/ folder still counts it
    assert detect_primitives(ONTO, [".claude/commands/a.md", ".claude/commands/b.md"], "").get("command") == 2


def test_harness_and_knowledge():
    router = classify(ONTO, meta("ccr", "Route Claude Code to any model through a local proxy"), {"paths": ["package.json"]})
    assert router["class"] == "B1-router" and router["facets"]["execution_risk"] == 3
    awesome = classify(ONTO, meta("awesome-claude-code", "A curated list of Claude Code resources"), {"paths": ["README.md"]})
    assert awesome["class"] == "C1-awesome-list" and awesome["facets"]["coupling"] == "none"
    auto = classify(ONTO, meta("awesome-claude-plugins", "Automated index of Claude Code plugins"), {"paths": []})
    assert auto["class"] == "C2-auto-index"


def test_official_sdk_and_authority():
    rec = classify(ONTO, meta("claude-agent-sdk-python", "", owner="anthropics", otype="Organization"), {"paths": []})
    assert rec["class"] == "D1-sdk" and rec["facets"]["authority"] == "official"


def test_unclassified_below_threshold():
    assert classify(ONTO, meta("thing", "claude"), {"paths": []})["class"] == "unclassified"


def test_count_source_ignores_extension_helpers():
    paths = ["src/main.rs", "app/ui.tsx", "skills/a/SKILL.md", "skills/a/run.py", "my/tool/SKILL.md", "my/tool/lib/x.py", "hooks/h.py", "tests/t.py", "README.md"]
    assert count_source(paths) == 2


def test_app_with_bundled_skills_is_classed_by_purpose():
    skills = [f"skills/s{i}/SKILL.md" for i in range(5)]
    app = {"paths": skills + [f"src/view{i}.swift" for i in range(120)]}
    desc = "macOS terminal with vertical tabs for AI coding agents such as Claude Code"
    assert classify(ONTO, meta("term", desc), app)["class"] == "B5-frontend"
    assert classify(ONTO, meta("my-skills", "Agent skills for Claude Code"), {"paths": skills})["class"] == "A1-skill-collection"


def test_plugin_stays_plugin_unless_it_is_an_app():
    plugin = [".claude-plugin/marketplace.json", "hooks/hooks.json"]
    m = meta("mem", "Persistent memory for Claude Code", _plugins_listed=1)
    assert classify(ONTO, m, {"paths": plugin})["class"] == "A2-plugin"
    assert classify(ONTO, m, {"paths": plugin + [f"src/m{i}.ts" for i in range(150)]})["class"] == "B3-memory"


def test_topics_alone_do_not_make_a_router():
    rec = classify(ONTO, meta("rn-starter", "React Native starter with Expo Router", topics=["claude"]), {"paths": ["App.tsx"]})
    assert rec["class"] == "C4-template"


def test_guide_is_not_tagged_as_ui():
    assert "ui" not in classify(ONTO, meta("x-guide", "The complete guide to Claude Code"), {"paths": []})["facets"]["function"]


def test_standalone_agent():
    tree = {"paths": [f"src/a{i}.ts" for i in range(60)]}
    assert classify(ONTO, meta("tool", "Open-source terminal coding agent"), tree)["class"] == "D3-agent"


def test_seed_skips_relevance_filter():
    class NoNetwork(GitHub):
        def tree(self, full_name, branch, pushed_at=""):
            return {"paths": ["README.md"]}

    observed = {"lists": {}}
    plain, seed = meta("ccusage", "npx ccusage"), {**meta("ccusage", "npx ccusage"), "_seed": True}
    assert classify_all(ONTO, NoNetwork(token=""), {"a": plain}, observed, log=lambda _: None)[0] == []
    assert len(classify_all(ONTO, NoNetwork(token=""), {"a": seed}, observed, log=lambda _: None)[0]) == 1
