import { tr, language } from "./language";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { Geodesic } from "geographiclib-geodesic";
import { register } from "ol/proj/proj4";
import proj4 from "proj4";
import { ensureCRS } from "./projections";
import catalog from "./markers.json";
export type XY = number[];
export type Point = {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  visible: boolean;
  locked: boolean;
  symbol: string;
  marker_shape?: string;
  red: number;
  green: number;
  blue: number;
  stroke_red: number;
  stroke_green: number;
  stroke_blue: number;
  stroke_width: number;
  size: number;
  opacity: number;
  group_id: string | null;
  object_number: string;
  category: string;
  description: string;
  attachments: string[];
  zone_enabled: boolean;
  radius_m: number;
  zone_red: number;
  zone_green: number;
  zone_blue: number;
  zone_opacity: number;
  zone_border_red: number;
  zone_border_green: number;
  zone_border_blue: number;
  zone_border_width: number;
  zone_border_style: string;
  [k: string]: any;
};
export type Shape = {
  id: string;
  name: string;
  kind: string;
  tool: string;
  coordinates: XY[];
  closed?: boolean;
  locked?: boolean;
  visible: boolean;
  [k: string]: any;
};
export type AnyObj = Point | Shape;
export type Group = {
  id: string;
  name: string;
  description: string;
  visible: boolean;
};
export type Overlay = {
  path: string;
  opacity: number;
  visible: boolean;
  affine?: number[];
  crs?: string;
  [k: string]: any;
};
export type Project = {
  format: string;
  version: number;
  map: {
    map_id: string;
    name: string;
    source_type: string;
    provider_id?: string;
    relative_path?: string;
    annotations: Shape[];
    raster_overlays: Overlay[];
    bookmarks: any[];
    drawing_folders: string[];
    [k: string]: any;
  };
  points: Point[];
  groups: Group[];
  layers: Record<string, boolean>;
  [k: string]: any;
};
export const uid = () => crypto.randomUUID();
export const geod = Geodesic.WGS84;
export const isPoint = (p: AnyObj): p is Point => "latitude" in p;
export const coord = (p: Point) => [p.longitude, p.latitude];
export const marker = (p: Point) =>
  p.marker_shape && lookup.has(p.marker_shape) ? p.marker_shape : p.symbol;
export const symbols = catalog.entries;
export const folders = catalog.groups;
export const lookup = new Map(symbols.map((s) => [s.id, s]));
export function setShape(s: string) {
  return s.startsWith("png:") || ["circle", "square", "triangle"].includes(s)
    ? { symbol: s, marker_shape: undefined }
    : { symbol: "circle", marker_shape: s };
}
export const point = (
  xy: XY,
  name: string,
  opts: Partial<Point> = {},
): Point => ({
  id: uid(),
  name,
  longitude: xy[0],
  latitude: xy[1],
  source_crs: "OGC:CRS84",
  visible: true,
  locked: false,
  symbol: "circle",
  red: 216,
  green: 61,
  blue: 65,
  size: 16,
  opacity: 100,
  stroke_red: 255,
  stroke_green: 255,
  stroke_blue: 255,
  stroke_width: 1.5,
  zone_enabled: false,
  radius_m: 100,
  zone_red: 99,
  zone_green: 92,
  zone_blue: 220,
  zone_opacity: 18,
  zone_border_red: 79,
  zone_border_green: 72,
  zone_border_blue: 198,
  zone_border_width: 1,
  zone_border_style: "solid",
  object_number: "",
  description: "",
  category: "",
  attachments: [],
  group_id: null,
  ...opts,
});
export const tools: Record<string, string> = {
  pan: "Обзор",
  add: "Добавить точку",
  quick: "Быстрые точки",
  select: "Рамка",
  lasso: "Лассо",
  line: "Линия",
  route: "Маршрут",
  polygon: "Полигон",
  rectangle: "Прямоугольник",
  circle: "Окружность",
  arrow: "Стрелка",
  text: "Текст",
  free: "От руки",
  distance: "Расстояние",
  area: "Площадь",
  bearing: "По азимуту",
  radius: "По радиусу",
};
export function shape(
  tool: string,
  xy: XY[],
  opts: Partial<Shape> = {},
): Shape {
  const kind =
    tool === "text"
      ? "text"
      : ["polygon", "rectangle", "circle", "area", "radius"].includes(tool)
        ? "polygon"
        : "line";
  const closed = xy.length > 2 && equal(xy[0], xy.at(-1)!);
  return {
    kind,
    tool,
    id: uid(),
    name: tr(tools[tool] || tool),
    visible: true,
    locked: false,
    closed: kind === "polygon" || closed,
    coordinates: closed ? xy.slice(0, -1) : xy,
    color: "#514ac7",
    fill: "#7972df",
    alpha: 19,
    opacity: 100,
    width: 3,
    label: true,
    font: 13,
    dash: "solid",
    ...opts,
  };
}
export const equal = (a: XY, b: XY) =>
  Math.abs(a[0] - b[0]) < 1e-10 && Math.abs(a[1] - b[1]) < 1e-10;
export const valid = (xy: XY) =>
  Number.isFinite(xy[0]) &&
  Number.isFinite(xy[1]) &&
  Math.abs(xy[0]) <= 180 &&
  Math.abs(xy[1]) <= 90;
export const ring = (s: Shape) => !!s.closed || s.kind === "polygon";
export function vertices(s: Shape) {
  let v = s.coordinates;
  return ring(s) && v.length && !equal(v[0], v.at(-1)!) ? [...v, v[0]] : v;
}
export function blank(provider = "osm_standard"): Project {
  return {
    format: "GeoPoint Mapper Project",
    version: 1,
    map: {
      map_id: provider,
      source_type: "online_xyz",
      name: "OpenStreetMap",
      crs: "EPSG:3857",
      provider_id: provider,
      annotations: [],
      drawing_folders: [],
      raster_overlays: [],
      bookmarks: [],
    },
    points: [],
    groups: [],
    layers: {},
  };
}
export function parseProject(data: string): Project {
  const raw = JSON.parse(data.replace(/^\uFEFF/, ""));
  if (raw && raw.points === undefined) raw.points = [];
  if (
    !["GeoPoint Mapper Project", "RME-Mapper Project"].includes(raw.format) ||
    Number(raw.version) !== 1 ||
    !Array.isArray(raw.points)
  )
    throw Error("Формат проекта не поддерживается");
  const m = raw.map || {};
  const arrays = [
    raw.points,
    raw.groups,
    m.annotations,
    m.bookmarks,
    m.raster_overlays,
    m.drawing_folders,
  ];
  if (
    arrays.some((a) => a != null && !Array.isArray(a)) ||
    typeof m !== "object" ||
    Array.isArray(m) ||
    (m.relative_path != null && typeof m.relative_path !== "string") ||
    raw.points.some(
      (p: any) =>
        !p ||
        typeof p !== "object" ||
        (p.name != null && typeof p.name !== "string") ||
        (p.symbol != null && typeof p.symbol !== "string") ||
        (p.marker_shape != null && typeof p.marker_shape !== "string") ||
        (p.attachments && !Array.isArray(p.attachments)),
    ) ||
    m.raster_overlays?.some((l: any) => !l || typeof l.path !== "string") ||
    m.annotations?.some(
      (s: any) =>
        !s ||
        !["line", "polygon", "text"].includes(s.kind) ||
        !Array.isArray(s.coordinates) ||
        s.coordinates.length <
          (s.kind === "polygon" ? 3 : s.kind === "text" ? 1 : 2),
    ) ||
    raw.groups?.some((g: any) => !g || typeof g.name !== "string")
  )
    throw Error("Неверные данные проекта. Открытие отменено без изменений.");
  // Match the defaults used by the 1.x reader, without mutating its source file.
  const groups = new Set<string>();
  const normalized = (raw.groups || []).map((g: Group) => {
    const id = g.id && !groups.has(String(g.id)) ? String(g.id) : uid();
    groups.add(id);
    return {
      ...g,
      id,
      visible: g.visible !== false,
      description: g.description || "",
    };
  });
  const number = (x: unknown) =>
    typeof x === "string" && x.trim() ? Number(x) : x;
  const path =
    m.relative_path || (typeof m.path === "string" ? m.path : undefined);
  const doc: Project = {
    ...raw,
    layers: raw.layers ?? {},
    groups: normalized,
    map: {
      ...m,
      ...(path ? { relative_path: path } : {}),
      ...(m.source_type
        ? {}
        : {
            source_type:
              path || m.map_id === "mari_el" ? "geopackage" : "online_xyz",
            provider_id: m.provider_id || "none",
          }),
      annotations: (m.annotations ?? []).map((s: Shape) => ({
        ...s,
        id: s.id || uid(),
        visible: s.visible !== false,
        name: s.name ?? tr(tools[s.tool] || s.kind),
      })),
      bookmarks: m.bookmarks ?? [],
      drawing_folders: m.drawing_folders ?? [],
      raster_overlays: m.raster_overlays ?? [],
    },
    points: raw.points.map((p: Point) => {
      const group = String(p.group_id ?? "").trim();
      const data = {
        ...p,
        id: p.id == null ? uid() : String(p.id),
        name: p.name ?? "",
        longitude: number(p.longitude),
        latitude: number(p.latitude),
        group_id: groups.has(group) ? group : null,
        visible: p.visible !== false,
        attachments: p.attachments ?? [],
        opacity: p.opacity ?? p.marker_opacity ?? 100,
        size: p.size ?? 12,
        radius_m: p.radius_m ?? 0,
        red: p.red ?? 220,
        green: p.green ?? 30,
        blue: p.blue ?? 30,
        stroke_red: p.stroke_red ?? 0,
        stroke_green: p.stroke_green ?? 0,
        stroke_blue: p.stroke_blue ?? 0,
        stroke_width: p.stroke_width ?? 1,
        zone_red: p.zone_red ?? 220,
        zone_green: p.zone_green ?? 30,
        zone_blue: p.zone_blue ?? 30,
        zone_opacity: p.zone_opacity ?? 30,
        zone_border_red: p.zone_border_red ?? p.zone_red ?? 220,
        zone_border_green: p.zone_border_green ?? p.zone_green ?? 30,
        zone_border_blue: p.zone_border_blue ?? p.zone_blue ?? 30,
      } as Point;
      if (!data.attachments.every((v) => typeof v === "string"))
        throw Error("Некорректный путь к вложению");
      return point(coord(data), data.name, data);
    }),
  };
  const keys = new Set();
  if (doc.points.length > 100000)
    throw Error("Превышено ограничение в 100 000 точек");
  for (const x of [...doc.points, ...doc.map.annotations]) {
    if (
      !x.id ||
      keys.has(x.id) ||
      !(isPoint(x)
        ? valid(coord(x))
        : Array.isArray(x.coordinates) &&
          x.coordinates.length &&
          x.coordinates.every(valid))
    )
      throw Error(
        "Некорректный объект «" +
          x.name +
          "». Открытие отменено без изменений.",
      );
    keys.add(x.id);
  }
  return doc;
}
export const rgb = (p: Record<string, any>, k = "") =>
  "#" +
  ["red", "green", "blue"]
    .map((c) => (p[k + c] ?? 0).toString(16).padStart(2, "0"))
    .join("");
export const channels = (s: string, k = "") =>
  Object.fromEntries(
    ["red", "green", "blue"].map((c, i) => [
      k + c,
      parseInt(s.substring(1 + i * 2, 3 + i * 2), 16),
    ]),
  );
export const fmt = (n: number, d = 2) =>
  n.toLocaleString(language() === "en" ? "en-US" : "ru-RU", {
    maximumFractionDigits: d,
  });
export const dist = (n: number, unit = "auto") =>
  unit === "km" || (unit === "auto" && n >= 1000)
    ? fmt(n / 1000, 3) + tr(" км")
    : fmt(n) + tr(" м");
export const area = (n: number) =>
  n >= 1e6
    ? fmt(n / 1e6, 3) + tr(" км²")
    : n >= 10000
      ? fmt(n / 10000, 3) + tr(" га")
      : fmt(n) + tr(" м²");
export function leg(a: XY, b: XY) {
  const l = geod.Inverse(a[1], a[0], b[1], b[0]);
  return [l.s12!, (l.azi1! + 360) % 360];
}
export function destination(xy: XY, bearing: number, distance: number) {
  const r = geod.Direct(xy[1], xy[0], bearing, distance);
  return [r.lon2!, r.lat2!];
}
export function circle(c: XY, r: number) {
  return Array.from({ length: 120 }, (_, i) => destination(c, i * 3, r));
}
export type Report = {
  area: number;
  length: number;
  legs: XY[];
  samples: XY[];
};
export function metrics(s: Shape, step?: number): Report {
  const nodes = vertices(s),
    legs = nodes.slice(1).map((b, i) => leg(nodes[i], b));
  const poly = geod.Polygon(false);
  if (s.kind === "polygon")
    s.coordinates.forEach(([x, y]) => poly.AddPoint(y, x));
  const length = legs.reduce((acc, [d]) => acc + d, 0);
  const samples: XY[] = [];
  if (step !== undefined) {
    if (!Number.isFinite(step) || step <= 0 || length / step >= 100000)
      throw Error("Увеличьте шаг");
    let t = 0;
    legs.forEach(([d, az], i) => {
      while (t < d - 1e-7) {
        samples.push(destination(nodes[i], az, t));
        t += step;
      }
      t -= d;
    });
    if (!ring(s) && Math.abs(t) < 1e-7) samples.push(nodes.at(-1)!);
  }
  return {
    length,
    area: s.kind === "polygon" ? Math.abs(poly.Compute(false, true).area!) : 0,
    legs,
    samples,
  };
}
export const survey = (s: Shape, step?: number) =>
  isTauri()
    ? invoke<Report>("survey", {
        points: s.coordinates,
        closed: ring(s),
        polygon: s.kind === "polygon",
        step: step ?? null,
      })
    : Promise.resolve(metrics(s, step));
export const summary = (r: Report, unit = "auto") =>
  [r.area ? area(r.area) : "", dist(r.length, unit)]
    .filter(Boolean)
    .join(" · ");
export async function duplicates(points: Point[], distance: number) {
  if (isTauri())
    return invoke<number[][]>("nearby", {
      points: points.map(coord),
      distance,
    });
  const rows: number[][] = [];
  for (let i = 0; i < points.length; i++)
    for (let j = 0; j < i; j++) {
      const d = leg(coord(points[i]), coord(points[j]))[0];
      if (d <= distance) rows.push([j, i, d]);
      if (rows.length >= 1000) return rows;
    }
  return rows;
}
export function transform(s: Shape, angle: number, scale: number) {
  const center = [0, 1].map(
    (i) =>
      s.coordinates.reduce((sum, v) => sum + v[i], 0) / s.coordinates.length,
  );
  return {
    ...s,
    coordinates: s.coordinates.map((v) => {
      const [d, a] = leg(center, v);
      return destination(center, a + angle, d * scale);
    }),
  };
}
proj4.defs("OGC:CRS84", proj4.defs("EPSG:4326"));
for (let i = 1; i <= 60; i++)
  for (const n of [32600, 32700])
    proj4.defs(
      "EPSG:" + (i + n),
      "+proj=utm +zone=" +
        i +
        (n === 32700 ? " +south" : "") +
        " +datum=WGS84 +units=m +no_defs",
    );
for (let i = 2; i <= 32; i++)
  proj4.defs(
    "EPSG:" + (28400 + i),
    "+proj=tmerc +lat_0=0 +lon_0=" +
      (6 * i - 3) +
      " +k=1 +x_0=" +
      (1e6 * i + 500000) +
      " +y_0=0 +ellps=krass +towgs84=23.92,-141.27,-80.9,0,0.35,0.82,-0.12 +units=m +no_defs",
  );
register(proj4);
export function convert(xy: XY, src = "EPSG:4326", dest = "EPSG:3857") {
  const result = proj4(ensureCRS(src), ensureCRS(dest), xy.slice(0, 2));
  if (!result.every(Number.isFinite))
    throw Error("Не удалось преобразовать координаты");
  return result;
}
export function dms(v: number, lat: boolean) {
  let n = Math.round(Math.abs(v) * 360000);
  return (
    Math.floor(n / 360000) +
    "° " +
    Math.floor((n % 360000) / 6000) +
    "′ " +
    ((n % 6000) / 100).toFixed(2) +
    "″ " +
    (lat ? (v < 0 ? "S" : "N") : v < 0 ? "W" : "E")
  );
}
export function coords(xy: XY, format = "DD") {
  try {
    return format === "DMS"
      ? dms(xy[1], true) + "  " + dms(xy[0], false)
      : format === "DD"
        ? xy[1].toFixed(6) + ", " + xy[0].toFixed(6)
        : convert(xy, "EPSG:4326", format)
            .map((v) => v.toFixed(format === "EPSG:4326" ? 6 : 2))
            .join("  ");
  } catch {
    return "—";
  }
}
export function parseDegree(s: string) {
  const nums = s
    .trim()
    .replace(",", ".")
    .match(/[-+]?\d*\.?\d+/g)
    ?.map(Number);
  if (!nums || nums.length > 3 || nums.slice(1).some((n) => n < 0 || n >= 60))
    return NaN;
  return (
    (Math.abs(nums[0]) + (nums[1] || 0) / 60 + (nums[2] || 0) / 3600) *
    (/[-SWЮЗ]/i.test(s) ? -1 : 1)
  );
}
export function parseCoords(input: string, format = "DD"): XY {
  let s = input.trim().replace(/(\d),(\d+)\s*;\s*(\d+),(\d+)/, "$1.$2;$3.$4");
  const m = s.match(/^(.+?[NSСЮ])\s*[,;\s]*([^,;]+[EWВЗ])$/i);
  const vals = m
    ? m.slice(1)
    : s.includes(";")
      ? s.split(";")
      : s.includes(",")
        ? s.split(",")
        : s.split(/\s+/);
  if (vals.length !== 2) return [];
  const [lat, lon] = vals.map(parseDegree);
  try {
    return format !== "DD" && format !== "DMS"
      ? convert([lat, lon], format, "EPSG:4326")
      : [lon, lat];
  } catch {
    return [];
  }
}
export const settingsDefault = {
  theme: "light",
  toolbar: ["pan", "add", "distance", "area"],
  bindings: {} as Record<string, string>,
  brightness: 100,
  saturation: 100,
  contrast: 100,
  updateCheck: false,
  labels: true,
  selectedLabels: false,
  zones: true,
  points: true,
  grid: false,
  snap: true,
  units: "auto",
  format: "DD",
  defaultSymbol: "circle",
  defaultZone: false,
  defaultRadius: 100,
  navigator: true,
  showTools: true,
  statusBar: true,
  properties: false,
  autoProperties: false,
  pointsBottom: true,
  color: "#dc403d",
  size: 18,
  quick: "Точка",
  start: 1,
  autosave: true,
  restoreLast: false,
  timeout: 15,
  provider: "osm_standard",
  xyz: "",
  sources: [] as { id: string; name: string; url: string; credit: string }[],
  tokens: {} as Record<string, string>,
  key: "",
  cacheMB: 256,
  offline: false,
  markerLabel: "name",
  lang: "ru",
  scale: true,
  overview: false,
};
export type Prefs = typeof settingsDefault;
export const providers: Record<string, string> = {
  osm_standard: "OpenStreetMap",
  mapbox_satellite: "Mapbox Satellite",
  mapbox_hybrid: "Mapbox Hybrid",
  custom: "Своя подложка",
  none: "Без подложки",
};
export function attribution(provider: string | undefined, p: Prefs) {
  if (!provider || provider === "none") return "";
  if (provider === "osm_standard") return "© OpenStreetMap contributors";
  if (provider.startsWith("mapbox"))
    return "© Mapbox · © OpenStreetMap · © Maxar";
  const source = p.sources.find((s) => s.id === provider);
  return source?.credit || source?.name || "";
}
export const tokenPattern = /\{(?:key|api_?key|token|access_token)\}/gi;
export function validateTemplate(value: string) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password) return false;
    for (const [k, v] of u.searchParams)
      if (
        /^(?:access_token|token|api_?key|key|auth|secret|signature)$/i.test(
          k,
        ) &&
        v &&
        !/^\{(?:key|api_?key|token|access_token)\}$/i.test(v)
      )
        return false;
    return (
      value.includes("{bbox}") ||
      ["{x}", "{y}", "{z}"].every((s) => value.includes(s))
    );
  } catch {
    return false;
  }
}
export function tileURL(provider: string, prefs: Prefs) {
  const source = prefs.sources.find((s) => s.id === provider);
  if (source) {
    return source.url.replace(tokenPattern, () => {
      const token = prefs.tokens[provider];
      if (!token) throw Error("Укажите ключ источника в настройках");
      return encodeURIComponent(token);
    });
  }
  if (provider === "custom") return prefs.xyz;
  if (provider === "mapbox_satellite")
    return (
      "https://api.mapbox.com/v4/mapbox.satellite/{z}/{x}/{y}.jpg?access_token=" +
      encodeURIComponent(prefs.key)
    );
  if (provider === "mapbox_hybrid")
    return (
      "https://api.mapbox.com/styles/v1/mapbox/satellite-streets-v12/tiles/256/{z}/{x}/{y}?access_token=" +
      encodeURIComponent(prefs.key)
    );
  if (provider !== "osm_standard")
    throw Error("Источник карты не найден · " + provider);
  return "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
}
