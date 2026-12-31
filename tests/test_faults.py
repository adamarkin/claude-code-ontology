"""One odd repo, a dropped connection or a broken file must not stop or silently shorten a refresh. No network."""

import base64
import datetime as dt
import http.client
import io
import json
import urllib.error
from email.message import Message

import pytest
from test_ontology import meta

from claude_code_ontology import github
from claude_code_ontology.build import _github_repo_from_source, _read_marketplace, classify_all, crawl, proposals
from claude_code_ontology.github import GitHub
from claude_code_ontology.ontology import Ontology, dump_yaml, load_yaml

ONTO = Ontology.load()
MANIFESTS = [
    [],
    ["x"],
    "text",
    7,
    {"plugins": 5},
    {"plugins": {"a": 1}},
    {"plugins": [{"source": ["a"]}]},
    {"plugins": [{"source": {"url": 5}}]},
    {"plugins": [{"source": 3, "category": ["x"]}]},
]


def observed():
    from collections import Counter

    return {"lists": {}, "categories": Counter(), "manifest_keys": Counter(), "source_types": Counter()}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(github.time, "sleep", lambda _: None)


def answers(monkeypatch, *replies):
    """urlopen gives these replies in order; an exception is raised."""
    left = list(replies)

    def urlopen(*_, **__):
        r = left.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if hasattr(r, "read") else io.BytesIO(json.dumps(r).encode())

    monkeypatch.setattr(github.urllib.request, "urlopen", urlopen)
    return left


def http_error(code, body="", **headers):
    h = Message()
    for k, v in headers.items():
        h[k.replace("_", "-")] = v
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(body.encode()))


@pytest.mark.parametrize("manifest", MANIFESTS)
def test_odd_marketplace_manifest_does_not_stop_the_run(manifest):
    class Fake(GitHub):
        def tree(self, full_name, branch, pushed_at=""):
            return {"paths": [".claude-plugin/marketplace.json"]}

        def file_json(self, full_name, path):
            return manifest if full_name == "someone/odd" else {"plugins": [{"source": "./a"}]}

        def repo(self, full_name):
            return None

        def search_repos(self, query, max_results=100):
            return []

    found = classify_all(ONTO, Fake(token=""), {"a": meta("odd"), "b": meta("fine")}, observed(), log=lambda _: None)[0]
    assert [r["id"] for r in found] == ["someone/odd", "someone/fine"]
    onto = Ontology(ONTO.schema, ONTO.rules, {"follow_marketplaces": ["someone/odd"]})
    assert crawl(onto, Fake(token=""), log=lambda _: None)[1]["lists"] == {"someone/odd": []}


def test_normal_marketplace_is_read():
    plugins = [{"name": "a", "source": {"source": "github", "repo": "o/a"}}, {"source": {"url": "https://github.com/o/b.git"}}, {"source": "./c"}]
    assert _read_marketplace({"plugins": plugins}, observed()) == {"o/a", "o/b"}
    assert _github_repo_from_source({"repo": "o/a"}) == "o/a"


def test_a_source_cannot_name_another_api_path():
    for bad in ("../user", "./x", "o/..", "https://github.com/../user"):
        assert _github_repo_from_source({"repo": bad}) is None, bad
    for good in ("my-org/a.b_c", "https://github.com/some_emu/.github"):
        assert _github_repo_from_source({"url": good}) == good.removeprefix("https://github.com/")


def test_manifest_keys_in_the_public_proposals_are_bounded():
    obs = observed()
    _read_marketplace({"plugins": [{"k" * 300_000: 1, **{f"key{i}": 1 for i in range(1000)}}]}, obs)
    keys = proposals(ONTO, [], obs)["new_marketplace_entry_keys"]
    assert len(keys) <= 200
    assert max(map(len, keys)) <= 60


def test_connection_lost_while_reading_is_tried_again(monkeypatch):
    class Cut(io.BytesIO):
        def read(self, *_):
            raise http.client.IncompleteRead(b"{")

    for fault in (Cut(), ConnectionResetError(104, "reset"), http.client.RemoteDisconnected("closed"), io.BytesIO(b'{"half":')):
        answers(monkeypatch, fault, {"ok": 1})
        assert GitHub(token="").get("/x") == {"ok": 1}


def test_a_blocked_repo_is_skipped_but_a_rate_limit_waits(monkeypatch):
    left = answers(monkeypatch, http_error(403, '{"message": "Repository access blocked"}'), {"ok": 1})
    assert GitHub(token="").get("/repos/a/b") is None
    assert len(left) == 1
    answers(monkeypatch, http_error(403, '{"message": "secondary rate limit"}', retry_after="Wed, 21 Oct 2026 07:28:00 GMT"), {"ok": 1})
    assert GitHub(token="", log=lambda _: None).get("/repos/a/b") == {"ok": 1}


def test_incomplete_search_is_repeated_then_reported(monkeypatch):
    part, full = {"incomplete_results": True, "items": [{"id": 1}]}, {"incomplete_results": False, "items": [{"id": 1}, {"id": 2}]}
    answers(monkeypatch, part, full)
    assert len(GitHub(token="").search_repos("q")) == 2
    log = []
    answers(monkeypatch, part, part, part)
    assert len(GitHub(token="", log=log.append).search_repos("q")) == 1
    assert "incomplete" in log[-1]


def test_broken_tree_cache_is_fetched_again(monkeypatch, tmp_path):
    gh = GitHub(token="", cache_dir=tmp_path)
    reply = {"tree": [{"path": "a", "type": "blob"}]}
    answers(monkeypatch, reply, reply)
    first = gh.tree("o/r", "main", "2026")
    (cached,) = (tmp_path / "trees").iterdir()
    cached.write_text('{"paths": ["a')
    assert gh.tree("o/r", "main", "2026") == first == json.loads(cached.read_text())


def test_failed_write_keeps_the_registry_file(tmp_path):
    p = tmp_path / "instances.yaml"
    dump_yaml({"a": 1}, p)
    with pytest.raises(Exception, match="represent"):
        dump_yaml({"a": 1, "b": object()}, p)
    assert load_yaml(p) == {"a": 1}
    assert [x.name for x in tmp_path.iterdir()] == ["instances.yaml"]


@pytest.mark.parametrize(
    "fault",
    [
        http.client.IncompleteRead(b"{"),
        ConnectionResetError(104, "reset"),
        http.client.RemoteDisconnected("closed"),
        ValueError("broken body"),
    ],
)
def test_error_body_read_failure_is_retried(monkeypatch, fault):
    err = http_error(403, "rate limit")

    def fail_read(*_):
        raise fault

    monkeypatch.setattr(err, "read", fail_read)
    left = answers(monkeypatch, err, {"ok": 1})
    assert GitHub(token="").get("/x") == {"ok": 1}
    assert left == []


@pytest.mark.parametrize(
    ("retry_after", "expected"),
    [
        ("Wed, 21 Oct 2026 07:28:00 GMT", 60),
        ("Wed, 21 Oct 2026 07:26:00 GMT", 0),
    ],
)
def test_retry_after_http_date_precedes_rate_limit_reset(monkeypatch, retry_after, expected):
    now = int(dt.datetime(2026, 10, 21, 7, 27, tzinfo=dt.UTC).timestamp())
    waits = []
    monkeypatch.setattr(github.time, "time", lambda: now)
    monkeypatch.setattr(github.time, "sleep", waits.append)
    err = http_error(
        403,
        "rate limit",
        retry_after=retry_after,
        x_ratelimit_remaining="0",
        x_ratelimit_reset=str(now + 120),
    )
    answers(monkeypatch, err, {"ok": 1})
    assert GitHub(token="", log=lambda _: None).get("/x") == {"ok": 1}
    assert waits == [expected]


def test_category_proposals_are_bounded():
    obs = observed()
    huge = "x" * 300_000
    plugins = [{"category": huge, "source": "path"} for _ in range(20)]
    for i in range(45):
        plugins.extend({"category": f"category{i}", "source": "path"} for _ in range(10))
    _read_marketplace({"plugins": plugins}, obs)
    cats = proposals(ONTO, [], obs)["new_domain_values_from_marketplaces"]
    assert len(cats) <= 40
    assert max(map(len, cats)) <= 60


def test_source_type_proposals_are_bounded():
    obs = observed()
    plugins = [{"source": {"source": f"source{i}"}} for i in range(250)]
    plugins.append({"source": {"source": "x" * 300_000}})
    _read_marketplace({"plugins": plugins}, obs)
    srcs = proposals(ONTO, [], obs)["new_plugin_source_types"]
    assert len(srcs) <= 200
    assert max(map(len, srcs)) <= 60


@pytest.mark.parametrize(
    ("manifest", "count", "expected_class"),
    [
        ({}, 0, "A2-plugin"),
        ({"plugins": []}, 0, "A2-plugin"),
        ({"plugins": {}}, 0, "A2-plugin"),
        ([], 0, "A2-plugin"),
        ({"plugins": 5}, 0, "A2-plugin"),
        ({"plugins": [{"source": "./a"} for _ in range(5)]}, 5, "A3-marketplace"),
    ],
)
def test_followed_marketplace_uses_manifest_plugin_count(manifest, count, expected_class):
    class Fake(GitHub):
        def tree(self, full_name, branch, pushed_at=""):
            return {"paths": [".claude-plugin/marketplace.json"]}

        def file_json(self, full_name, path):
            return manifest

        def repo(self, full_name):
            return None

        def search_repos(self, query, max_results=100):
            return []

    onto = Ontology(ONTO.schema, ONTO.rules, {"follow_marketplaces": ["someone/odd"]})
    fake = Fake(token="")
    cands, obs = crawl(onto, fake, log=lambda _: None)
    cands["someone/odd"] = meta("odd", "claude code marketplace")
    found = classify_all(onto, fake, cands, obs, log=lambda _: None)[0]
    assert len(found) == 1
    assert found[0]["plugins_listed"] == count
    assert found[0]["class"] == expected_class


def test_file_json_distinguishes_decoded_null_from_failure(monkeypatch):
    gh = GitHub(token="")
    answers(monkeypatch, {"encoding": "base64", "content": base64.b64encode(b"null").decode()})
    assert gh.file_json("o/r", "manifest.json") is github.JSON_NULL
    answers(monkeypatch, None)
    assert gh.file_json("o/r", "manifest.json") is None


def test_decoded_null_marketplace_manifest_has_zero_plugins():
    class Fake(GitHub):
        def get(self, path, params=None):
            assert path.endswith("/contents/.claude-plugin/marketplace.json")
            assert params is None
            return {"encoding": "base64", "content": base64.b64encode(b"null").decode()}

        def tree(self, full_name, branch, pushed_at=""):
            assert full_name == "someone/odd"
            assert branch == "main"
            assert pushed_at == ""
            return {"paths": [".claude-plugin/marketplace.json"]}

        def repo(self, full_name):
            assert full_name

        def search_repos(self, query, max_results=100):
            assert query
            assert max_results == 100
            return []

    onto = Ontology(ONTO.schema, ONTO.rules, {"follow_marketplaces": ["someone/odd"]})
    fake = Fake(token="")
    cands, obs = crawl(onto, fake, log=lambda _: None)
    assert obs["plugin_counts"] == {"someone/odd": 0}
    assert obs["lists"] == {"someone/odd": []}
    cands["someone/odd"] = meta("odd", "claude code marketplace")
    found = classify_all(onto, fake, cands, obs, log=lambda _: None)[0]
    assert found[0]["plugins_listed"] == 0


def test_followed_marketplace_key_matching_ignores_case():
    class Fake(GitHub):
        def __init__(self):
            super().__init__(token="")
            self.manifest_calls = []

        def tree(self, full_name, branch, pushed_at=""):
            assert full_name == "Someone/Odd"
            assert branch == "main"
            assert pushed_at == ""
            return {"paths": [".claude-plugin/marketplace.json"]}

        def file_json(self, full_name, path):
            assert path == ".claude-plugin/marketplace.json"
            self.manifest_calls.append(full_name)
            if len(self.manifest_calls) == 1:
                return {"plugins": [{"source": {"repo": "other/repo"}}, {"source": {"repo": "other/second"}}]}
            return None

        def repo(self, full_name):
            assert full_name in {"other/repo", "other/second"}

        def search_repos(self, query, max_results=100):
            assert query
            assert max_results == 100
            return []

    onto = Ontology(ONTO.schema, ONTO.rules, {"follow_marketplaces": ["someone/odd"]})
    fake = Fake()
    cands, obs = crawl(onto, fake, log=lambda _: None)
    assert obs["plugin_counts"] == {"someone/odd": 2}
    assert obs["lists"] == {"someone/odd": ["other/repo", "other/second"]}
    cands["Someone/Odd"] = meta("Odd", "claude code marketplace", owner="Someone")
    found = classify_all(onto, fake, cands, obs, log=lambda _: None)[0]
    assert found[0]["plugins_listed"] == 2
    assert found[0]["lists"] == ["other/repo", "other/second"]
    assert fake.manifest_calls == ["someone/odd"]


def test_failed_followed_marketplace_fetch_preserves_unknown_count():
    class Fake(GitHub):
        def tree(self, full_name, branch, pushed_at=""):
            return {"paths": [".claude-plugin/marketplace.json"]}

        def file_json(self, full_name, path):
            return None

        def repo(self, full_name):
            return None

        def search_repos(self, query, max_results=100):
            return []

    onto = Ontology(ONTO.schema, ONTO.rules, {"follow_marketplaces": ["someone/odd"]})
    fake = Fake(token="")
    cands, obs = crawl(onto, fake, log=lambda _: None)
    assert "someone/odd" not in obs["lists"]
    assert "someone/odd" not in obs["plugin_counts"]
    cands["someone/odd"] = meta("odd", "claude code marketplace")
    found = classify_all(onto, fake, cands, obs, log=lambda _: None)[0]
    assert len(found) == 1
    assert "plugins_listed" not in found[0]


def test_valid_tree_cache_is_used(monkeypatch, tmp_path):
    gh = GitHub(token="", cache_dir=tmp_path)
    cache = tmp_path / "trees" / "o__r__2026.json"
    cache.parent.mkdir(parents=True)
    cached = {"paths": ["cached"], "truncated": False}
    cache.write_text(json.dumps(cached))
    left = answers(monkeypatch, {"tree": []})
    assert gh.tree("o/r", "main", "2026") == cached
    assert len(left) == 1


@pytest.mark.parametrize(
    "bad_cache",
    [
        ["x"],
        None,
        {"paths": "not-a-list"},
        {"paths": [1]},
        {"paths": [], "truncated": "yes"},
    ],
)
def test_wrong_shaped_tree_cache_is_refetched(monkeypatch, tmp_path, bad_cache):
    gh = GitHub(token="", cache_dir=tmp_path)
    cache = tmp_path / "trees" / "o__r__2026.json"
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps(bad_cache))
    reply = {"tree": [{"path": "a", "type": "blob"}]}
    left = answers(monkeypatch, reply)
    result = gh.tree("o/r", "main", "2026")
    assert result == {"paths": ["a"], "truncated": False}
    assert left == []
    assert json.loads(cache.read_text()) == result
