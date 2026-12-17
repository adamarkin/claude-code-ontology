"""The repo map builder: which earlier snapshots the Trending view compares with."""

import importlib.util
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("build_map", Path(__file__).resolve().parents[1] / "tools/map/build_map.py")
assert SPEC and SPEC.loader
build_map = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_map)

TODAY = "2026-12-28"


def ago(*days: int) -> list[str]:
    return sorted((date.fromisoformat(TODAY) - timedelta(days=d)).isoformat() for d in days)


def test_period_dates_need_a_snapshot_near_the_target():
    assert build_map.period_dates([], TODAY) == []
    assert build_map.period_dates(ago(1, 3), TODAY) == ago(1, 3)[::-1]
    # 12 days is not called a week; it stays only as the oldest snapshot
    assert build_map.period_dates(ago(1, 3, 12), TODAY) == [*ago(1), *ago(12)]


def test_period_dates_pick_week_month_year_and_oldest():
    weekly = ago(*range(7, 7 * 60, 7))
    assert build_map.period_dates(weekly, TODAY) == [*ago(7), *ago(28), *ago(364), *ago(413)]


def registry(made: str, stars: int) -> str:
    return f"generated: '{made}'\ninstances:\n- id: Some/Repo\n  stars: {stars}\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(build_map, "ROOT", tmp_path)
    (tmp_path / "registry").mkdir()
    return tmp_path


def test_star_history_keeps_the_last_snapshot_of_a_day(repo):
    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)

    git("init")
    for made, stars in (("2026-12-21", 10), ("2026-12-21", 12), ("2026-12-27", 15), (TODAY, 20)):
        (repo / build_map.INSTANCES).write_text(registry(made, stars), encoding="utf-8")
        git("add", ".")
        git("commit", "--no-verify", "--allow-empty", "-m", made)
    assert build_map.star_history(TODAY) == (["2026-12-21", "2026-12-27"], ["2026-12-27", "2026-12-21"], [{"some/repo": 12}, {"some/repo": 15}])


def test_star_history_without_git_is_empty(repo, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(repo.parent))
    assert build_map.star_history(TODAY) == ([], [], [])
