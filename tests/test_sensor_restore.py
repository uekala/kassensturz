"""Sensoren nach einem Neustart von Home Assistant: fehlen sie, schreibt Kassensturz sie gleich neu."""
import requests

from kassensturz import ha


class _Answer:
    def __init__(self, status):
        self.status_code = status


def test_missing_only_when_home_assistant_answers_404(monkeypatch):
    monkeypatch.setattr(ha, "_token", lambda: "token")
    monkeypatch.setattr(ha, "_down_until", 0)
    monkeypatch.setattr(ha.requests, "get", lambda *a, **k: _Answer(404))
    assert ha.missing() is True
    monkeypatch.setattr(ha.requests, "get", lambda *a, **k: _Answer(200))
    assert ha.missing() is False
    monkeypatch.setattr(ha.requests, "get", lambda *a, **k: _Answer(502))
    assert ha.missing() is False

    def down(*a, **k):
        raise requests.ConnectionError("weg")

    monkeypatch.setattr(ha.requests, "get", down)
    assert ha.missing() is False
    monkeypatch.setattr(ha, "_token", lambda: None)
    assert ha.missing() is False
