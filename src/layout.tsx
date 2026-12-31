import { useState, useRef, useEffect } from "react";
import { Eye, Printer } from "lucide-react";
import { getPointResolution, fromLonLat } from "ol/proj";
import { boundingExtent, extend, isEmpty, createEmpty } from "ol/extent";
import { Atlas, icon, type Events } from "./atlas";
import {
  coord,
  dist,
  rgb,
  marker,
  lookup,
  attribution,
  type Project,
  type Prefs,
} from "./domain";
import { NumberBox, Tick } from "./forms";
import { tr } from "./language";

const presets: Record<string, number[]> = {
  "Full HD": [1920, 1080],
  QHD: [2560, 1440],
  "4K": [3840, 2160],
  "A4 ↔": [3508, 2480],
  "A4 ↕": [2480, 3508],
};
export function options(a: Atlas, p: Prefs) {
  const [width, height] = a.map.getSize()!;
  let saved = {};
  try {
    saved = JSON.parse(localStorage.getItem("layout") || "{}");
  } catch {}
  return {
    width,
    height,
    ratio: true,
    preset: "screen",
    extent: "view",
    labels: p.labels ? (p.selectedLabels ? "selected" : "all") : "none",
    points: p.points,
    zones: p.zones,
    figures: true,
    title: true,
    heading: "",
    legend: false,
    corner: "br",
    scaleBar: p.scale,
    north: false,
    grid: p.grid,
    projection: false,
    transparent: false,
    quality: 96,
    dpi: 96,
    base: true,
    overlays: true,
    ...saved,
  };
}
type Layout = ReturnType<typeof options>;
type Input = Layout & { format?: string };
export function keepLayout(v: Layout) {
  const { width, height, heading, preset, dpi, ...rest } = v;
  localStorage.setItem(
    "layout",
    JSON.stringify({
      ...rest,
      dpi,
      ...(preset === "screen" ? {} : { preset, width, height }),
    }),
  );
}
export function LayoutOptions({
  value,
  set,
  screen,
  preview,
}: {
  value: Input;
  set: (p: Layout) => void;
  screen: number[];
  preview: () => Promise<HTMLCanvasElement>;
}) {
  const [loading, busy] = useState(false),
    [error, fail] = useState(""),
    [image, show] = useState("");
  const generation = useRef(0);
  useEffect(() => {
    generation.current++;
    show("");
    fail("");
    busy(false);
  }, [value]);
  const patch = (change: Partial<Input>) => set({ ...value, ...change });
  const toggle = (k: keyof Layout, label: string) => (
    <Tick value={!!value[k]} set={(v) => patch({ [k]: v })} label={label} />
  );
  function resize(n: number, width: boolean) {
    const ratio = value.width / value.height;
    const x = width ? n : value.ratio ? Math.round(n * ratio) : value.width;
    const y = !width ? n : value.ratio ? Math.round(n / ratio) : value.height;
    patch({ width: x, height: y, preset: "custom" });
  }
  async function render() {
    const id = ++generation.current;
    busy(true);
    fail("");
    try {
      const c = await preview();
      if (id === generation.current)
        show(
          c.toDataURL(
            value.format === "jpg" ? "image/jpeg" : "image/png",
            value.quality / 100,
          ),
        );
    } catch (e) {
      if (id === generation.current) fail(String(e));
    } finally {
      if (id === generation.current) busy(false);
    }
  }
  return (
    <div className="form mapLayout">
      <div className="row">
        <label>
          {tr("Область карты")}
          <select
            value={value.extent}
            onChange={(e) => patch({ extent: e.target.value })}
          >
            {Object.entries({
              view: "Текущий вид",
              map: "Вся карта",
              points: "Все точки",
              selected: "Выбранные точки",
            }).map(([v, t]) => (
              <option key={v} value={v}>
                {tr(t)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {tr("Размер изображения")}
          <select
            value={value.preset}
            onChange={(e) => {
              const preset = e.target.value,
                [width, height] =
                  presets[preset] ||
                  (preset === "screen" ? screen : [value.width, value.height]);
              patch({
                preset,
                width,
                height,
                dpi: preset.startsWith("A4") ? 300 : 96,
              });
            }}
          >
            <option value="screen">{tr("Как на экране")}</option>
            {Object.keys(presets).map((n) => (
              <option key={n}>{n}</option>
            ))}
            <option value="custom">{tr("Свой размер")}</option>
          </select>
        </label>
      </div>
      <div className="row">
        <NumberBox
          label={tr("Ширина, px")}
          value={value.width}
          min={64}
          max={12000}
          set={(n) => resize(n, true)}
        />
        <NumberBox
          label={tr("Высота, px")}
          value={value.height}
          min={64}
          max={12000}
          set={(n) => resize(n, false)}
        />
        <NumberBox
          label="DPI"
          value={value.dpi}
          min={48}
          max={600}
          set={(dpi) => patch({ dpi })}
        />
      </div>
      <div className="columns">
        {toggle("ratio", "Сохранять пропорции")}
        {toggle("grid", "Сетка")}
        {toggle("base", "Подложка")}
        {toggle("overlays", "Наложения")}
        {toggle("points", "Точки")}
        {toggle("zones", "Зоны")}
        {toggle("figures", "Фигуры и маршруты")}
        {value.format !== "jpg" && toggle("transparent", "Прозрачный фон")}
      </div>
      <label>
        {tr("Подписи")}
        <select
          value={value.labels}
          onChange={(e) => patch({ labels: e.target.value })}
        >
          <option value="none">{tr("Нет")}</option>
          <option value="selected">{tr("Выбранные точки")}</option>
          <option value="all">{tr("Все точки")}</option>
        </select>
      </label>
      {value.format === "jpg" && (
        <NumberBox
          label={tr("Качество JPEG, %")}
          value={value.quality}
          set={(quality) => patch({ quality })}
          min={1}
          max={100}
        />
      )}
      {value.format !== "world" && (
        <>
          <div className="row">
            {toggle("title", "Заголовок")}
            <input
              aria-label={tr("Заголовок")}
              disabled={!value.title}
              value={value.heading}
              placeholder={tr("Название карты")}
              onChange={(e) => patch({ heading: e.target.value })}
            />
          </div>
          <div className="columns">
            {toggle("north", "Стрелка севера")}
            {toggle("scaleBar", "Масштабная линейка")}
            {toggle("projection", "Система координат")}
            {toggle("legend", "Легенда")}
          </div>
          {value.legend && (
            <select
              value={value.corner}
              onChange={(e) => patch({ corner: e.target.value })}
            >
              {Object.entries({
                br: "Справа внизу",
                bl: "Слева внизу",
                tr: "Справа вверху",
                tl: "Слева вверху",
              }).map(([k, t]) => (
                <option key={k} value={k}>
                  {tr(t)}
                </option>
              ))}
            </select>
          )}
        </>
      )}
      <small>
        {value.width} × {value.height} px · ≈{" "}
        {Math.ceil((value.width * value.height) / 262144)} {tr("МБ")}
      </small>
      <div className="row">
        <button onClick={render} disabled={loading} className="secondary">
          <Eye />
          {loading ? tr("Подготовка…") : tr("Предпросмотр")}
        </button>
        {image && (
          <button onClick={() => window.print()}>
            <Printer />
            {tr("Печать")}
          </button>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {image && (
        <img className="sheetPreview" src={image} alt={tr("Предпросмотр")} />
      )}
    </div>
  );
}
export async function sheet(
  a: Atlas,
  doc: Project,
  prefs: Prefs,
  selected: string[],
  o: Input,
  title: string,
) {
  const { width, height } = o;
  if (
    ![width, height].every(
      (x) => Number.isInteger(x) && x >= 64 && x <= 12000,
    ) ||
    width * height > 40000000 ||
    !Number.isFinite(o.dpi) ||
    o.dpi < 48 ||
    o.dpi > 600 ||
    !(o.quality >= 1 && o.quality <= 100)
  )
    throw Error(
      tr("Проверьте размер, DPI и качество. Максимум 40 млн пикселей."),
    );
  const host = document.createElement("div");
  host.style.cssText =
    "position:fixed;left:-20000px;top:0;pointer-events:none;width:" +
    width +
    "px;height:" +
    height +
    "px";
  host.style.setProperty(
    "--base-filter",
    "brightness(" +
      prefs.brightness +
      "%) saturate(" +
      prefs.saturation +
      "%) contrast(" +
      prefs.contrast +
      "%)",
  );
  document.body.append(host);
  let failure: unknown;
  const events = new Proxy(
    {
      error: (e: unknown) => {
        failure = e;
      },
    } as Events,
    { get: (t, k) => (t as any)[k] || (() => {}) },
  );
  const target = new Atlas(host, events, 1);
  try {
    const view = target.map.getView();
    target.map.setSize([width, height]);
    const active = new Set(selected);
    const visible = doc.points.filter(
      (p) =>
        p.visible && !doc.groups.some((g) => p.group_id === g.id && !g.visible),
    );
    const capture = visible.filter(
      (p) => o.extent !== "selected" || active.has(p.id),
    );
    const bounds = a.map.getView().calculateExtent();
    let box = bounds;
    if (o.extent === "map") {
      box = extend(createEmpty(), a.bounds);
      extend(box, a.objects.getExtent()!);
      for (const l of a.images) if (l.getExtent()) extend(box, l.getExtent()!);
      if (isEmpty(box)) box = bounds;
    } else if (o.extent !== "view") {
      if (!capture.length) throw Error(tr("Выберите точки на карте"));
      box = boundingExtent(capture.map((p) => fromLonLat(coord(p))));
    }
    const pad =
      o.extent === "view"
        ? 0
        : Math.min(70, Math.floor(Math.min(width, height) / 10));
    view.fit(box, {
      size: [width, height],
      padding: [pad, pad, pad, pad],
      maxZoom: 22,
    });
    const parameters = {
      ...prefs,
      selectedLabels: false,
      labels: o.labels !== "none",
      points: o.points,
      zones: o.zones,
      grid: o.grid,
      overview: false,
    };
    if (o.labels === "selected") target.labelIds = active;
    if (o.base) await target.background(doc, parameters, a.sourceFile, false);
    if (o.overlays) {
      target.overlayCache = new Map(a.overlayCache);
      await target.overlays(doc, a.sourceFile);
    }
    if (failure) throw Error(String(failure));
    target.render(
      o.figures ? doc : { ...doc, map: { ...doc.map, annotations: [] } },
      parameters,
      [],
    );
    await new Promise<void>((ok, fail) => {
      const id = window.setTimeout(
        () =>
          fail(Error(tr("Карта не успела загрузиться. Повторите экспорт."))),
        30000,
      );
      target.map.once("rendercomplete", () => {
        clearTimeout(id);
        ok();
      });
      target.map.renderSync();
    });
    const canvas = await target.snapshot(o.transparent && o.format !== "jpg");
    const extent = view.calculateExtent();
    const meters = getPointResolution(
      view.getProjection(),
      view.getResolution()!,
      view.getCenter()!,
    );
    if (o.format !== "world")
      await decorate(canvas, o, doc, title, meters, visible, prefs);
    return { canvas, extent };
  } finally {
    target.dispose();
    host.remove();
  }
}

async function decorate(
  canvas: HTMLCanvasElement,
  o: Layout,
  doc: Project,
  title: string,
  meters: number,
  visible: Project["points"],
  prefs: Prefs,
) {
  const ctx = canvas.getContext("2d")!,
    k = Math.max(
      0.35,
      Math.min(
        canvas.width / 600,
        canvas.height / 420,
        Math.max(1, o.dpi / 96),
      ),
    );
  ctx.scale(k, k);
  const w = canvas.width / k,
    h = canvas.height / k;
  function panel(x: number, y: number, width: number, height: number) {
    ctx.fillStyle = "#ffffffef";
    ctx.beginPath();
    ctx.roundRect(x, y, width, height, 6);
    ctx.fill();
    ctx.fillStyle = "#172540";
    ctx.font = "13px Segoe UI";
  }
  const heading = [
    o.title ? o.heading || title || doc.map.name : "",
    o.projection ? "EPSG:3857" : "",
  ]
    .filter(Boolean)
    .join("  ·  ");
  if (heading) {
    ctx.font = "600 18px Segoe UI";
    const width = Math.min(w - 100, ctx.measureText(heading).width + 26);
    panel(14, 14, width, 40);
    ctx.font = "600 18px Segoe UI";
    ctx.fillText(heading, 27, 40, width - 26);
  }
  if (o.north) {
    panel(w - 62, 14, 48, 68);
    ctx.font = "bold 14px Segoe UI";
    ctx.fillText("N", w - 43, 32);
    ctx.beginPath();
    ctx.moveTo(w - 38, 36);
    ctx.lineTo(w - 25, 72);
    ctx.lineTo(w - 38, 64);
    ctx.lineTo(w - 51, 72);
    ctx.fill();
  }
  if (o.scaleBar) {
    const span = meters * k * 145,
      step = 10 ** Math.floor(Math.log10(span));
    const length =
      [5, 2, 1].map((n) => n * step).find((n) => n <= span) || step;
    const size = length / meters / k;
    panel(14, h - 64, Math.max(100, size + 20), 46);
    ctx.fillText(dist(length), 24, h - 44);
    ctx.fillRect(24, h - 37, size, 3);
    ctx.fillRect(24, h - 41, 2, 7);
    ctx.fillRect(22 + size, h - 41, 2, 7);
  }
  const credits =
    doc.map.map_id === "mari_el"
      ? "© OpenStreetMap contributors"
      : doc.map.source_type === "online_xyz"
        ? attribution(doc.map.provider_id, prefs)
        : "GeoPoint Mapper";
  if (o.base && credits) {
    const width = Math.min(w - 28, Math.max(160, credits.length * 7 + 24));
    panel(w - width - 14, h - 35, width, 23);
    ctx.font = "11px Segoe UI";
    ctx.textAlign = "right";
    ctx.fillText(credits, w - 25, h - 20, width - 18);
    ctx.textAlign = "left";
  }
  if (o.legend) {
    const list = new Map<
      string,
      { name: string; color: string; p?: Project["points"][number] }
    >();
    if (o.points)
      for (const p of visible) {
        const shape = lookup.get(marker(p));
        const name =
          doc.groups.find((g) => g.id === p.group_id)?.name ||
          p.category ||
          (shape ? (prefs.lang === "en" ? shape.en : shape.ru) : p.name);
        const key = [name, marker(p), rgb(p), rgb(p, "stroke_")].join("|");
        if (!list.has(key)) list.set(key, { name, color: rgb(p), p });
      }
    if (o.figures)
      for (const s of doc.map.annotations)
        if (s.visible !== false)
          list.set(s.id, { name: s.name, color: s.color || "#514ac7" });
    if (!list.size) return;
    const max = Math.min(list.size, Math.floor((h - 190) / 23));
    const bh = max * 23 + 44,
      bw = Math.min(210, w * 0.42);
    const left = o.corner.endsWith("l") ? 14 : w - bw - 14;
    const y = o.corner.startsWith("t") ? 92 : h - bh - 78;
    panel(left, y, bw, bh);
    ctx.font = "600 14px Segoe UI";
    ctx.fillText(
      tr("Легенда") +
        (max < list.size ? " (" + max + "/" + list.size + ")" : ""),
      left + 14,
      y + 23,
    );
    ctx.font = "13px Segoe UI";
    const entries = [...list.values()].slice(0, Math.max(0, max));
    const images = await Promise.all(
      entries.map(async (e) => {
        if (!e.p) return;
        const img = new Image();
        img.src = icon(e.p).getSrc() || "";
        try {
          await img.decode();
          return img;
        } catch {
          return;
        }
      }),
    );
    entries.forEach(({ name, color }, i) => {
      const img = images[i];
      if (img) ctx.drawImage(img, left + 8, y + 32 + 23 * i, 20, 20);
      else {
        ctx.fillStyle = color;
        ctx.fillRect(left + 10, y + 40 + 23 * i, 16, 4);
      }
      ctx.fillStyle = "#172540";
      ctx.fillText(name, left + 32, y + 47 + 23 * i, bw - 44);
    });
  }
}
