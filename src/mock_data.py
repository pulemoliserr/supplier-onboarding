"""Create the mock database and sanctions list.

    python src/mock_data.py            # writes mock/suppliers.db and mock/sanctions.csv
    python src/mock_data.py --out DIR  # writes into another folder
"""
import argparse
import csv
import sqlite3
from pathlib import Path

from names import clean_name
from seed_data import SANCTIONS, SUPPLIERS
from validate import make_vat

SCHEMA = """
CREATE TABLE suppliers (
    supplier_id  TEXT PRIMARY KEY,
    company_name TEXT NOT NULL,
    name_clean   TEXT NOT NULL,
    vat_id       TEXT NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('active', 'blocked'))
);
CREATE INDEX idx_suppliers_vat ON suppliers (vat_id);
CREATE INDEX idx_suppliers_blocked_name ON suppliers (status, name_clean);
"""


def build_db(path):
    """Create (or replace) the suppliers database at `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO suppliers VALUES (?, ?, ?, ?, ?)",
        [(sid, name, clean_name(name), make_vat(d8), status)
         for sid, name, d8, status in SUPPLIERS],
    )
    conn.commit()
    conn.close()


def write_sanctions(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["entry_id", "name", "country"])
        w.writerows(SANCTIONS)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "mock"))
    out = Path(p.parse_args().out)
    build_db(out / "suppliers.db")
    write_sanctions(out / "sanctions.csv")
    print(f"wrote {out / 'suppliers.db'} and {out / 'sanctions.csv'}")
