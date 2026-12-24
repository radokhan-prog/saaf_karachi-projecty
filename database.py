"""Storage and rules. Every status change is also written to 'events' (the proof trail)."""
import random, sqlite3, uuid
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
from PIL import Image

BASE = Path(__file__).parent
DB, PHOTOS = BASE / "saaf.db", BASE / "photos"
AREAS = ["Korangi", "Saddar", "Gulshan", "Lyari", "North Nazimabad", "Malir"]
TYPES = ["Household", "Construction", "Blocked drain", "Plastic/recyclable"]
# The only allowed moves. A report closes only after a resident confirms.
RULES = {"Reported": ["Assigned", "Rejected"], "Reopened": ["Assigned"],
         "Assigned": ["Cleaned"], "Cleaned": ["Closed", "Reopened"]}

def connect():
    return sqlite3.connect(DB)

def init():
    PHOTOS.mkdir(exist_ok=True)
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, area TEXT,
          landmark TEXT, type TEXT, status TEXT, collector TEXT, supporters INTEGER DEFAULT 0,
          before_photo TEXT, after_photo TEXT, is_sample INTEGER DEFAULT 0)""")
        c.execute("CREATE TABLE IF NOT EXISTS events(report_id INTEGER, status TEXT, at TEXT)")

def log(c, rid, status, at=None):
    c.execute("INSERT INTO events VALUES(?,?,?)", (rid, status, (at or datetime.now()).isoformat()))

def save_photo(upload):
    Image.open(upload).verify()  # reject files that are not real images
    name = f"{uuid.uuid4().hex}{Path(upload.name).suffix.lower()}"
    (PHOTOS / name).write_bytes(upload.getvalue())
    return name

def find_duplicate(area, landmark):
    key = " ".join(landmark.lower().split())
    with connect() as c:
        rows = c.execute("SELECT id, landmark FROM reports WHERE area=? AND status NOT IN ('Closed','Rejected')", (area,))
        return next((i for i, l in rows if " ".join(l.lower().split()) == key), None)

def create(area, landmark, kind, photo):
    with connect() as c:
        rid = c.execute("INSERT INTO reports(area,landmark,type,status,before_photo) VALUES(?,?,?,'Reported',?)",
                        (area, landmark.strip(), kind, photo)).lastrowid
        log(c, rid, "Reported")
    return rid

def support(rid):
    with connect() as c:
        c.execute("UPDATE reports SET supporters=supporters+1 WHERE id=?", (rid,))

def move(rid, new, **fields):
    """Change status only if RULES allow it. fields: collector or after_photo."""
    with connect() as c:
        old = c.execute("SELECT status FROM reports WHERE id=?", (rid,)).fetchone()
        if not old or new not in RULES.get(old[0], []):
            raise ValueError(f"Cannot move report {rid} to {new}")
        for col, val in {"status": new, **fields}.items():
            assert col in ("status", "collector", "after_photo")
            c.execute(f"UPDATE reports SET {col}=? WHERE id=?", (val, rid))
        log(c, rid, new)

def load():
    with connect() as c:
        return (pd.read_sql("SELECT * FROM reports", c),
                pd.read_sql("SELECT * FROM events", c, parse_dates={"at": {"format": "ISO8601"}}))

def add_samples(n=40):
    r = random.Random(7)
    with connect() as c:
        if c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]:
            return
        for _ in range(n):
            status = r.choice(["Reported", "Assigned", "Cleaned", "Closed", "Closed", "Reopened"])
            at = datetime.now() - timedelta(days=r.randint(6, 30))
            rid = c.execute("INSERT INTO reports(area,landmark,type,status,collector,supporters,is_sample) VALUES(?,?,?,?,?,?,1)",
                (r.choices(AREAS, [5, 2, 3, 3, 1, 2])[0], r.choice(["Near school", "Main market", "Park gate", "Masjid lane"]),
                 r.choice(TYPES), status, None if status == "Reported" else r.choice(["Rashid", "Aslam"]), r.randint(0, 6))).lastrowid
            path = {"Reported": [], "Assigned": ["Assigned"], "Cleaned": ["Assigned", "Cleaned"],
                    "Closed": ["Assigned", "Cleaned", "Closed"], "Reopened": ["Assigned", "Cleaned", "Reopened"]}[status]
            log(c, rid, "Reported", at)
            for s in path:
                at += timedelta(hours=r.randint(5, 40))
                log(c, rid, s, at)
