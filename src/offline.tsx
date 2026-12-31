import { tr } from "./language";
import { Download, LocateFixed, RefreshCcw, Trash2 } from "lucide-react";
import { createXYZ } from "ol/tilegrid";
import { useEffect, useRef, useState } from "react";
import { type Prefs, uid } from "./domain";
import { Dialog, NumberBox, Tick } from "./forms";
import { areaKey, areaPrefix } from "./tiles";
type Area = {
  id: string;
  name: string;
  bounds: number[];
  lo: number;
  hi: number;
  saved: number;
  count: number;
  source: string;
};
function list(): Area[] {
  return JSON.parse(localStorage.getItem("areas") || "[]");
}
function allowed(url: string) {
  try {
    const u = new URL(url);
    return (
      u.protocol === "https:" &&
      !/\{(?:key|api_?key|token|access_token)\}/i.test(url) &&
      !/(^|\.)(openstreetmap\.org|osm\.org|mapbox\.com|mapbox\.cn)\.?$/i.test(
        u.hostname,
      ) &&
      ["{x}", "{y}", "{z}"].every((x) => url.includes(x))
    );
  } catch {
    return false;
  }
}
const grid = createXYZ({ maxZoom: 22 });
function ranges(bounds: number[], lo: number, hi: number) {
  const rows = [];
  if (
    lo > hi ||
    lo < 0 ||
    hi > 22 ||
    !Number.isInteger(lo) ||
    !Number.isInteger(hi)
  )
    return [];
  for (let z = lo; z <= hi; z++) {
    const r = grid.getTileRangeForExtentAndZ(bounds, z);
    const left = Math.max(0, r.minX),
      top = Math.max(0, r.minY),
      right = Math.min(2 ** z - 1, r.maxX),
      bottom = Math.min(2 ** z - 1, r.maxY);
    if (left <= right && top <= bottom)
      rows.push({
        left,
        top,
        right,
        bottom,
        z,
        n: (right - left + 1) * (bottom - top + 1),
      });
  }
  return rows;
}
export function Offline({
  prefs,
  close,
  bounds,
  zoom,
  fit,
}: {
  prefs: Prefs;
  close: () => void;
  bounds: number[];
  zoom: number;
  fit: (extent: number[]) => void;
}) {
  const [areas, set] = useState<Area[]>(list),
    [lo, first] = useState(Math.floor(zoom)),
    [hi, last] = useState(Math.min(22, Math.ceil(zoom) + 1)),
    [name, title] = useState("Участок " + (areas.length + 1)),
    [ok, allow] = useState(false),
    [busy, wait] = useState(""),
    [error, fail] = useState("");
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);
  const count = ranges(bounds, lo, hi).reduce((s, r) => s + r.n, 0);
  const source = areaKey(prefs.xyz);
  function persist(a: Area[]) {
    localStorage.setItem("areas", JSON.stringify(a));
    set(a);
  }
  async function load(a: Area) {
    const controller = new AbortController();
    abort.current = controller;
    wait("Подготовка…");
    fail("");
    try {
      const store = await caches.open(areaPrefix + a.id);
      let n = 0;
      const update = () =>
        persist([...areas.filter((b) => b.id !== a.id), { ...a, saved: n }]);
      update();
      try {
        for (const { left, top, right, bottom, z } of ranges(
          a.bounds,
          a.lo,
          a.hi,
        )) {
          for (let x = left; x <= right; x++)
            for (let y = top; y <= bottom; y++) {
              controller.signal.throwIfAborted();
              const url = prefs.xyz
                .replace("{x}", String(x))
                .replace("{y}", String(y))
                .replace("{z}", String(z));
              const key = areaKey(url);
              if (!(await store.match(key))) {
                const r = await fetch(url, {
                  signal: AbortSignal.any([
                    controller.signal,
                    AbortSignal.timeout(prefs.timeout * 1000),
                  ]),
                  redirect: "error",
                });
                if (
                  !r.ok ||
                  !r.headers.get("Content-Type")?.startsWith("image/") ||
                  r.headers.get("Cache-Control")?.includes("no-store")
                )
                  throw Error("Источник не разрешил сохранить тайл");
                await store.put(key, r);
              }
              n++;
              wait(n + " / " + a.count);
              if (n % 20 === 0) update();
            }
        }
      } finally {
        n = (await store.keys()).length;
        update();
      }
    } catch (e) {
      if (!controller.signal.aborted) fail(String(e));
    } finally {
      wait("");
      abort.current = null;
    }
  }
  return (
    <Dialog
      wide
      title={tr("Офлайн-участки")}
      close={() => {
        if (!busy) close();
      }}
      footer={
        busy ? (
          <button onClick={() => abort.current?.abort()}>
            {tr("Остановить · ")}
            {busy}
          </button>
        ) : (
          <button onClick={close}>{tr("Готово")}</button>
        )
      }
    >
      <div className="form">
        {allowed(prefs.xyz) ? (
          <>
            <p>
              {tr("Сохранить текущие границы карты с настроенного сервера XYZ")}
            </p>
            <div className="row">
              <label>
                {tr("Название")}
                <input value={name} onChange={(e) => title(e.target.value)} />
              </label>
              <NumberBox label="Масштаб от" value={lo} set={first} />
              <NumberBox label="До" value={hi} set={last} />
            </div>
            <Tick
              label="У меня есть разрешение на офлайн-загрузку с этого сервера"
              value={ok}
              set={allow}
            />
            <button
              className="primary"
              disabled={
                !ok ||
                !name.trim() ||
                !!busy ||
                !count ||
                count > 5000 ||
                prefs.offline
              }
              onClick={() =>
                load({
                  id: uid(),
                  name,
                  bounds,
                  lo,
                  hi,
                  count,
                  source,
                  saved: 0,
                })
              }
            >
              <Download />
              {tr("Сохранить · ")}
              {count} {tr("тайлов")}
            </button>
            {count > 5000 && (
              <small>
                {tr("Выберите меньший участок или диапазон до 5 000 тайлов")}
              </small>
            )}
            {prefs.offline && (
              <small>{tr("Выключите автономный режим для загрузки.")}</small>
            )}
          </>
        ) : (
          <p>
            {tr(
              "Для офлайн-загрузки укажите разрешённый сервер XYZ в настройках. Массовое скачивание с OpenStreetMap и Mapbox отключено.",
            )}
          </p>
        )}
        {error && <div className="error">{error}</div>}
        {areas.map((a) => (
          <div key={a.id} className="row">
            <b className="stretch">{a.name}</b>
            <small>
              {a.saved} / {a.count} · z{a.lo}–{a.hi}
            </small>
            {a.saved < a.count && a.source === source && allowed(prefs.xyz) && (
              <button
                disabled={!ok || !!busy || prefs.offline}
                title={tr("Продолжить")}
                onClick={() => load(a)}
              >
                <RefreshCcw />
              </button>
            )}
            <button
              disabled={!!busy}
              title={tr("Показать")}
              onClick={() => {
                fit(a.bounds);
                close();
              }}
            >
              <LocateFixed />
            </button>
            <button
              disabled={!!busy}
              title={tr("Удалить")}
              onClick={async () => {
                if (confirm("Удалить участок «" + a.name + "»?")) {
                  await caches.delete(areaPrefix + a.id);
                  persist(areas.filter((b) => b !== a));
                }
              }}
            >
              <Trash2 />
            </button>
          </div>
        ))}
      </div>
    </Dialog>
  );
}
