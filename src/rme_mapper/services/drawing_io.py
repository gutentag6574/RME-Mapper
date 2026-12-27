"""Interchange for vector layers. No external references from imported files are opened."""
from __future__ import annotations
import csv
import json
import os
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET
import zipfile

from rme_mapper.models.map_point import MapPoint
from .drawing import make, metrics, ring, validate, vertices, STYLE
from .field_import_service import read_field_file, MAX_COORDINATES


def feature_rows(points, records):
    for p in points:
        yield dict(type="Point", coordinates=[p.longitude,p.latitude]), dict(name=p.name, description=p.description)
    for r in records:
        pts = vertices(r, True)
        geometry = (dict(type="Polygon", coordinates=[pts]) if r["kind"]=="polygon" else
                    dict(type="Point", coordinates=pts[0]) if r["kind"]=="text" else
                    dict(type="LineString", coordinates=pts))
        props = {k:r[k] for k in ("name","description","folder","tool","closed",*STYLE) if k in r}
        if r["kind"]=="text":
            props["tool"]="text"
        yield geometry,props


def read_vectors(path):
    path=Path(path)
    ext=path.suffix.lower()
    if ext in (".gpx",".kml",".kmz"):
        return read_field_file(path)
    if path.stat().st_size>100*1024**2:
        raise ValueError("Размер файла превышает 100 МБ")
    if ext==".shp":
        import pyogrio.raw as ogr
        import numpy as np
        from shapely import from_wkb, transform
        from shapely.geometry import mapping
        from pyproj import Transformer
        meta,_,wkb,values=ogr.read(path,max_features=MAX_COORDINATES+1)
        if not meta.get("crs"):
            raise ValueError("Отсутствует .prj с системой координат")
        convert=Transformer.from_crs(meta["crs"],4326,always_xy=True).transform
        def shapes():
            for i,raw in enumerate(wkb):
                obj=transform(from_wkb(raw),lambda xy: np.column_stack(convert(xy[:,0],xy[:,1])))
                yield dict(geometry=mapping(obj),properties={k.lower():v[i] for k,v in zip(meta["fields"],values)})
        features=shapes()
    else:
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        features=data["features"] if data.get("type")=="FeatureCollection" else [data]
    points,records=[],[]
    count=0
    for f in features:
        geom=f["geometry"]
        props=f.get("properties") or {}
        name=str(props.get("name") or path.stem)[:256]
        desc=str(props.get("description",props.get("descr","")) or "")[:10000]
        kind=geom["type"].removeprefix("Multi")
        parts=geom["coordinates"] if geom["type"].startswith("Multi") else [geom["coordinates"]]
        for coords in parts:
            if kind=="Polygon":
                if len(coords)!=1:
                    raise ValueError("Полигоны с внутренними кольцами не поддерживаются")
                coords=coords[0]
            elif kind=="Point":
                coords=[coords]
            elif kind!="LineString":
                raise ValueError("Неподдерживаемая геометрия")
            count+=len(coords)
            if count>MAX_COORDINATES:
                raise ValueError("Более 100 000 координат")
            pts=[[float(v[0]),float(v[1])] for v in coords]
            if kind=="Point" and props.get("tool")!="text":
                x,y=pts[0]
                if not(-180<=x<=180 and -90<=y<=90):
                    raise ValueError("Проверьте координаты")
                points.append(MapPoint(name,y,x,description=desc))
                continue
            tool={"Point":"text","Polygon":"polygon","LineString":"route"}[kind]
            r=make(tool,pts,name,description=desc,folder=str(props.get("folder",""))[:300])
            if kind=="LineString" and (props.get("closed") is True or pts[0]==pts[-1]):
                r["closed"]=True
            if props.get("tool") in ("line","route","arrow","free","rectangle","circle"):
                r["tool"]=props["tool"]
            for k,default in STYLE.items():
                value=props.get(k)
                if type(value) is type(default) and (type(value)!=int or 0<=value<=100):
                    r[k]=value
            records.append(validate(r))
    return points,records


def write_shp(path,rows):
    import numpy as np
    import pyogrio.raw as ogr
    from shapely.geometry import shape
    kinds={g["type"] for g,p in rows}
    if len(kinds)!=1:
        raise ValueError("Для SHP выберите только один тип геометрии")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        output=Path(tmp)/path.name
        ogr.write(output,np.array([shape(g).wkb for g,p in rows],dtype=object),
                  [np.array([str(p.get(k,"")) for g,p in rows],dtype=object) for k in ("name","description")],
                  ["name","descr"],geometry_type=kinds.pop(),crs="EPSG:4326",encoding="UTF-8",
                  driver="ESRI Shapefile")
        files=list(Path(tmp).iterdir())
        if any((path.parent / f.name).exists() for f in files):
            raise FileExistsError("Для комплекта SHP выберите новое имя")
        for f in files:
            f.rename(path.parent/f.name)


def document(rows,gpx,links):
    sub=ET.SubElement
    if gpx:
        root=ET.Element("gpx",version="1.1",creator="GeoPoint Mapper",xmlns="http://www.topografix.com/GPX/1/1")
    else:
        root=ET.Element("kml",xmlns="http://www.opengis.net/kml/2.2")
        doc=sub(root,"Document")
    for i,(g,p) in enumerate(rows):
        kind=g["type"]
        coords=g["coordinates"]
        if kind=="Polygon":
            coords=coords[0]
        if gpx:
            if kind=="Point":
                node=sub(root,"wpt",lat=str(coords[1]),lon=str(coords[0]))
            else:
                node=sub(root,"trk")
            sub(node,"name").text=p["name"]
            if kind!="Point":
                seg=sub(node,"trkseg")
                for x,y in coords:
                    sub(seg,"trkpt",lon=str(x),lat=str(y))
        else:
            mark=sub(doc,"Placemark")
            sub(mark,"name").text=p["name"]
            from html import escape
            desc=escape(p.get("description",""))
            for link in links.get(i,[]):
                desc+=f'<br/><a href="{escape(link)}">{escape(Path(link).name)}</a>'
            sub(mark,"description").text=desc
            node=sub(mark,kind)
            if kind=="Polygon":
                node=sub(sub(node,"outerBoundaryIs"),"LinearRing")
            if kind=="Point":
                coords=[coords]
            sub(node,"coordinates").text=" ".join(f"{x},{y}" for x,y in coords)
    return ET.tostring(root, encoding="utf-8",xml_declaration=True)


def table(points,records):
    yield ["Название","Тип","Вершина","Долгота","Широта","Длина, м","Площадь, м²","Описание"]
    def safe(v):
        return "'"+v if v.lstrip().startswith(("=","+","-","@")) else v
    for p in points:
        yield [safe(p.name),"point",1,p.longitude,p.latitude,None,None,safe(p.description)]
    for r in records:
        d,a=metrics(r)
        for i,(x,y) in enumerate(vertices(r),1):
            yield [safe(r["name"]),r["kind"],i,x,y,d,a,safe(r.get("description",""))]


def export_vectors(path,points,records,attachments=False):
    path=Path(path)
    ext=path.suffix.lower()
    if not points and not records:
        raise ValueError("Нет объектов для экспорта")
    rows=list(feature_rows(points,records))
    if ext==".shp":
        return write_shp(path,rows)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        output=Path(tmp)/path.name
        if ext==".csv":
            with output.open("w",encoding="utf-8-sig",newline="") as file:
                csv.writer(file,delimiter=";").writerows(table(points,records))
        elif ext==".xlsx":
            from openpyxl import Workbook
            book=Workbook(write_only=True)
            sheet=book.create_sheet("Objects")
            for row in table(points,records):
                sheet.append(row)
            book.save(output)
        elif ext==".kmz":
            with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as z:
                links={}
                if attachments:
                    files=[p.attachments for p in points]+[r.get("attachments",[]) for r in records]
                    for i,group in enumerate(files):
                        for j,file in enumerate(group):
                            target=f"files/{i}/{j}/{Path(file).name}"
                            z.write(file,target)
                            links.setdefault(i,[]).append(target)
                z.writestr("doc.kml",document(rows,False,links))
        elif ext in (".gpx",".kml"):
            output.write_bytes(document(rows,ext==".gpx",{}))
        elif ext in (".json",".geojson"):
            output.write_text(json.dumps(dict(type="FeatureCollection",features=[
                dict(type="Feature",geometry=g,properties=p) for g,p in rows]),ensure_ascii=False,allow_nan=False),encoding="utf-8")
        else:
            raise ValueError("Выберите формат файла")
        os.replace(output,path)
