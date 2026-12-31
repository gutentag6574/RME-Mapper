import Collection from "ol/Collection";
import { OverviewMap } from "ol/control";
import { boundingExtent, createEmpty, extend, isEmpty } from "ol/extent";
import Feature from "ol/Feature";
import { LineString, Point as Pin, Polygon } from "ol/geom";
import { defaults, DragBox, Draw, Modify, Translate } from "ol/interaction";
import { Graticule, Tile as TileLayer, Vector as VectorLayer } from "ol/layer";
import BaseLayer from "ol/layer/Base";
import MapView from "ol/Map";
import "ol/ol.css";
import { fromLonLat, getPointResolution, toLonLat } from "ol/proj";
import { Vector as VectorSource } from "ol/source";
import {
  Circle as Dot,
  Fill,
  Icon,
  RegularShape,
  Stroke,
  Style,
  Text,
} from "ol/style";
import View from "ol/View";
import {
  circle,
  coord,
  destination,
  dist,
  equal,
  fmt,
  isPoint,
  leg,
  lookup,
  marker,
  metrics,
  rgb,
  ring,
  shape,
  summary,
  tileURL,
  vertices,
  type AnyObj,
  type Point,
  type Prefs,
  type Project,
  type Shape,
  type XY,
} from "./domain";
import { ext, read, legacyMap } from "./files";
import { decodeImage, gpkg, imageLayer, mbtiles, type Raster } from "./raster";
import { tiles } from "./tiles";

const project = (c: XY) => fromLonLat(c);
const unproject = (c: XY) => toLonLat(c);
const stroked = (color: string, width = 2, lineDash?: number[]) =>
  new Stroke({ color, width, lineDash });
const fill = (color: string) => new Fill({ color });
const alpha = (color: string, value: number) =>
  color +
  Math.max(0, Math.min(255, Math.round(value * 2.55)))
    .toString(16)
    .padStart(2, "0");
const dash: Record<string, number[]> = {
  dash: [9, 5],
  dot: [2, 4],
  dashdot: [8, 3, 2, 3],
};
const dot = (r: number, c: string, b = "#fff") =>
  new Dot({ radius: r, fill: fill(c), stroke: stroked(b, 2) });
function label(text: string, size = 12, offset = -18, color = "#202541") {
  return new Text({
    text,
    font: "600 " + size + 'px "Segoe UI",sans-serif',
    offsetY: offset,
    fill: fill(color),
    stroke: stroked("#ffffffee", 3.5),
    overflow: true,
  });
}
const iconCache = new Map<string, Icon>();
export function icon(p: Point) {
  const key = marker(p),
    user = key.startsWith("png:"),
    path = lookup.get(key)?.path || lookup.get("circle")!.path;
  const w = p.size || 16,
    thick = user ? 0 : (p.stroke_width * 96) / w,
    side = 98 + thick;
  const hash = [key, rgb(p), rgb(p, "stroke_"), w, thick, p.opacity].join("|");
  if (iconCache.has(hash)) return iconCache.get(hash)!;
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="' +
    [-side / 2, -side / 2, side, side].join(" ") +
    '"><path stroke-linejoin="round" fill-rule="evenodd" paint-order="stroke fill" stroke-width="' +
    thick +
    '" stroke="' +
    rgb(p, "stroke_") +
    '" fill="' +
    rgb(p) +
    '" d="' +
    path +
    '"/></svg>';
  const src = user
    ? "data:image/png;base64," + key.slice(4)
    : "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  const result = new Icon({
    src,
    width: user ? w : (w * side) / 96,
    opacity: p.opacity / 100,
    declutterMode: "none",
  });
  if (iconCache.size > 512) iconCache.clear();
  iconCache.set(hash, result);
  return result;
}
function lineStyle(s: Shape, selected: boolean, labels: boolean, unit: string) {
  const color = s.color || "#514ac7",
    style: Style[] = [];
  if (selected)
    style.push(
      new Style({ stroke: stroked("#a4baff", Number(s.width || 3) + 5) }),
    );
  const stroke = stroked(
    alpha(color, s.opacity ?? 100),
    s.width ?? 3,
    dash[s.dash],
  );
  let bg: Fill | undefined =
    s.kind === "polygon"
      ? fill(
          alpha(s.fill || color, ((s.alpha ?? 20) * (s.opacity ?? 100)) / 100),
        )
      : undefined;
  if (bg && s.hatch) {
    const c = document.createElement("canvas");
    c.width = c.height = 9;
    const ctx = c.getContext("2d")!;
    ctx.strokeStyle = s.fill || color;
    ctx.moveTo(0, 9);
    ctx.lineTo(9, 0);
    ctx.stroke();
    bg = new Fill({ color: ctx.createPattern(c, "repeat") });
  }
  const caption = [
    s.kind === "text" || (labels && s.label !== false) ? s.name : "",
    s.metrics ? summary(metrics(s), unit) : "",
  ]
    .filter(Boolean)
    .join("\n");
  style.push(
    new Style({
      stroke,
      fill: bg,
      text: caption
        ? label(
            caption,
            s.font || 12,
            s.kind === "line" ? -10 : 0,
            s.kind === "text" ? color : undefined,
          )
        : undefined,
    }),
  );
  if (s.tool === "arrow" && s.coordinates.length >= 2) {
    const [a, b] = s.coordinates.slice(-2).map(project);
    style.push(
      new Style({
        geometry: new Pin(b),
        image: new RegularShape({
          radius: 11,
          points: 3,
          angle: Math.atan2(b[0] - a[0], b[1] - a[1]),
          fill: fill(color),
        }),
      }),
    );
  }
  if (selected)
    for (const v of s.coordinates)
      style.push(
        new Style({
          geometry: new Pin(project(v)),
          image: dot(4, "#fff", "#514ac7"),
        }),
      );
  return style;
}
export interface Events {
  select(ids: string[]): void;
  edit(id: string): void;
  add(xy: XY, quick: boolean): void;
  draw(s: Shape): void;
  move(items: AnyObj[]): void;
  menu(xy: XY, pixel: XY, id?: string): void;
  status(xy: XY, scale: number, zoom: number): void;
  error(e: unknown): void;
  progress(text: string): void;
  layerNames(names: string[]): void;
  mode(tool: string): void;
}
export class Atlas {
  map: MapView;
  objects = new VectorSource();
  zones = new VectorSource();
  sketch = new VectorSource();
  points = new VectorLayer({
    source: this.objects,
    zIndex: 15,
    declutter: true,
    renderBuffer: 160,
  });
  base = new TileLayer({ zIndex: 0, className: "ol-layer basemap" });
  grid = new Graticule({
    showLabels: true,
    wrapX: false,
    strokeStyle: stroked("#36477150", 1, [4, 5]),
    zIndex: 9,
  });
  overview = new OverviewMap({
    collapsed: false,
    collapsible: false,
    layers: [],
  });
  local: BaseLayer[] = [];
  images: BaseLayer[] = [];
  edits = new Collection<Feature>();
  moves = new Collection<Feature>();
  modify = new Modify({ features: this.edits, pixelTolerance: 8 });
  drag = new Translate({ features: this.moves, hitTolerance: 6 });
  box = new DragBox({
    condition: (e) => this.tool === "select" || e.originalEvent.shiftKey,
  });
  free: Draw | null = null;
  private gesture: { restore: () => void; cancelled: boolean } | undefined;
  private begin(features: Feature[]) {
    const originals = features.map(
      (f) => [f, f.getGeometry()?.clone()] as const,
    );
    this.gesture = {
      cancelled: false,
      restore: () => {
        for (const [f, g] of originals) if (g) f.setGeometry(g.clone());
      },
    };
  }
  cancelGesture() {
    if (!this.gesture) return false;
    this.gesture.cancelled = true;
    this.gesture.restore();
    return true;
  }
  doc!: Project;
  prefs!: Prefs;
  tool = "pan";
  path: XY[] = [];
  ids: string[] = [];
  title: HTMLElement;
  hint: HTMLElement;
  measure?: Shape;
  center: XY = [47.9, 56.55];
  compare = 100;
  closeDb?: () => void;
  bounds: number[] = createEmpty();
  overlayCache = new Map<string, Raster>();
  generation = 0;
  baseGeneration = 0;
  statusPosition?: XY;
  sourceFile = "";
  labelIds?: Set<string>;
  constructor(
    el: HTMLElement,
    public events: Events,
    pixelRatio?: number,
  ) {
    const view = new View({
      center: project(this.center),
      zoom: 10,
      maxZoom: 23,
      minZoom: 2,
      enableRotation: false,
    });
    this.map = new MapView({
      target: el,
      pixelRatio,
      view,
      controls: [],
      layers: [
        this.base,
        this.grid,
        new VectorLayer({ source: this.zones, zIndex: 12 }),
        this.points,
        new VectorLayer({ source: this.sketch, zIndex: 20 }),
      ],
      interactions: defaults({
        doubleClickZoom: false,
        shiftDragZoom: false,
        altShiftDragRotate: false,
        pinchRotate: false,
      }),
    });
    this.title = document.createElement("div");
    this.title.className = "tip";
    this.hint = this.title.cloneNode() as HTMLElement;
    el.append(this.title, this.hint);
    this.map.addInteraction(this.box);
    this.map.addInteraction(this.drag);
    this.map.addInteraction(this.modify);
    this.box.on("boxend", () => {
      const box = this.box.getGeometry().getExtent();
      this.events.select(
        this.objects.getFeaturesInExtent(box).map((f) => String(f.getId())),
      );
      this.events.mode("pan");
    });
    this.drag.on("translatestart", (e) => this.begin(e.features.getArray()));
    this.modify.on("modifystart", (e) => this.begin(e.features.getArray()));
    this.drag.on("translateend", (e) => this.moved(e.features.getArray()));
    this.modify.on("modifyend", (e) => this.moved(e.features.getArray()));
    this.map.getViewport()!.addEventListener(
      "pointerdown",
      (originalEvent) => {
        const e = {
          originalEvent,
          pixel: this.map.getEventPixel(originalEvent),
        };
        if (
          this.tool !== "pan" ||
          e.originalEvent.button !== 0 ||
          e.originalEvent.shiftKey ||
          e.originalEvent.ctrlKey
        )
          return;
        const id = this.hit(e.pixel);
        if (!id || this.ids.includes(id)) return;
        const obj = this.objects.getFeatureById(id)?.get("obj");
        if (obj && isPoint(obj)) {
          this.setSelected([id]);
          this.events.select([id]);
        }
      },
      true,
    );
    this.map.on("pointermove", (e) => {
      const xy = unproject(e.coordinate);
      this.statusPosition = xy;
      this.report();
      if (this.path.length) this.preview(this.snap(e.pixel));
      else
        this.map.getViewport()!.style.cursor =
          this.tool !== "pan"
            ? "crosshair"
            : this.hit(e.pixel)
              ? "pointer"
              : "grab";
    });
    this.map.on("moveend", () => {
      this.report();
      this.reposition();
    });
    this.map.on("postrender", () => this.reposition());
    this.map.on("click", (e) => {
      if ((e.originalEvent as PointerEvent).button !== 0) return;
      const id = this.hit(e.pixel),
        xy = unproject(e.coordinate);
      if (this.tool === "pan") {
        if (e.originalEvent.ctrlKey && id)
          this.events.select(
            this.ids.includes(id)
              ? this.ids.filter((a) => a !== id)
              : [...this.ids, id],
          );
        else if (!id || this.ids.length < 2 || !this.ids.includes(id))
          this.events.select(id ? [id] : []);
        return;
      }
      if (
        this.tool === "select" ||
        this.tool === "free" ||
        this.tool === "lasso"
      )
        return;
      if (["add", "quick"].includes(this.tool)) {
        this.events.add(xy, this.tool === "quick");
        return;
      }
      if (this.tool === "text") {
        this.events.draw(shape("text", [xy]));
        return;
      }
      if (this.path.length >= 3 && this.near(this.path[0], e.pixel)) {
        this.finish(true);
        return;
      }
      if (this.measure) this.reset();
      const clicked = this.snap(e.pixel);
      if (this.path.length && this.near(this.path.at(-1)!, e.pixel, 4)) return;
      this.path.push(clicked);
      if (
        this.path.length === 2 &&
        ["rectangle", "circle", "arrow"].includes(this.tool)
      )
        this.finish();
      else this.preview();
    });
    this.map.on("dblclick", (e) => {
      e.preventDefault();
      if (this.tool === "pan") {
        const id = this.hit(e.pixel);
        if (id) this.events.edit(id);
        else this.zoom(1);
      } else if (this.path.length >= 2) this.finish();
    });
    this.map.getViewport()!.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      if (this.path.length) {
        if (this.path.length < 2) this.reset();
        else this.finish();
        return;
      }
      const pixel = this.map.getEventPixel(e),
        id = this.hit(pixel);
      this.events.menu(
        unproject(this.map.getCoordinateFromPixel(pixel)),
        [e.clientX, e.clientY],
        id,
      );
    });
  }
  report() {
    const v = this.map.getView(),
      at = v.getCenter()!;
    this.events.status(
      this.statusPosition || unproject(at),
      getPointResolution(v.getProjection(), v.getResolution()!, at),
      v.getZoom()!,
    );
  }
  hit(pixel: XY) {
    return this.map.forEachFeatureAtPixel(pixel, (f) => String(f.getId()), {
      layerFilter: (l) => l === this.points,
      hitTolerance: 6,
    });
  }
  near(xy: XY, pixel: XY, tol = 12) {
    const q = this.map.getPixelFromCoordinate(project(xy));
    return !!q && Math.hypot(pixel[0] - q[0], pixel[1] - q[1]) < tol;
  }
  snap(pixel: XY) {
    const xy = unproject(this.map.getCoordinateFromPixel(pixel));
    if (!this.prefs.snap) return xy;
    const id = this.hit(pixel),
      o = id
        ? (this.objects.getFeatureById(id)?.get("obj") as AnyObj)
        : undefined;
    if (!o) return xy;
    return (
      (isPoint(o) ? [coord(o)] : o.coordinates).find((p) =>
        this.near(p, pixel),
      ) || xy
    );
  }
  moved(features: Feature[]) {
    const gesture = this.gesture;
    this.gesture = undefined;
    if (gesture?.cancelled) {
      gesture.restore();
      return;
    }
    const out: AnyObj[] = [];
    for (const f of features) {
      const obj = f.get("obj") as AnyObj;
      if (!obj || obj.locked) continue;
      const geo = f.getGeometry() as Pin | LineString | Polygon;
      if (isPoint(obj) || obj.kind === "text") {
        const xy = unproject((geo as Pin).getCoordinates());
        out.push(
          isPoint(obj)
            ? { ...obj, longitude: xy[0], latitude: xy[1] }
            : { ...obj, coordinates: [xy] },
        );
      } else {
        const line =
          geo instanceof Polygon
            ? geo.getCoordinates()[0]
            : (geo as LineString).getCoordinates();
        const xy = line.map(unproject);
        if (ring(obj)) xy.pop();
        out.push({ ...obj, coordinates: xy });
      }
    }
    this.events.move(out);
  }
  setSelected(ids: string[]) {
    this.ids = ids;
    this.edits.clear();
    this.moves.clear();
    if (this.tool !== "pan") return;
    for (const id of ids) {
      const f = this.objects.getFeatureById(id);
      if (!f || f.get("obj").locked) continue;
      const o = f.get("obj");
      if (ids.length === 1 && !isPoint(o) && o.kind !== "text")
        this.edits.push(f);
      else this.moves.push(f);
    }
  }
  pointStyle(obj: Point, selected: boolean, prefs: Prefs) {
    const caption =
      prefs.markerLabel === "number"
        ? obj.object_number || obj.name
        : prefs.markerLabel === "both"
          ? [obj.object_number, obj.name].filter(Boolean).join(" · ")
          : obj.name;
    const styles = [
      new Style({
        image: icon(obj),
        text:
          prefs.labels &&
          (!prefs.selectedLabels || selected) &&
          (!this.labelIds || this.labelIds.has(obj.id)) &&
          caption
            ? label(caption, 12, -obj.size / 2 - 10)
            : undefined,
        zIndex: selected ? 3 : 1,
      }),
    ];
    if (selected)
      styles.unshift(
        new Style({
          image: new Dot({
            radius: obj.size / 2 + 5,
            stroke: stroked("#6754df", 2.2),
            fill: fill("#9980fa36"),
            declutterMode: "none",
          }),
          zIndex: 2,
        }),
      );
    return styles;
  }
  render(doc: Project, prefs: Prefs, ids: string[]) {
    if (this.doc === doc && this.prefs === prefs) {
      const active = new Set(ids);
      for (const id of new Set([...this.ids, ...ids])) {
        const f = this.objects.getFeatureById(id);
        if (!f) continue;
        const obj = f.get("obj") as AnyObj;
        if (isPoint(obj))
          f.setStyle(this.pointStyle(obj, active.has(id), prefs));
        else
          f.setStyle(lineStyle(obj, active.has(id), prefs.labels, prefs.units));
      }
      this.setSelected(ids);
      return;
    }
    this.doc = doc;
    this.prefs = prefs;
    this.ids = ids;
    this.grid.setVisible(prefs.grid);
    this.edits.clear();
    this.moves.clear();
    this.objects.clear(true);
    this.zones.clear(true);
    const hidden = new Set(
        doc.groups.filter((g) => !g.visible).map((g) => g.id),
      ),
      selected = new Set(ids);
    const list: Feature[] = [],
      zones: Feature[] = [];
    if (prefs.points || prefs.zones)
      for (const obj of doc.points) {
        if (!obj.visible || hidden.has(obj.group_id || "")) continue;
        const pos = project(coord(obj)),
          f = new Feature(new Pin(pos));
        f.setId(obj.id);
        f.set("obj", obj);
        const styles = this.pointStyle(obj, selected.has(obj.id), prefs);
        f.setStyle(styles);
        if (prefs.points) list.push(f);
        if (prefs.zones && obj.zone_enabled && obj.radius_m > 0) {
          const zone = new Feature(
            new Polygon([
              [
                ...circle(coord(obj), obj.radius_m),
                destination(coord(obj), 0, obj.radius_m),
              ].map(project),
            ]),
          );
          zone.setStyle(
            new Style({
              fill: fill(alpha(rgb(obj, "zone_"), obj.zone_opacity)),
              stroke: obj.zone_border_width
                ? stroked(
                    rgb(obj, "zone_border_"),
                    obj.zone_border_width,
                    dash[obj.zone_border_style],
                  )
                : undefined,
            }),
          );
          zones.push(zone);
        }
      }
    for (const s of doc.map.annotations) {
      if (s.visible === false) continue;
      const nodes = vertices(s).map(project);
      const f = new Feature(
        s.kind === "polygon"
          ? new Polygon([nodes])
          : s.kind === "text"
            ? new Pin(nodes[0])
            : new LineString(nodes),
      );
      f.set("obj", s);
      f.setId(s.id);
      f.setStyle(lineStyle(s, selected.has(s.id), prefs.labels, prefs.units));
      list.push(f);
    }
    this.objects.addFeatures(list);
    this.zones.addFeatures(zones);
    this.setSelected(ids);
  }
  setTool(mode: string) {
    if (this.tool === mode) return;
    this.reset();
    this.tool = mode;
    this.setSelected(this.ids);
    if (this.free) {
      this.map.removeInteraction(this.free);
      this.free = null;
    }
    if (["free", "lasso"].includes(mode)) {
      this.free = new Draw({
        type: mode === "free" ? "LineString" : "Polygon",
        freehand: true,
      });
      this.free.on("drawend", (e) => {
        const g = e.feature.getGeometry()!;
        if (g instanceof Polygon) {
          this.events.select(
            this.objects
              .getFeatures()
              .filter((f) =>
                g.intersectsCoordinate(
                  (f.getGeometry()! as Pin).getFirstCoordinate(),
                ),
              )
              .map((f) => String(f.getId())),
          );
          this.events.mode("pan");
        } else {
          const pts = (g as LineString).getCoordinates().map(unproject);
          if (pts.length > 1) this.events.draw(shape(mode, pts));
        }
      });
      this.map.addInteraction(this.free);
    }
  }
  reset() {
    this.path = [];
    this.sketch.clear();
    this.hint.hidden = true;
    this.title.hidden = true;
    this.measure = undefined;
    this.events.progress("");
  }
  back() {
    this.path.pop();
    if (this.path.length) this.preview();
    else this.reset();
  }
  private drawShape(xy: XY[], closed = false) {
    let pts = xy;
    if (xy.length === 2) {
      const [[x, y], [a, b]] = xy;
      if (this.tool === "rectangle")
        pts = [
          [x, y],
          [a, y],
          [a, b],
          [x, b],
        ];
      if (this.tool === "circle") pts = circle(xy[0], leg(xy[0], xy[1])[0]);
    }
    const s = shape(this.tool, pts);
    if (closed) s.closed = true;
    return s;
  }
  finish(closed = false) {
    const s = this.drawShape(this.path, closed);
    if (
      this.path.length < 2 ||
      (s.kind === "polygon" && s.coordinates.length < 3)
    ) {
      this.events.error("Недостаточно вершин");
      return;
    }
    this.reset();
    if (this.tool === "area" || this.tool === "distance") {
      this.measure = {
        ...s,
        name: summary(metrics(s), this.prefs.units),
        label: false,
      };
      this.preview();
    } else this.events.draw(s);
  }
  preview(tmp?: XY) {
    this.sketch.clear();
    const nodes =
      tmp && !equal(this.path.at(-1)!, tmp) ? [...this.path, tmp] : this.path;
    const s = this.measure || this.drawShape(nodes);
    const coords = vertices(s).map(project);
    const line = new Feature(
      s.kind === "polygon" && coords.length > 3
        ? new Polygon([coords])
        : new LineString(coords),
    );
    line.setStyle(
      new Style({ stroke: stroked("#514ad1", 3), fill: fill("#584ed22b") }),
    );
    this.sketch.addFeature(line);
    for (const [i, p] of (this.measure ? s.coordinates : this.path).entries()) {
      const f = new Feature(new Pin(project(p)));
      f.setStyle(
        new Style({
          image: dot(
            !i && this.path.length > 2 ? 7 : 4,
            "#fff",
            !i ? "#088868" : "#5249cf",
          ),
        }),
      );
      this.sketch.addFeature(f);
    }
    const r = metrics(s),
      last = r.legs[s.coordinates.length - 2];
    const text = summary(r, this.prefs.units);
    this.events.progress(text);
    this.title.hidden = false;
    this.title.textContent = text;
    if (last && !this.measure)
      this.title.textContent +=
        "\n" + dist(last[0]) + "  ·  " + fmt(last[1], 1) + "°";
    this.tipAnchor = this.measure ? s.coordinates.at(-1) : nodes.at(-1);
    this.reposition();
  }
  tipAnchor?: XY;
  reposition() {
    if (!this.tipAnchor || this.title.hidden) return;
    const p = this.map.getPixelFromCoordinate(project(this.tipAnchor));
    if (!p) return;
    const [w, h] = this.map.getSize()!,
      el = this.title;
    el.style.visibility =
      p[0] < 0 || p[1] < 0 || p[0] > w || p[1] > h ? "hidden" : "visible";
    el.style.left =
      Math.max(6, Math.min(p[0] + 12, w - el.offsetWidth - 8)) + "px";
    el.style.top =
      Math.min(
        h - el.offsetHeight - 6,
        Math.max(8, p[1] - el.offsetHeight - 14),
      ) + "px";
  }
  zoom(delta: number) {
    const v = this.map.getView();
    v.animate({ zoom: v.getZoom()! + delta, duration: 200 });
  }
  centerOn(xy: XY, zoom?: number) {
    this.map.getView().animate({
      center: project(xy),
      zoom: zoom || Math.max(this.map.getView().getZoom()!, 15),
      duration: 260,
    });
  }
  fit(box?: number[]) {
    let bounds = box || this.objects.getExtent()!;
    if (!box) {
      bounds = extend(bounds.slice(), this.bounds);
    }
    if (!bounds || isEmpty(bounds) || !bounds.every(Number.isFinite)) {
      this.centerOn(this.center, 9);
      return;
    }
    this.map
      .getView()
      .fit(bounds, { padding: [68, 65, 58, 65], duration: 230, maxZoom: 17 });
  }
  focus(o: AnyObj) {
    if (isPoint(o)) this.centerOn(coord(o));
    else this.fit(boundingExtent(o.coordinates.map(project)));
  }
  async background(doc: Project, prefs: Prefs, source: string, fit: boolean) {
    const m = doc.map,
      key = m.provider_id || "osm_standard",
      builtIn = ["mari_el", "test_map"].includes(m.map_id);
    const gen = ++this.baseGeneration;
    this.sourceFile = source;
    this.local.forEach((l) => this.map.removeLayer(l));
    this.local = [];
    this.bounds = createEmpty();
    this.closeDb?.();
    this.closeDb = undefined;
    this.base.setSource(null);
    this.events.layerNames([]);
    this.map.removeControl(this.overview);
    if (m.source_type === "online_xyz" || (!m.relative_path && !builtIn)) {
      if (key !== "none") {
        const src = tiles(tileURL(key, prefs), prefs, (message) => {
          if (this.baseGeneration === gen) this.events.error(message);
        });
        this.base.setSource(src);
        if (prefs.overview) {
          this.overview = new OverviewMap({
            collapsed: false,
            collapsible: false,
            layers: [new TileLayer({ source: src })],
          });
          this.map.addControl(this.overview);
        }
      }
    } else {
      const path = m.relative_path || "mari.gpkg";
      const buf =
        builtIn && baseName(path) === "mari.gpkg"
          ? await legacyMap()
          : await read(path).catch(() => read(path, source));
      if (gen !== this.baseGeneration) return;
      if (ext(path) === "gpkg") {
        const layers = await gpkg(buf);
        if (gen !== this.baseGeneration) return;
        this.events.layerNames(layers.map((l) => l.name));
        for (const [i, { features, name }] of layers.entries()) {
          const vector = new VectorSource({ features });
          const layer = new VectorLayer({
            className: "ol-layer basemap",
            source: vector,
            zIndex: 1 + i * 0.001,
            style: new Style({
              stroke: stroked(i ? "#cb8059" : "#5261ae", i ? 1.05 : 2.2),
              fill: fill("#b3daca77"),
              image: dot(4, "#5952c7"),
            }),
          });
          layer.set("key", name);
          layer.setVisible(doc.layers[name] !== false);
          this.local.push(layer);
          extend(this.bounds, vector.getExtent()!);
        }
      } else if (ext(path) === "mbtiles") {
        const tiles = await mbtiles(buf);
        if (gen !== this.baseGeneration) {
          tiles.close();
          return;
        }
        this.local.push(tiles.layer);
        this.bounds = tiles.extent;
        this.closeDb = tiles.close;
      } else {
        const image = await decodeImage(buf, path);
        if (gen !== this.baseGeneration) return;
        const result = imageLayer(image, {
          path,
          crs: m.crs || image.crs,
          affine: m.affine_transform || image.affine,
          opacity: 1,
          visible: true,
        });
        this.local.push(result.layer);
        this.bounds = result.extent;
      }
      this.local.forEach((l) => this.map.addLayer(l));
    }
    if (fit) {
      if (
        Array.isArray(m.view) &&
        m.view.length === 4 &&
        m.view.every(Number.isFinite)
      )
        this.map.getView().fit(m.view, { duration: 180 });
      else this.fit();
    }
  }
  async overlays(doc: Project, source: string) {
    const gen = ++this.generation;
    this.images.forEach((l) => this.map.removeLayer(l));
    this.images = [];
    for (const [i, ref] of doc.map.raster_overlays.entries()) {
      try {
        let image = this.overlayCache.get(ref.path);
        if (!image) {
          image = await decodeImage(
            await read(ref.path).catch(() => read(ref.path, source)),
            ref.path,
          );
          if (gen !== this.generation) return;
          this.overlayCache.set(ref.path, image);
        }
        const result = imageLayer(image, ref);
        result.layer.setZIndex(4 + i * 0.01);
        result.layer.set("index", i);
        result.layer.on("prerender", (e) => {
          const c = e.context as CanvasRenderingContext2D;
          c.save();
          c.beginPath();
          c.rect(0, 0, (c.canvas.width * this.compare) / 100, c.canvas.height);
          c.clip();
        });
        result.layer.on("postrender", (e) =>
          (e.context as CanvasRenderingContext2D).restore(),
        );
        this.images.push(result.layer);
        this.map.addLayer(result.layer);
      } catch (e) {
        this.events.error("Не удалось открыть " + ref.path + " · " + String(e));
      }
    }
  }
  async snapshot(transparent = false) {
    this.map.renderSync();
    const [w, h] = this.map.getSize()!,
      out = document.createElement("canvas");
    out.width = w;
    out.height = h;
    const ctx = out.getContext("2d")!;
    ctx.fillStyle = "#edf1f6";
    if (!transparent) ctx.fillRect(0, 0, w, h);
    for (const el of this.map
      .getViewport()!
      .querySelectorAll<HTMLCanvasElement>(
        ".ol-layer canvas,canvas.ol-layer",
      )) {
      if (!el.width) continue;
      ctx.save();
      if (el.closest(".basemap"))
        ctx.filter = getComputedStyle(el.closest(".basemap")!).filter;
      ctx.globalAlpha = Number(
        el.parentElement?.style.opacity || el.style.opacity || 1,
      );
      if (el.style.transform)
        ctx.setTransform(new DOMMatrix(el.style.transform));
      else ctx.scale(w / el.width, h / el.height);
      ctx.drawImage(el, 0, 0);
      ctx.restore();
    }
    return out;
  }
  dispose() {
    this.generation++;
    this.baseGeneration++;
    this.closeDb?.();
    this.map.setTarget(undefined);
    this.map.dispose();
    this.title.remove();
    this.hint.remove();
  }
}
const baseName = (s: string) => s.split(/[\\/]/).at(-1);
