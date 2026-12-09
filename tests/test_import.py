import json

import pytest

from robo_trainer import db, export, importer


def _seed(home):
    db.init_db()
    with db.get_conn() as conn:
        conn.execute("INSERT INTO bodyweight_log (date, weight_kg) VALUES ('2026-11-01', 82.5)")
        conn.execute("INSERT INTO bodyweight_log (date, weight_kg) VALUES ('2026-11-02', 82.1)")
        conn.execute("INSERT INTO sleep_log (date, hours) VALUES ('2026-11-02', 7.5)")


@pytest.fixture
def exported(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path / "a"))
    _seed(tmp_path)
    out = tmp_path / "out.json"
    assert export.main([str(out)]) == 0
    return out


def test_round_trip_into_a_fresh_home(exported, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path / "b"))
    assert importer.main([str(exported)]) == 0
    assert "imported 4 rows into 3 tables" in capsys.readouterr().out
    with db.get_conn() as conn:
        rows = [tuple(r) for r in conn.execute("SELECT id, date, weight_kg FROM bodyweight_log ORDER BY id")]
    assert rows == [(1, "2026-11-01", 82.5), (2, "2026-11-02", 82.1)]


def test_refuses_to_mix_into_existing_data_and_changes_nothing(exported, capsys):
    before = db.db_path().read_bytes()
    assert importer.main([str(exported)]) == 1
    err = capsys.readouterr().err
    assert "already has data" in err and "nothing was changed" in err
    assert db.db_path().read_bytes() == before


def test_unknown_table_or_column_is_rejected_and_leaves_no_database(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path / "c"))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"tables": {"bodyweight_log": [{"date": "2026-11-01", "evil\" ;--": 1}]}}))
    assert importer.main([str(bad)]) == 1
    assert "unknown column" in capsys.readouterr().err
    assert not db.db_path().exists()
    bad.write_text(json.dumps({"tables": {"nope": [{"a": 1}]}}))
    assert importer.main([str(bad)]) == 1
    assert 'unknown table "nope"' in capsys.readouterr().err


def test_failed_insert_rolls_back_every_table(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path / "d"))
    bad = tmp_path / "bad.json"
    doc = {"tables": {"bodyweight_log": [{"date": "2026-11-01", "weight_kg": 80}, {"weight_kg": 81}]}}
    bad.write_text(json.dumps(doc))
    assert importer.main([str(bad)]) == 1
    assert "nothing was changed" in capsys.readouterr().err


def test_not_an_export_file_and_bad_arguments(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROBO_TRAINER_HOME", str(tmp_path / "e"))
    f = tmp_path / "x.json"
    f.write_text("not json")
    assert importer.main([str(f)]) == 1
    assert "not valid JSON" in capsys.readouterr().err
    f.write_text('{"hello": 1}')
    assert importer.main([str(f)]) == 1
    assert "not a robo-trainer export" in capsys.readouterr().err
    assert importer.main([]) == 2
    assert importer.main(["--bogus"]) == 2
    assert importer.main([str(tmp_path / "missing.json")]) == 1
