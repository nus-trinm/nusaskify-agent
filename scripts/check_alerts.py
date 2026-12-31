"""Run the alert queries in ops/alerts.sql. Exits with status 1 if an alert fires.

Usage: check_alerts.py [database]   (default: the database of the app; it is only read)
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import config, db  # noqa: E402


def load_alerts():
    """Return (description, query) pairs."""
    parts = (ROOT / 'ops/alerts.sql').read_text(encoding='utf-8').split('-- alert: ')[1:]
    return [tuple(part.split('\n', 1)) for part in parts]


def check(database, now=None, show=print):
    """Return True if no alert fires."""
    if not Path(database).is_file():
        raise SystemExit(f'No database at {database}. Start the app first.')
    connection = sqlite3.connect(f'{Path(database).resolve().as_uri()}?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    quiet = True
    try:
        for description, query in load_alerts():
            found = connection.execute(query, {'now': now or db.utcnow()}).fetchall()
            show(f"{'ALERT' if found else 'ok   '} {description}")
            for row in found:
                show('      ' + ', '.join(f'{key}={row[key]}' for key in row.keys()))
            quiet = quiet and not found
    finally:
        connection.close()
    return quiet


if __name__ == '__main__':
    sys.exit(0 if check(sys.argv[1] if len(sys.argv) > 1 else config.DB_PATH) else 1)
