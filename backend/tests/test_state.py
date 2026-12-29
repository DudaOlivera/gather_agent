import json

import pytest

import state


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(state, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(state, "SENT_EMAILS_FILE", str(tmp_path / "sent.json"))
    monkeypatch.setattr(state, "SKIPPED_EMAILS_FILE", str(tmp_path / "skipped.json"))
    return tmp_path


def test_ensure_runtime_creates_files(runtime):
    state.ensure_runtime()
    assert json.loads((runtime / "state.json").read_text())["status"] == "idle"
    assert json.loads((runtime / "sent.json").read_text()) == []
    assert json.loads((runtime / "skipped.json").read_text()) == []


def test_write_state(runtime):
    state.write_state("working", "Lendo emails")
    data = json.loads((runtime / "state.json").read_text())
    assert data["status"] == "working"
    assert data["detail"] == "Lendo emails"
    assert "updated_at" in data


def test_sent_and_skipped_are_separate_and_deduplicated(runtime):
    sent, skipped = str(runtime / "sent.json"), str(runtime / "skipped.json")
    state.add_sent_id("a", sent)
    state.add_sent_id("a", sent)
    state.add_sent_id("b", skipped)
    assert state.read_sent_ids(sent) == {"a"}
    assert state.read_sent_ids(skipped) == {"b"}
