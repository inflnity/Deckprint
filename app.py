import json
import math
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, render_template, request


BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DECKPRINT_DATABASE", BASE_DIR / "instance" / "deckprint.sqlite3"))
VALID_SPACINGS = {14, 15, 16}
FRAMING_THICKNESS_IN = 1.5

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024


@contextmanager
def get_connection():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS deck_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                deck_length_in REAL NOT NULL,
                deck_width_in REAL NOT NULL,
                overhang_in REAL NOT NULL,
                joist_spacing_in INTEGER NOT NULL,
                frame_length_in REAL NOT NULL,
                frame_width_in REAL NOT NULL,
                joist_count INTEGER NOT NULL,
                entry_json TEXT NOT NULL
            )
            """
        )


def format_dimension(inches):
    total_inches = round(inches)
    feet, remainder = divmod(total_inches, 12)
    if remainder == 0:
        return f"{feet} ft"
    if feet == 0:
        return f'{remainder}"'
    return f'{feet} ft {remainder}"'


def calculate_frame(deck_length_in, deck_width_in, overhang_in, spacing_in):
    frame_length = deck_length_in - 2 * overhang_in
    frame_width = deck_width_in - 2 * overhang_in
    inner_joist_length = frame_width - 2 * FRAMING_THICKNESS_IN
    usable_joist_run = frame_length - 2 * FRAMING_THICKNESS_IN

    joist_count = max(2, math.ceil(usable_joist_run / spacing_in) + 1)
    first_center = FRAMING_THICKNESS_IN + FRAMING_THICKNESS_IN / 2
    last_center = frame_length - first_center
    actual_spacing = (last_center - first_center) / (joist_count - 1)
    positions = [
        round(first_center + index * actual_spacing, 1)
        for index in range(joist_count)
    ]

    return {
        "deck_length": format_dimension(deck_length_in),
        "deck_width": format_dimension(deck_width_in),
        "frame_length": format_dimension(frame_length),
        "frame_width": format_dimension(frame_width),
        "frame_length_in": round(frame_length, 1),
        "frame_width_in": round(frame_width, 1),
        "overhang": format_dimension(overhang_in),
        "spacing": spacing_in,
        "joist_count": joist_count,
        "actual_spacing": round(actual_spacing, 1),
        "joist_positions": positions,
        "long_rim_length": format_dimension(frame_length),
        "end_rim_length": format_dimension(frame_width - 2 * FRAMING_THICKNESS_IN),
        "joist_length": format_dimension(inner_joist_length),
        "framing_thickness": FRAMING_THICKNESS_IN,
    }


def parse_dimension(feet_field, inches_field, label, errors, allow_zero=False):
    try:
        feet = int(request.form.get(feet_field, ""))
        inches = int(request.form.get(inches_field, ""))
    except (TypeError, ValueError):
        errors.append(f"Enter whole numbers for {label} feet and inches.")
        return None

    if feet < 0 or inches < 0 or inches > 11:
        errors.append(f"{label} must use non-negative feet and 0–11 inches.")
        return None

    total = feet * 12 + inches
    if total == 0 and not allow_zero:
        errors.append(f"{label} must be greater than zero.")
        return None
    return total


@app.route("/", methods=["GET", "POST"])
def index():
    errors = []
    result = None
    form_values = request.form.to_dict() if request.method == "POST" else {}

    if request.method == "POST":
        deck_length = parse_dimension("length_ft", "length_in", "Deck length", errors)
        deck_width = parse_dimension("width_ft", "width_in", "Deck width", errors)
        overhang = parse_dimension(
            "overhang_ft", "overhang_in", "Overhang", errors, allow_zero=True
        )

        if deck_length is not None and deck_length > 2400:
            errors.append("Deck length cannot exceed 200 feet.")
        if deck_width is not None and deck_width > 2400:
            errors.append("Deck width cannot exceed 200 feet.")
        if overhang is not None and overhang > 120:
            errors.append("Overhang cannot exceed 10 feet.")

        try:
            spacing = int(request.form.get("spacing", ""))
            if spacing not in VALID_SPACINGS:
                errors.append("Choose a joist spacing of 14, 15, or 16 inches.")
        except ValueError:
            spacing = None
            errors.append("Choose a joist spacing of 14, 15, or 16 inches.")

        if deck_length is not None and overhang is not None and deck_length <= 2 * overhang:
            errors.append("The overhang must be less than half the deck length.")
        if deck_width is not None and overhang is not None and deck_width <= 2 * overhang:
            errors.append("The overhang must be less than half the deck width.")
        if deck_width is not None and overhang is not None:
            frame_width = deck_width - 2 * overhang
            if frame_width <= 2 * FRAMING_THICKNESS_IN:
                errors.append("The frame is too narrow for the assumed 1.5-inch joists.")
        if deck_length is not None and overhang is not None:
            frame_length = deck_length - 2 * overhang
            if frame_length <= 2 * FRAMING_THICKNESS_IN:
                errors.append("The frame is too short to fit the end rims and joists.")

        if not errors:
            result = calculate_frame(deck_length, deck_width, overhang, spacing)
            entry = {
                "deck_length_in": deck_length,
                "deck_width_in": deck_width,
                "overhang_in": overhang,
                "joist_spacing_in": spacing,
                "frame": result,
            }
            with get_connection() as connection:
                connection.execute(
                    """
                    INSERT INTO deck_entries (
                        created_at, deck_length_in, deck_width_in, overhang_in,
                        joist_spacing_in, frame_length_in, frame_width_in,
                        joist_count, entry_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        datetime.now(timezone.utc).isoformat(),
                        deck_length,
                        deck_width,
                        overhang,
                        spacing,
                        result["frame_length_in"],
                        result["frame_width_in"],
                        result["joist_count"],
                        json.dumps(entry),
                    ),
                )

    return render_template("index.html", errors=errors, result=result, form=form_values)


initialize_database()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
