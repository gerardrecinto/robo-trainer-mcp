import importlib
import json
import sys
import types
from contextlib import contextmanager


class _FakeMCP:
    def __init__(self): self.tools = {}
    def tool(self):
        def dec(fn): self.tools[fn.__name__] = fn; return fn
        return dec


def _stub_db():
    db = types.ModuleType("robo_trainer.db")

    class _Row(dict):
        def __missing__(self, k): return None

    class _Conn:
        def execute(self, *a, **kw): return self
        def fetchone(self): return _Row(n=0, weight_kg=180.0, reps=3, date="2024-01-10")
        def fetchall(self): return []

    @contextmanager
    def get_conn(*a, **kw): yield _Conn()

    db.get_conn = get_conn
    db.init_db = lambda *a, **kw: None
    sys.modules["robo_trainer.db"] = db


def _fresh_training():
    _stub_db()
    sys.modules.pop("robo_trainer.tools.training", None)
    return importlib.import_module("robo_trainer.tools.training")


def test_epley_1rm_single():
    training = _fresh_training()
    assert training._epley_1rm(200.0, 1) == 200.0


def test_epley_1rm_reps():
    """Epley: 180 kg x 5 reps -> ~210 kg estimated 1RM."""
    training = _fresh_training()
    result = training._epley_1rm(180.0, 5)
    assert 205 < result < 215


def test_volume_trend_returns_demo_when_no_data():
    training = _fresh_training()
    mcp = _FakeMCP()
    training.register(mcp, lambda t, p: None)
    out = json.loads(mcp.tools["training_get_volume_trend"](exercise="squat", weeks=4))
    assert out["sample_data"] is True
    result = out["data"]
    assert result["exercise"] == "squat"
    assert len(result["trend"]) == 4
    for week in result["trend"]:
        assert week["volume_kg"] > 0


def test_log_bodyweight_returns_logged():
    training = _fresh_training()
    mcp = _FakeMCP()
    training.register(mcp, lambda t, p: None)
    result = json.loads(mcp.tools["training_log_bodyweight"](weight_kg=88.5, date="2024-02-01"))
    assert result["logged"] is True
    assert result["date"] == "2024-02-01"
    assert result["weight_kg"] == 88.5


def test_bodyweight_trend_returns_demo_when_no_data():
    training = _fresh_training()
    mcp = _FakeMCP()
    training.register(mcp, lambda t, p: None)
    out = json.loads(mcp.tools["training_get_bodyweight_trend"](days=14))
    assert out["sample_data"] is True
    result = out["data"]
    assert len(result["days"]) == 14
    assert "average_kg" in result
    assert "net_change_kg" in result


def test_check_overreaching_returns_demo_when_no_data():
    training = _fresh_training()
    mcp = _FakeMCP()
    training.register(mcp, lambda t, p: None)
    out = json.loads(mcp.tools["training_check_overreaching"](exercise="squat", weeks=4))
    assert out["sample_data"] is True
    result = out["data"]
    assert result["exercise"] == "squat"
    assert result["risk"] in ("elevated", "moderate", "low", "insufficient_data")
    assert "recommendation" in result


def test_log_session_and_weekly_total(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path))
    from tests.helpers import call, purge_robo_trainer

    purge_robo_trainer()
    from robo_trainer.server import create_server

    server = create_server()
    a = call(server, "training_log_session", kind="cardio", minutes=30, activity="run", distance_km=5, rpe=6, date="2026-11-09")
    assert a["logged"]["kind"] == "cardio" and a["last_7_days"] == {"sessions": 1, "minutes": 30.0}
    b = call(server, "training_log_session", kind="cardio", minutes=20, date="2026-11-11")
    assert b["last_7_days"] == {"sessions": 2, "minutes": 50.0}
    c = call(server, "training_log_session", kind="mobility", minutes=15, date="2026-11-11")
    assert c["last_7_days"] == {"sessions": 1, "minutes": 15.0}


def test_log_session_rejects_bad_input(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path))
    import asyncio

    from tests.helpers import purge_robo_trainer

    purge_robo_trainer()
    from robo_trainer.server import create_server

    server = create_server()

    def text(**kw):
        res = asyncio.run(server.call_tool("training_log_session", kw))
        blocks = res[0] if isinstance(res, tuple) else res
        return blocks[0].text

    assert "kind must be one of" in text(kind="swim", minutes=30)
    assert "minutes" in text(kind="cardio", minutes=0)
    assert "minutes" in text(kind="cardio", minutes=601)
    assert "rpe" in text(kind="cardio", minutes=30, rpe=11)
