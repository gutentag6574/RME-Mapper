"""Named offline areas are independent of the disposable HTTP tile cache."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from PySide6.QtCore import QStandardPaths
from rme_mapper.services.tile_math import TileMath


def data_folder():
    base = os.environ.get("RME_MAPPER_SETTINGS_DIR") or QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation)
    path = Path(base) / "GeoPointMapper" / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return path


def permitted_source(provider):
    if not provider or not provider.is_custom:
        return False
    try:
        url = urlsplit(provider.url_template)
        host = (url.hostname or "").rstrip(".")
    except ValueError:
        return False
    return (url.scheme in ("https", "http") and bool(host) and
            not any(host == suffix or host.endswith("." + suffix) for suffix in
                    ("openstreetmap.org", "osm.org", "mapbox.com", "mapbox.cn")))


def area_ranges(bounds, first, last):
    return [(z, *TileMath.extent_to_tile_range(*bounds, z, margin=0)) for z in range(first, last+1)]


def tile_count(ranges):
    return sum((right-left+1)*(bottom-top+1) for _, left, top, right, bottom in ranges)


def tiles(ranges):
    for z, left, top, right, bottom in ranges:
        for x in range(left, right+1):
            for y in range(top, bottom+1):
                yield z, x, y


class AreaStore:
    def __init__(self, provider, folder=None):
        self.source = hashlib.sha256((provider.id + "\n" + provider.url_template).encode()).hexdigest()
        self.path = (folder or data_folder()) / "areas.sqlite3"
        self.db = sqlite3.connect(self.path, timeout=1)
        with self.db:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("""CREATE TABLE IF NOT EXISTS areas(
                id INTEGER PRIMARY KEY, source TEXT, name TEXT, bounds TEXT, lo INTEGER, hi INTEGER)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS tiles(
                area INTEGER REFERENCES areas(id) ON DELETE CASCADE, z INTEGER, x INTEGER, y INTEGER,
                image BLOB, PRIMARY KEY(area,z,x,y))""")
            self.db.execute("CREATE INDEX IF NOT EXISTS location ON tiles(z,x,y)")

    def add(self, name, bounds, lo, hi):
        with self.db:
            return self.db.execute("INSERT INTO areas(source,name,bounds,lo,hi) VALUES(?,?,?,?,?)",
                (self.source, name, json.dumps(bounds), lo, hi)).lastrowid

    def areas(self):
        return [(i,name,json.loads(bounds),lo,hi) for i,name,bounds,lo,hi in self.db.execute(
            "SELECT id,name,bounds,lo,hi FROM areas WHERE source=? ORDER BY id DESC",(self.source,))]

    def remove(self, area):
        with self.db:
            self.db.execute("DELETE FROM areas WHERE id=? AND source=?", (area,self.source))

    def saved(self, area):
        return set(self.db.execute("SELECT z,x,y FROM tiles WHERE area=?", (area,)))

    def put(self, area, key, data):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO tiles VALUES(?,?,?,?,?)", (area,*key,data))

    def read(self, z,x,y):
        row = self.db.execute("""SELECT image FROM tiles JOIN areas ON areas.id=tiles.area
            WHERE z=? AND x=? AND y=? AND source=? ORDER BY area DESC LIMIT 1""",(z,x,y,self.source)).fetchone()
        return row[0] if row else None

    def close(self):
        self.db.close()
