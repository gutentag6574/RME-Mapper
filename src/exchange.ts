import { GeoJSON, GPX, KML } from "ol/format";
import Papa from "papaparse";
import {
  type AnyObj,
  dms,
  type Group,
  channels,
  convert,
  coord,
  isPoint,
  lookup,
  marker,
  metrics,
  parseDegree,
  point,
  type Point,
  rgb,
  setShape,
  shape,
  type Shape,
  uid,
  valid,
  vertices,
  type XY,
} from "./domain";
import { base, ext, read, save, text } from "./files";
import catalog from "./markers.json";

export type Batch = { points: Point[]; shapes: Shape[]; errors: string[] };
const batch = (): Batch => ({ points: [], shapes: [], errors: [] });
export type Table = { fields: string[]; rows: string[][]; sheets?: string[] };
export const fields: Record<string, string[]> = {
  name: ["название", "точка", "имя", "name", "наименование", "объект"],
  latitude: ["lat", "latitude", "широта", "широта_wgs", "y", "lat_dms"],
  longitude: [
    "lon",
    "longitude",
    "долгота",
    "долгота_wgs",
    "lng",
    "x",
    "lon_dms",
  ],
  object_number: ["номер", "object_number", "№", "number", "код"],
  category: ["категория", "category"],
  description: ["описание", "комментарий", "description"],
  symbol: ["форма", "symbol", "marker_shape", "shape"],
  size: ["размер", "size", "marker_size"],
  color: ["color", "цвет", "marker_color", "marker_fill_color"],
  group: ["группа", "group"],
  visible: ["visible", "видимость"],
  opacity: ["marker_opacity_percent", "прозрачность"],
  stroke_color: ["marker_stroke_color", "обводка"],
  stroke_width: ["marker_stroke_width", "толщина обводки"],
  zone_color: ["zone_fill_color"],
  zone_border_color: ["zone_border_color"],
  zone_opacity: ["zone_opacity_percent"],
  zone_enabled: ["zone_enabled"],
  zone_border_style: ["zone_border_style"],
  zone_border_width: ["zone_border_width"],
  radius_m: [
    "радиус",
    "radius",
    "radius_m",
    "радиус, м",
    "радиус_зоны",
    "zone_radius_m",
  ],
  red: ["red", "r"],
  green: ["green", "g"],
  blue: ["blue", "b"],
  lat_deg: ["широта °", "lat_deg"],
  lat_min: ["широта ′", "lat_min"],
  lat_sec: ["широта ″", "lat_sec"],
  lat_dir: ["с / ю", "lat_dir"],
  lon_deg: ["долгота °", "lon_deg"],
  lon_min: ["долгота ′", "lon_min"],
  lon_sec: ["долгота ″", "lon_sec"],
  lon_dir: ["в / з", "lon_dir"],
  radius_unit: ["единицы радиуса", "ед_изм", "radius_unit"],
  ...Object.fromEntries(
    ["stroke", "zone", "zone_border"].flatMap((key, i) =>
      ["red", "green", "blue"].map((channel, j) => [
        key + "_" + channel,
        [
          ["обводка", "зона", "граница"][i] + " " + "rgb"[j],
          key + "_" + channel,
        ],
      ]),
    ),
  ),
};
export const detect = (table: Table) =>
  Object.fromEntries(
    Object.entries(fields).map(([k, aliases]) => [
      k,
      table.fields.findIndex(
        (f) =>
          aliases.includes(f.trim().toLowerCase()) ||
          f.trim().toLowerCase() === k,
      ),
    ]),
  );
export async function table(
  path: string,
  sheet = 0,
  encoding = "utf-8",
  delimiter = "",
  header = 1,
  pasted?: string,
  hasHeading = true,
): Promise<Table> {
  const bytes =
    pasted === undefined
      ? await read(path)
      : new TextEncoder().encode(pasted).buffer;
  if (ext(path) === "xlsx") {
    const Excel = (await import("exceljs")).default;
    const wb = new Excel.Workbook();
    await wb.xlsx.load(bytes);
    const rows: string[][] = [];
    wb.worksheets[sheet].eachRow((row, n) => {
      if (n < header) return;
      const line: string[] = [];
      row.eachCell({ includeEmpty: true }, (cell, col) => {
        line[col - 1] = cell.text;
      });
      rows.push(line);
    });
    return {
      fields: rows.shift() || [],
      rows,
      sheets: wb.worksheets.map((s) => s.name),
    };
  }
  let decoded: string;
  try {
    decoded = new TextDecoder(encoding === "auto" ? "utf-8" : encoding, {
      fatal: true,
    }).decode(bytes);
  } catch (e) {
    if (encoding !== "auto") throw e;
    decoded = new TextDecoder("windows-1251").decode(bytes);
  }
  const raw = decoded
    .split(/\r?\n/)
    .slice(Math.max(0, header - 1))
    .join("\n");
  const parsed = Papa.parse<string[]>(raw, {
    delimiter,
    skipEmptyLines: "greedy",
  });
  const rows = parsed.data;
  if (!hasHeading) {
    const len = rows.reduce((n, r) => Math.max(n, r.length), 0);
    if (len > 2048) throw Error("Проверьте разделитель таблицы");
    return {
      fields: Array.from(
        { length: len },
        (_, i) => ["X", "Y", "name"][i] || String(i + 1),
      ),
      rows,
    };
  }
  return { fields: rows.shift() || [], rows };
}
export function fromTable(
  t: Table,
  map: Record<string, number>,
  crs: string,
  header = 1,
) {
  const b = batch();
  t.rows.forEach((row, i) => {
    const get = (k: string) => (row[map[k]] || "").trim();
    try {
      const angle = (axis: string) => {
        const suffix = get(axis + "_dir").toUpperCase();
        if (
          suffix &&
          !(axis === "lat" ? /^(N|S|С|Ю)$/ : /^(E|W|В|З)$/).test(suffix)
        )
          return NaN;
        const parts = ["deg", "min", "sec"].map((k) =>
          get(axis + "_" + k).replace(",", "."),
        );
        if (!parts[0] || !parts.every((s) => !s || Number.isFinite(Number(s))))
          return NaN;
        return parseDegree(parts.map((s) => s || "0").join(" ") + suffix);
      };
      const a = get("latitude"),
        o = get("longitude");
      const decimal = (s: string) =>
        s.trim() ? Number(s.replace(/[\s\u00a0]/g, "").replace(",", ".")) : NaN;
      const parse = (s: string) =>
        Number.isFinite(decimal(s)) ? decimal(s) : parseDegree(s);
      let xy =
        crs !== "EPSG:4326"
          ? convert([decimal(o), decimal(a)], crs, "EPSG:4326")
          : a || o
            ? [parse(o), parse(a)]
            : [angle("lon"), angle("lat")];
      if (!valid(xy)) throw Error("Координаты вне диапазона");
      const sym = (catalog.aliases as Record<string, string>)[
        get("symbol").toLowerCase() || "circle"
      ];
      if (!sym) throw Error("Неизвестный знак " + get("symbol"));
      const opts: Partial<Point> = {
        category: get("category"),
        object_number: get("object_number"),
        description: get("description"),
        ...setShape(sym),
      };
      for (const [k, min, max] of [
        ["size", 4, 50],
        ["radius_m", 0, 1e7],
        ["opacity", 0, 100],
        ["stroke_width", 0, 10],
        ["zone_opacity", 0, 100],
        ["zone_border_width", 0, 10],
        ["red", 0, 255],
        ["green", 0, 255],
        ["blue", 0, 255],
      ] as const)
        if (get(k)) {
          const n = Number(get(k).replace(",", "."));
          if (!Number.isFinite(n) || n < min || n > max)
            throw Error("Недопустимое значение " + k);
          opts[k] = n;
        }
      for (const prefix of ["stroke", "zone", "zone_border"])
        for (const channel of ["red", "green", "blue"]) {
          const key = prefix + "_" + channel;
          if (!get(key)) continue;
          const n = Number(get(key));
          if (!Number.isInteger(n) || n < 0 || n > 255)
            throw Error("Недопустимое значение " + key);
          opts[key] = n;
        }
      if (opts.radius_m && get("radius_unit")) {
        const unit = get("radius_unit").toLowerCase();
        if (["км", "km"].includes(unit)) opts.radius_m *= 1000;
        else if (!["м", "m"].includes(unit))
          throw Error("Единицы радиуса · " + unit);
        if (opts.radius_m > 1e7) throw Error("Радиус вне диапазона");
      }
      if (get("color")) {
        if (!/^#[a-f0-9]{6}$/i.test(get("color")))
          throw Error("Цвет должен иметь формат #RRGGBB");
        Object.assign(opts, channels(get("color")));
      }
      for (const key of ["stroke_", "zone_", "zone_border_"]) {
        const c = get(key + "color");
        if (!c) continue;
        if (!/^#[a-f0-9]{6}$/i.test(c))
          throw Error("Цвет должен иметь формат #RRGGBB");
        Object.assign(opts, channels(c, key));
      }
      if (get("zone_border_style"))
        opts.zone_border_style = get("zone_border_style");
      const yes = (s: string) => /^(1|true|да|yes)$/i.test(s);
      opts.visible = !get("visible") || yes(get("visible"));
      opts.zone_enabled = get("zone_enabled")
        ? yes(get("zone_enabled"))
        : !!opts.radius_m;
      if (get("group")) opts.importGroup = get("group");
      b.points.push(point(xy, get("name") || "Точка " + (i + 1), opts));
    } catch (e) {
      if (b.errors.length < 100)
        b.errors.push(i + header + 1 + " · " + String(e));
    }
  });
  return b;
}
export function fromGeo(data: any) {
  const b = batch();
  function add(g: any, props: any = {}) {
    if (!g) return;
    const c = g.coordinates,
      name = String(
        props.name ||
          props.Name ||
          props.title ||
          "Объект " + (b.points.length + b.shapes.length + 1),
      );
    const extra: Record<string, any> = {};
    // Old drawing exports carry style fields directly. Newer files may use a nested object.
    const attrs = {
      ...props,
      ...(typeof props.geopoint === "object" ? props.geopoint : {}),
    };
    for (const k of ["description", "folder", "category", "object_number"])
      if (typeof attrs[k] === "string") extra[k] = attrs[k];
    if (!extra.description && typeof props.desc === "string")
      extra.description = props.desc;
    if (g.type === "Point" && attrs.tool !== "text" && attrs.kind !== "text") {
      const defaults = point([0, 0], "");
      for (const k of Object.keys(defaults))
        if (
          ![
            "name",
            "id",
            "group_id",
            "attachments",
            "latitude",
            "longitude",
          ].includes(k) &&
          typeof attrs[k] === typeof defaults[k]
        )
          extra[k] = attrs[k];
      if (lookup.has(attrs.marker_shape))
        extra.marker_shape = attrs.marker_shape;
    } else {
      if (g.type === "Point") extra.kind = "text";
      if (
        [
          "line",
          "route",
          "arrow",
          "free",
          "rectangle",
          "circle",
          "text",
          "polygon",
          "radius",
          "bearing",
        ].includes(attrs.tool)
      )
        extra.tool = attrs.tool;
      for (const k of [
        "visible",
        "locked",
        "hatch",
        "label",
        "metrics",
        "closed",
      ])
        if (typeof attrs[k] === "boolean") extra[k] = attrs[k];
      for (const k of ["opacity", "alpha", "font", "width"])
        if (Number.isFinite(attrs[k]) && attrs[k] >= 0 && attrs[k] <= 100)
          extra[k] = attrs[k];
      for (const k of ["color", "fill"])
        if (typeof attrs[k] === "string" && /^#[a-f0-9]{6}$/i.test(attrs[k]))
          extra[k] = attrs[k];
      if (["solid", "dot", "dash"].includes(attrs.dash))
        extra.dash = attrs.dash;
    }
    if (g.type === "GeometryCollection") {
      for (const item of g.geometries) add(item, props);
      return;
    }
    if (g.type.startsWith("Multi")) {
      for (const child of c)
        add({ type: g.type.slice(5), coordinates: child }, props);
      return;
    }
    if (g.type === "Point" && valid(c)) {
      if (extra.kind === "text")
        b.shapes.push(
          shape("text", [c.slice(0, 2)], {
            ...extra,
            id: uid(),
            name,
            coordinates: [c.slice(0, 2)],
          }),
        );
      else
        b.points.push(
          point(c, name, {
            description: String(props.description || ""),
            category: String(props.category || ""),
            object_number: String(props.object_number || ""),
            ...extra,
            id: uid(),
            longitude: c[0],
            latitude: c[1],
            group_id: null,
          }),
        );
    } else if (g.type === "LineString" || g.type === "Polygon") {
      const polygon = g.type === "Polygon",
        nodes = polygon ? c[0] : c;
      if (
        nodes.length < (polygon ? 3 : 2) ||
        !nodes.every(valid) ||
        (polygon && c.length > 1)
      ) {
        b.errors.push(name + " · сложная или неверная геометрия");
        return;
      }
      const { coordinates: _, id: __, ...style } = extra;
      b.shapes.push(
        shape(
          polygon ? "polygon" : "route",
          nodes.map((v: XY) => v.slice(0, 2)),
          { name, ...style },
        ),
      );
    } else b.errors.push(name + " · геометрия не поддерживается");
  }
  for (const f of data.features ?? [data])
    add(f.geometry || f, f.properties || {});
  return b;
}
export async function vector(path: string, files: string[]) {
  const buf = await read(path);
  const suffix = ext(path);
  if (suffix === "gpkg") {
    const { gpkg } = await import("./raster");
    return fromGeo({
      features: (await gpkg(buf)).flatMap((l) =>
        l.features.map((f) =>
          new GeoJSON().writeFeatureObject(f, {
            featureProjection: "EPSG:3857",
            dataProjection: "EPSG:4326",
          }),
        ),
      ),
    });
  }
  if (suffix === "shp" || suffix === "zip") {
    const shp = (await import("shpjs")).default;
    const parts: Record<string, ArrayBuffer> = { shp: buf };
    if (suffix === "shp")
      for (const p of files)
        if (["dbf", "prj", "cpg", "shx"].includes(ext(p)))
          parts[ext(p)] = await read(p);
    const result = await shp((suffix === "shp" ? parts : buf) as any);
    return fromGeo({
      features: [result].flat().flatMap((f: any) => f.features),
    });
  }
  if (suffix === "geojson" || suffix === "json")
    return fromGeo(JSON.parse(text(buf)));
  let xml = text(buf);
  if (suffix === "kmz") {
    const { unzipSync } = await import("fflate");
    const content = unzipSync(new Uint8Array(buf), {
      filter: (f) => /\.kml$/i.test(f.name) && f.originalSize < 50e6,
    });
    const bytes = Object.values(content)[0];
    if (!bytes) throw Error("Нет KML");
    xml = new TextDecoder().decode(bytes);
  }
  const fmt = suffix === "gpx" ? new GPX() : new KML({ extractStyles: false });
  return fromGeo(new GeoJSON().writeFeaturesObject(fmt.readFeatures(xml)));
}
export function geojson(objects: AnyObj[]) {
  return {
    type: "FeatureCollection",
    features: objects.map((o) => {
      const pt = isPoint(o);
      const geometry = pt
        ? { type: "Point", coordinates: coord(o) }
        : o.kind === "text"
          ? { type: "Point", coordinates: o.coordinates[0] }
          : o.kind === "polygon"
            ? { type: "Polygon", coordinates: [vertices(o)] }
            : { type: "LineString", coordinates: vertices(o) };
      const { attachments, id, coordinates, latitude, longitude, ...style } = o;
      return {
        type: "Feature",
        geometry,
        properties: {
          name: o.name,
          description: o.description || "",
          category: o.category || "",
          object_number: o.object_number || "",
          ...(!pt
            ? Object.fromEntries(
                [
                  "tool",
                  "folder",
                  "closed",
                  "color",
                  "width",
                  "dash",
                  "fill",
                  "alpha",
                  "hatch",
                  "font",
                  "label",
                  "metrics",
                  "opacity",
                ]
                  .filter((k) => o[k] != null)
                  .map((k) => [k, o[k]]),
              )
            : {}),
          geopoint: style,
        },
      };
    }),
  };
}
export const exportColumns: Record<string, string> = {
  name: "Название",
  latitude: "Широта",
  longitude: "Долгота",
  object_number: "Номер",
  description: "Описание",
  category: "Категория",
  marker_shape: "Форма",
  marker_size: "Размер, px",
  marker_fill_color: "Цвет",
  zone_radius_m: "Радиус, м",
  group: "Группа",
  visible: "Видимость",
  lat_dms: "Широта DMS",
  lon_dms: "Долгота DMS",
  x: "X",
  y: "Y",
  crs: "CRS",
  marker_stroke_color: "Обводка",
  marker_stroke_width: "Толщина обводки",
  marker_opacity_percent: "Видимость, %",
  zone_enabled: "Зона",
  zone_fill_color: "Заливка",
  zone_opacity_percent: "Заливка, %",
  zone_border_color: "Цвет границы",
  zone_border_width: "Толщина границы",
  zone_border_style: "Тип границы",
  internal_id: "ID",
};
export const defaults = Object.keys(exportColumns).slice(0, 10);
export async function exportData(
  objects: AnyObj[],
  kind: string,
  name: string,
  groups: Group[] = [],
  config: {
    columns?: string[];
    crs?: string;
    delimiter?: string;
    bom?: boolean;
    dd?: number;
    projected?: number;
    withFiles?: boolean;
    origin?: string;
  } = {},
) {
  if (!objects.length) throw Error("Нет объектов для экспорта");
  if (kind === "vertices" || kind === "verticesXlsx") {
    const columns = [
      "Название",
      "Тип",
      "Вершина",
      "Долгота",
      "Широта",
      "Длина, м",
      "Площадь, м²",
      "Описание",
    ];
    const rows: (string | number)[][] = [];
    for (const o of objects) {
      const result = isPoint(o) ? null : metrics(o);
      const coords = isPoint(o) ? [coord(o)] : o.coordinates;
      coords.forEach(([x, y], i) =>
        rows.push([
          o.name,
          isPoint(o) ? "point" : o.kind,
          i + 1,
          x,
          y,
          result?.length ?? "",
          result?.area ?? "",
          o.description || "",
        ]),
      );
    }
    if (kind === "vertices")
      return save(
        name + ".csv",
        "\uFEFF" +
          Papa.unparse(
            { fields: columns, data: rows },
            { delimiter: ";", escapeFormulae: /^\s*[=+@-]/ },
          ),
      );
    const Excel = (await import("exceljs")).default;
    const book = new Excel.Workbook(),
      sheet = book.addWorksheet("Объекты");
    sheet.addRows([columns, ...rows]);
    sheet.getRow(1).font = { bold: true };
    sheet.views = [{ state: "frozen", ySplit: 1 }];
    sheet.columns.forEach((c) => (c.width = 22));
    return save(name + ".xlsx", new Uint8Array(await book.xlsx.writeBuffer()));
  }
  const data = geojson(objects);
  if (["csv", "xlsx", "txt"].includes(kind)) {
    const fields = (config.columns || defaults).filter((k) =>
      Object.hasOwn(exportColumns, k),
    );
    if (!fields.length) throw Error("Выберите поля для экспорта");
    const crs = config.crs || "EPSG:4326";
    const rows = objects.filter(isPoint).map((p) => {
      const [x, y] = fields.some((f) => ["x", "y", "crs"].includes(f))
        ? convert(coord(p), "EPSG:4326", crs)
        : [];
      const row: Record<string, any> = {
        ...p,
        x,
        y,
        crs,
        lat_dms: dms(p.latitude, true),
        lon_dms: dms(p.longitude, false),
        group: groups.find((g) => g.id === p.group_id)?.name || "",
        visible: Number(p.visible),
        marker_shape: lookup.has(marker(p)) ? marker(p) : "circle",
        marker_size: p.size,
        marker_fill_color: rgb(p),
        marker_stroke_color: rgb(p, "stroke_"),
        marker_opacity_percent: p.opacity,
        marker_stroke_width: p.stroke_width,
        zone_enabled: Number(p.zone_enabled),
        zone_radius_m:
          p.zone_enabled || fields.includes("zone_enabled") ? p.radius_m : 0,
        zone_fill_color: rgb(p, "zone_"),
        zone_opacity_percent: p.zone_opacity,
        zone_border_color: rgb(p, "zone_border_"),
        internal_id: p.id,
      };
      for (const [keys, digits] of [
        [["latitude", "longitude"], config.dd],
        [["x", "y"], config.projected],
      ] as const) {
        if (digits === undefined) continue;
        if (!Number.isInteger(digits) || digits < 0 || digits > 14)
          throw Error("Точность должна быть от 0 до 14");
        for (const key of keys)
          if (typeof row[key] === "number")
            row[key] = +row[key].toFixed(digits);
      }
      return fields.map((f) => row[f] ?? "");
    });
    if (!rows.length) throw Error("Выберите точки для таблицы");
    if (kind === "xlsx") {
      const Excel = (await import("exceljs")).default;
      const wb = new Excel.Workbook();
      const sheet = wb.addWorksheet("Точки");
      sheet.addRows([fields, ...rows]);
      sheet.getRow(1).font = { bold: true };
      sheet.columns.forEach((c) => (c.width = 22));
      sheet.views = [{ state: "frozen", ySplit: 1 }];
      return save(name + ".xlsx", new Uint8Array(await wb.xlsx.writeBuffer()));
    }
    return save(
      name + "." + kind,
      (config.bom === false ? "" : "\uFEFF") +
        Papa.unparse(
          { fields, data: rows },
          {
            delimiter: config.delimiter || (kind === "txt" ? "\t" : ";"),
            escapeFormulae: true,
          },
        ),
    );
  }
  if (kind === "geojson")
    return save(name + ".geojson", JSON.stringify(data, null, 2));
  if (kind === "gpkg") {
    const { writePackage } = await import("./raster");
    return save(name + ".gpkg", await writePackage(data));
  }
  data.features.forEach((f) => {
    delete (f.properties as any).geopoint;
    if (kind === "gpx" && f.geometry.type === "Polygon")
      f.geometry = {
        type: "LineString",
        coordinates: f.geometry.coordinates[0] as XY[],
      };
  });
  if (kind === "shp") {
    const { zip } = await import("@mapbox/shp-write");
    return save(
      name + ".zip",
      new Uint8Array(
        (await zip(data as any, {
          outputType: "arraybuffer",
          compression: "DEFLATE",
        })) as any,
      ),
    );
  }
  const fmt = kind === "gpx" ? new GPX() : new KML({ writeStyles: false });
  const features = new GeoJSON().readFeatures(data);
  features.forEach((f) => {
    if (f.get("description")) f.set("desc", f.get("description"));
  });
  const files: Record<string, Uint8Array> = {};
  if (kind === "kmz" && config.withFiles) {
    let size = 0;
    for (const [i, o] of objects.entries()) {
      const links: string[] = [];
      for (const [j, path] of (o.attachments || []).entries()) {
        const key =
          "files/" +
          i +
          "/" +
          j +
          "/" +
          base(path).replace(/[^a-zA-Zа-яА-ЯёЁ0-9._-]/g, "_");
        const buffer = await read(path).catch(() => read(path, config.origin));
        size += buffer.byteLength;
        if (size > 256 * 1024 * 1024)
          throw Error("Вложения KMZ превышают 256 МБ");
        files[key] = new Uint8Array(buffer);
        links.push('<a href="' + key + '">' + base(key) + "</a>");
      }
      if (links.length) {
        const label = document.createElement("span");
        label.textContent = o.description || "";
        features[i].set(
          "description",
          [label.innerHTML, ...links].join("<br/>"),
        );
      }
    }
  }
  const xml = fmt.writeFeatures(features);
  if (kind === "kmz") {
    const { zipSync, strToU8 } = await import("fflate");
    return save(name + ".kmz", zipSync({ "doc.kml": strToU8(xml), ...files }));
  }
  return save(name + "." + kind, xml);
}
