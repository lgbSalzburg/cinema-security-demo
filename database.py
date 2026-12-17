import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def initialize(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone():
        db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        db.executemany('INSERT INTO customers VALUES(?,?)', [(1,'Customer A'),(2,'Customer B')])
        for hall, rows in [(1,8),(2,10),(3,12)]:
            db.execute('INSERT INTO halls VALUES(?,?,?,15)', (hall, f'Cinema {hall}', rows))
            db.execute('INSERT INTO screenings VALUES(?,?,?,?,1200)', (hall,hall,['The Last Starlight','Midnight Expressway','Beyond the Horizon'][hall-1], '2030-06-15 19:30 UTC'))
            db.executemany('INSERT INTO seats(hall_id,row_number,seat_number) VALUES(?,?,?)', [(hall,r,s) for r in range(1,rows+1) for s in range(1,16)])
        db.execute("INSERT INTO settings VALUES(1,'insecure',0)")
    db.close()
