import json
import sqlite3

import pytest

import app as deckprint


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database = tmp_path / "test.sqlite3"
    monkeypatch.setattr(deckprint, "DATABASE", database)
    deckprint.initialize_database()
    deckprint.app.config.update(TESTING=True)
    with deckprint.app.test_client() as test_client:
        yield test_client


def test_calculation_returns_frame_plan_and_logs_entry(client, tmp_path, monkeypatch):
    response = client.post(
        "/",
        data={
            "length_ft": "12",
            "length_in": "0",
            "width_ft": "10",
            "width_in": "0",
            "overhang_ft": "0",
            "overhang_in": "2",
            "spacing": "16",
        },
    )

    assert response.status_code == 200
    assert b"11 ft 8" in response.data
    assert b"9 ft 8" in response.data
    assert b"joists" in response.data

    with sqlite3.connect(deckprint.DATABASE) as connection:
        row = connection.execute(
            "SELECT deck_length_in, deck_width_in, overhang_in, joist_count, entry_json FROM deck_entries"
        ).fetchone()
    assert row[:4] == (144.0, 120.0, 2.0, 10)
    assert json.loads(row[4])["joist_spacing_in"] == 16


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("length_in", "12", "0–11 inches"),
        ("spacing", "12", "Choose a joist spacing"),
        ("overhang_ft", "6", "less than half the deck width"),
    ],
)
def test_invalid_input_is_rejected_and_not_logged(client, field, value, message):
    data = {
        "length_ft": "12",
        "length_in": "0",
        "width_ft": "10",
        "width_in": "0",
        "overhang_ft": "0",
        "overhang_in": "0",
        "spacing": "16",
    }
    data[field] = value
    response = client.post("/", data=data)

    assert response.status_code == 200
    assert message.encode() in response.data
    with sqlite3.connect(deckprint.DATABASE) as connection:
        assert connection.execute("SELECT COUNT(*) FROM deck_entries").fetchone()[0] == 0


def test_calculate_frame_uses_even_spacing_below_selected_maximum():
    result = deckprint.calculate_frame(144, 120, 0, 16)

    assert result["joist_count"] == 10
    assert result["actual_spacing"] == pytest.approx(15.7)
    assert len(result["joist_positions"]) == 10
    assert result["end_rim_length"] == "9 ft 9"
    assert result["joist_length"] == "9 ft 9"
