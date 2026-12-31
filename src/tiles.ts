import { invoke, isTauri } from "@tauri-apps/api/core";
import { get } from "ol/proj";
import XYZ from "ol/source/XYZ";
import type { Prefs } from "./domain";

export const areaPrefix = "geopoint2-area-";
export function areaKey(path: string) {
  try {
    const u = new URL(path);
    for (const n of [...u.searchParams.keys()])
      if (/token|key|auth|secret|signature/i.test(n)) u.searchParams.delete(n);
    return u.toString();
  } catch {
    return "";
  }
}
const cacheName = "geopoint2-tiles";
let sizes: Promise<Map<string, number>> | undefined;
let queue = Promise.resolve();
async function inventory(cache: Cache) {
  const result = new Map<string, number>();
  for (const k of await cache.keys()) {
    const entry = await cache.match(k);
    if (entry)
      result.set(
        k.url,
        Number(entry.headers.get("x-bytes")) || (await entry.blob()).size,
      );
  }
  return result;
}
function sizeMap(cache: Cache) {
  return (sizes ??= inventory(cache));
}
export async function cacheSize() {
  const index = await sizeMap(await caches.open(cacheName));
  return {
    count: index.size,
    mb: [...index.values()].reduce((a, b) => a + b, 0) / 1048576,
  };
}
export async function clearCache() {
  queue = queue.then(async () => {
    sizes = undefined;
    await caches.delete(cacheName);
  });
  await queue;
}
async function trim(cache: Cache, index: Map<string, number>, limit: number) {
  let excess = [...index.values()].reduce((a, b) => a + b, 0) - limit;
  for (const [key, bytes] of index) {
    if (excess <= 0) break;
    await cache.delete(key);
    index.delete(key);
    excess -= bytes;
  }
}
export function resizeCache(mb: number) {
  queue = queue
    .then(async () => {
      const cache = await caches.open(cacheName);
      await trim(cache, await sizeMap(cache), mb * 1048576);
    })
    .catch(() => {
      sizes = undefined;
    });
  return queue;
}
function store(cache: Cache, key: string, blob: Blob, mb: number, ttl: number) {
  queue = queue
    .then(async () => {
      const index = await sizeMap(cache);
      await cache.put(
        key,
        new Response(blob, {
          headers: {
            "x-bytes": String(blob.size),
            "x-expiry": String(Date.now() + ttl),
          },
        }),
      );
      index.delete(key);
      index.set(key, blob.size);
      await trim(cache, index, mb * 1048576);
    })
    .catch(() => {
      sizes = undefined;
    });
}
const osm = "https://tile.openstreetmap.org/";
async function remote(url: string, p: Prefs) {
  const match =
    /^https:\/\/tile\.openstreetmap\.org\/(\d+)\/(\d+)\/(\d+)\.png$/.exec(url);
  if (match && isTauri()) {
    const [, z, x, y] = match;
    return new Response(
      await invoke<ArrayBuffer>("osm_tile", {
        x: +x,
        y: +y,
        z: +z,
        timeout: Math.round(p.timeout),
      }),
      {
        headers: {
          "Content-Type": "image/png",
          "Cache-Control": "max-age=604800",
        },
      },
    );
  }
  const r = await fetch(url, {
    signal: AbortSignal.timeout(p.timeout * 1000),
    referrerPolicy: "strict-origin-when-cross-origin",
  });
  if (!r.ok) throw Error("HTTP " + r.status);
  if (!r.headers.get("content-type")?.startsWith("image/"))
    throw Error("В ответе нет изображения");
  return r;
}
async function load(url: string, key: string, p: Prefs, live: boolean) {
  const cache = live
    ? undefined
    : await globalThis.caches?.open(cacheName).catch(() => undefined);
  const lookup = areaKey(key);
  const hit = await cache?.match(lookup).catch(() => undefined);
  if (hit && (p.offline || Number(hit.headers.get("x-expiry")) > Date.now()))
    return hit.blob();
  if (cache && (p.xyz === url || p.sources.some((s) => s.url === url)))
    for (const id of await caches.keys()) {
      if (!id.startsWith(areaPrefix)) continue;
      const saved = await caches.match(lookup, { cacheName: id });
      if (saved) return saved.blob();
    }
  if (p.offline) return;
  try {
    const r = await remote(key, p);
    const blob = await r.blob();
    const cc = r.headers.get("cache-control") || "";
    if (cache && p.cacheMB > 0 && !/no-store/i.test(cc)) {
      const seconds = Number(cc.match(/max-age=(\d+)/i)?.[1] ?? 86400);
      store(cache, lookup, blob, p.cacheMB, seconds * 1000);
    }
    return blob;
  } catch (e) {
    if (hit) return hit.blob();
    throw e;
  }
}
export function tiles(
  url: string,
  p: Prefs,
  report: (s: string) => void = () => {},
  live = false,
) {
  if (
    !url.startsWith("https://") ||
    (!url.includes("{bbox}") &&
      !["{z}", "{x}", "{y}"].every((s) => url.includes(s)))
  )
    throw Error("Нужен шаблон HTTPS с {z}, {x}, {y} или {bbox}");
  let reported = false;
  const src: XYZ = new XYZ({
    url: url.includes("{bbox}") ? undefined : url,
    crossOrigin: "anonymous",
    maxZoom: url.startsWith(osm) ? 19 : 22,
    wrapX: false,
    transition: 120,
    tileLoadFunction: async (tile, key) => {
      const img = (tile as any).getImage() as HTMLImageElement;
      try {
        const blob = await load(url, key, p, live);
        if (blob) {
          const href = URL.createObjectURL(blob);
          const release = () => URL.revokeObjectURL(href);
          img.addEventListener("load", release, { once: true });
          img.addEventListener("error", release, { once: true });
          img.src = href;
          return;
        }
      } catch (e) {
        if (!reported) {
          reported = true;
          report(
            "Не удалось загрузить карту · " +
              (String(e).match(/HTTP \d+/)?.[0] ||
                "Проверьте сеть и параметры источника"),
          );
        }
      }
      img.src = "data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=";
    },
  });
  if (url.includes("{bbox}"))
    src.setTileUrlFunction((c) =>
      url.replace("{bbox}", src.getTileGrid()!.getTileCoordExtent(c).join(",")),
    );
  return src;
}
export async function testOnlineMap(p: Prefs) {
  const src = tiles(osm + "{z}/{x}/{y}.png", p, () => {}, true);
  const tile = src.getTile(9, 323, 158, 1, get("EPSG:3857")!)!;
  try {
    await new Promise<void>((ok, fail) => {
      const img = (tile as any).getImage() as HTMLImageElement;
      img.onload = () =>
        img.naturalWidth === 256 && img.naturalHeight === 256
          ? ok()
          : fail(Error("tile"));
      img.onerror = () => fail(Error("decode"));
      tile.load();
    });
  } finally {
    src.dispose();
  }
}
