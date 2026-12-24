"""One odd repo, a dropped connection or a broken file must not stop or silently shorten a refresh. No network."""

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
