# Deckprint

Deckprint is a small Flask app that estimates a rectangular deck frame from finished deck dimensions, per-side decking overhang, and a selected maximum joist spacing.

## Run locally

Requires Python 3.10 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>.

## Run tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## How the estimate works

- Length, width, and overhang are entered in feet and inches. The overhang is applied equally to all four sides.
- The three joist options are maximum on-center spacing in inches; joists are spaced evenly across the frame length and will not exceed that maximum.
- The frame uses an assumed 1.5-inch actual thickness for side rims and joists. Long side rim boards use the full frame length; the two end rims fit between them. Joists run across the frame width between the side rims.
- Frame sizes and cuts are estimates, rounded to the nearest inch for display. Review the joist positions in inches before marking lumber.

This tool is not a structural design or a substitute for checking span tables, connections, materials, loads, footing design, product requirements, and local building codes with qualified professionals.

## Entry logging

Every successful calculation is stored in a local SQLite database at `instance/deckprint.sqlite3`. The database is intentionally excluded from Git. Set `DECKPRINT_DATABASE` to a persistent database file path when running the app elsewhere. Hosting providers with ephemeral filesystems will lose the log on restart unless a persistent disk is configured. No IP address or account information is collected.

## Deploy and share

Push this project to a GitHub repository, then connect that repository to a Python hosting provider that supports Flask and persistent storage. Configure the provider's start command as:

```text
gunicorn app:app
```

Add a persistent disk and set `DECKPRINT_DATABASE` to a file on that disk. Do not commit the SQLite database or secrets. GitHub stores and shares the source code; it does not by itself host a live Flask website.
