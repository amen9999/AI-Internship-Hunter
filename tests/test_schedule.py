import pytest

from job_hunter import schedule
from job_hunter.errors import HunterError


@pytest.fixture
def scripts(monkeypatch):
    sent = []
    monkeypatch.setattr(schedule, "_powershell", lambda script: sent.append(script) or "")
    return sent


def test_plans_one_run_each_day(scripts, monkeypatch, tmp_path):
    monkeypatch.setattr(schedule.config, "PROJECT_ROOT", tmp_path / "it's here")
    schedule.start("09:30")
    (script,) = scripts
    assert "-Daily -At '09:30'" in script
    assert "it''s here'" in script
    assert "'main.py auto'" in script


@pytest.mark.parametrize("time", ["9", "25:00", "09:00'; bad"])
def test_refuses_another_time(scripts, time):
    with pytest.raises(HunterError):
        schedule.start(time)
    assert scripts == []


def test_explains_when_windows_refuses(monkeypatch):
    monkeypatch.setattr(schedule, "_powershell", lambda script: None)
    with pytest.raises(HunterError):
        schedule.start("09:00")
    with pytest.raises(HunterError):
        schedule.stop()
