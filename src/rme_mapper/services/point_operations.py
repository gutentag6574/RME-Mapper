"""Batch operations in geographic coordinates. No UI state is changed here."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from itertools import product
from math import cos, sin, radians, floor, isfinite
from rme_mapper.services.geodesic_service import GeodesicService


def valid_position(point):
    return -90 <= point.latitude <= 90 and -180 <= point.longitude <= 180


def distance_azimuth(a, b):
    az, _, metres = GeodesicService.get_geod().inv(a.longitude, a.latitude, b.longitude, b.latitude)
    return metres, az % 360 if metres else None


def duplicate_pairs(points, tolerance):
    # A 3D grid also handles points on opposite sides of the antimeridian.
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError(tolerance)
    step = max(tolerance, 0.001) / 6300000
    cells = defaultdict(list)
    offsets = tuple(product((-1, 0, 1), repeat=3))
    for point in points:
        if not valid_position(point):
            continue
        lat, lon = radians(point.latitude), radians(point.longitude)
        x, y, z = (floor(c / step) for c in (cos(lat)*cos(lon), cos(lat)*sin(lon), sin(lat)))
        for dx, dy, dz in offsets:
            for other in cells.get((x+dx, y+dy, z+dz), ()):
                distance, _ = distance_azimuth(point, other)
                if distance <= tolerance:
                    yield other, point, distance
        cells[x, y, z].append(point)


def renumber(all_points, selection, start, digits, prefix=None):
    excluded = {p.id for p in selection}
    if not selection or start < 0 or not 1 <= digits <= 12 or any(p.locked for p in selection):
        raise ValueError("Invalid selection")
    fixed = [p for p in all_points if p.id not in excluded]
    used = {p.object_number.lstrip("0") or "0" for p in fixed if p.object_number}
    names = {p.name.casefold() for p in fixed}
    output = []
    for p in selection:
        while True:
            code = str(start).zfill(digits)
            name = p.name if prefix is None else f"{prefix.strip()} {code}".strip()
            if str(start) not in used and (prefix is None or name.casefold() not in names):
                break
            start += 1
        output.append(replace(p, name=name, object_number=code))
        start += 1
    return output


def move_group(points, anchor, latitude, longitude):
    """Preserve WGS84 distance and bearing from the dragged marker."""
    if any(p.locked for p in points) or anchor.id not in {p.id for p in points}:
        raise ValueError("Invalid selection")
    result = []
    for p in points:
        distance, bearing = distance_azimuth(anchor, p)
        lon, lat, _ = GeodesicService.get_geod().fwd(longitude, latitude, bearing or 0, distance)
        moved = replace(p, latitude=lat, longitude=lon)
        if not valid_position(moved):
            raise ValueError("Invalid coordinate")
        result.append(moved)
    return result
