"""Geometry shared by editing, geodesic measurements and interchange.
Coordinates are WGS84 (longitude, latitude). A ring stores its first vertex once.
"""
from __future__ import annotations

import math
from uuid import uuid4

from pyproj import Geod
from shapely.geometry import MultiPoint, Polygon
from shapely.validation import explain_validity

GEOD = Geod(ellps="WGS84")
STYLE = dict(color="#007e79", width=3, dash="solid", fill="#15af97", alpha=22,
             hatch=False, font=12, label=True, metrics=False, opacity=100)


def ring(record):
    return record["kind"] == "polygon" or record.get("closed", False)


def vertices(record, close=False):
    pts = [list(p[:2]) for p in record["coordinates"]]
    if ring(record) and len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if close and pts and ring(record):
        pts.append(pts[0])
    return pts


def validate(record):
    kind = record["kind"]
    if kind not in ("line", "polygon", "text"):
        raise ValueError("Неподдерживаемая геометрия")
    pts = vertices(record)
    if not (3 if ring(record) else 2 if kind == "line" else 1) <= len(pts) <= 100000:
        raise ValueError("Проверьте количество вершин")
    if any(not (-180 <= x <= 180 and -90 <= y <= 90) for x,y in pts):
        raise ValueError("Проверьте координаты вершин")
    if any(a == b for a,b in zip(pts,pts[1:])):
        raise ValueError("Соседние вершины совпадают")
    if kind == "polygon":
        shape = Polygon(pts)
        if not shape.is_valid:
            raise ValueError(explain_validity(shape).replace("Self-intersection", "Пересечение сторон"))
    record["coordinates"] = pts
    return record


def make(tool, pts, name, **options):
    kind = "text" if tool == "text" else "polygon" if tool in ("polygon","rectangle","circle") else "line"
    return dict(dict(kind=kind, tool=tool, name=name, id=uuid4().hex,
                     visible=True, coordinates=[list(p) for p in pts]), **options)


def destination(start, az, distance):
    return list(GEOD.fwd(*start,az,distance)[:2])


def circle(center, radius):
    return [destination(center, a, radius) for a in range(0,360,3)]


def boundary(pts):
    hull = MultiPoint(pts).convex_hull
    if hull.geom_type != "Polygon":
        raise ValueError("Выберите хотя бы три точки, не лежащие на одной прямой")
    return [list(p) for p in hull.exterior.coords[:-1]]


def legs(record):
    pts = vertices(record, True)
    for a,b in zip(pts,pts[1:]):
        az,_,d = GEOD.inv(*a,*b)
        yield a,b,d,az % 360


def metrics(record):
    pts = vertices(record, True)
    if len(pts) < 2:
        return 0.,0.
    xs,ys = zip(*pts)
    if record["kind"] == "polygon":
        area,perimeter = GEOD.polygon_area_perimeter(xs,ys)
        return perimeter,abs(area)
    return GEOD.line_length(xs,ys),0.


def spaced(record, step, maximum=100000):
    if not math.isfinite(step) or step <= 0 or metrics(record)[0] / step >= maximum:
        raise ValueError("Увеличьте шаг расстановки точек")
    pos = 0.
    result = []
    for a,b,d,az in legs(record):
        while pos < d - 1e-7:
            result.append(destination(a,az,pos))
            pos += step
        pos -= d
    if not ring(record) and abs(pos) < 1e-7:
        result.append(vertices(record)[-1])
    return result


def affine(pts, turn, scale):
    lon = sum(p[0] for p in pts)/len(pts)
    lat = sum(p[1] for p in pts)/len(pts)
    result = []
    for p in pts:
        az,_,d = GEOD.inv(lon,lat,*p)
        result.append(destination((lon,lat),az+turn,d*scale))
    return result
