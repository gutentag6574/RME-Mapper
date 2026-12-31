import { invoke, isTauri } from "@tauri-apps/api/core";
import type { Project } from "./domain";
export const desktop = isTauri();
let legacyResource: Promise<ArrayBuffer> | undefined;
export function legacyMap() {
  return (legacyResource ??= (async () => {
    for (let attempt = 0; ; attempt++) {
      try {
        const response = await fetch("/mari.gpkg");
        if (!response.ok) throw Error("GeoPackage · " + response.status);
        return await response.arrayBuffer();
      } catch (error) {
        if (attempt) {
          legacyResource = undefined;
          throw error;
        }
      }
    }
  })());
}
export const base = (name: string) => name.split(/[\\/]/).at(-1)!;
export const ext = (path: string) =>
  base(path).split(".").at(-1)!.toLowerCase();
export const projectExt = ["gpmap", "rmeproject"];
export const rasterExt = ["png", "jpg", "jpeg", "tif", "tiff", "webp"];
export const auxExt = [
  "pgw",
  "jgw",
  "wld",
  "tfw",
  "pngw",
  "jpegw",
  "jpgw",
  "tiffw",
  "tifw",
  "prj",
];
export const mapsExt = [...rasterExt, "gpkg", "mbtiles", ...auxExt];
export const vectorExt = [
  "csv",
  "tsv",
  "txt",
  "xlsx",
  "gpx",
  "kml",
  "kmz",
  "geojson",
  "json",
  "shp",
  "dbf",
  "shx",
  "prj",
  "zip",
];
const webFiles = new Map<string, File>();
export function stash(files: File[]) {
  return files.map((f) => {
    webFiles.set(f.name, f);
    return f.name;
  });
}
export async function choose(
  extensions: string[],
  multiple = false,
): Promise<string[]> {
  if (desktop) return invoke("choose", { extensions, multiple });
  return new Promise((resolve) => {
    const el = document.createElement("input");
    el.type = "file";
    el.accept = extensions.map((e) => "." + e).join(",");
    el.multiple = multiple;
    el.onchange = () => resolve(stash(Array.from(el.files || [])));
    el.oncancel = () => resolve([]);
    el.click();
  });
}
export async function read(
  path: string,
  relativeTo?: string,
): Promise<ArrayBuffer> {
  if (desktop)
    return invoke("read_file", { path, relativeTo: relativeTo || null });
  const f = webFiles.get(base(path));
  if (!f) throw Error("Выберите файл " + base(path));
  return f.arrayBuffer();
}
export const text = (bytes: ArrayBuffer) => new TextDecoder().decode(bytes);
export function b64(bytes: Uint8Array) {
  let raw = "";
  for (let i = 0; i < bytes.length; i += 32000)
    raw += String.fromCharCode(...bytes.subarray(i, i + 32000));
  return btoa(raw);
}
export async function save(
  name: string,
  content: Uint8Array | string,
  current?: string,
  origin?: string,
): Promise<string | null> {
  const binary = typeof content !== "string";
  if (desktop)
    return invoke("save_file", {
      name,
      body: binary ? b64(content) : content,
      binary,
      current: current || null,
      origin: origin || null,
    });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([binary ? new Uint8Array(content) : content]),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  return name;
}
export async function recovery(
  op: string,
  data?: string,
): Promise<string | null> {
  if (desktop) return invoke("recovery", { op, data: data || null });
  if (op === "write") localStorage.setItem("pending", data!);
  if (op === "clear") localStorage.removeItem("pending");
  return localStorage.getItem("pending");
}
export const encode = (doc: Project) => JSON.stringify(doc, null, 2);
export async function pack(doc: Project, name: string, source?: string) {
  const { zipSync, strToU8 } = await import("fflate");
  const p = structuredClone(doc),
    files: Record<string, Uint8Array> = {},
    refs = new Map<string, string>();
  async function add(path: string) {
    if (!path) return path;
    if (refs.has(path)) return refs.get(path)!;
    let buffer: ArrayBuffer;
    try {
      buffer = await read(path);
    } catch {
      buffer = await read(path, source);
    }
    const key = "files/" + refs.size + "-" + base(path);
    files[key] = new Uint8Array(buffer);
    refs.set(path, key);
    return key;
  }
  if (p.map.map_id === "mari_el") {
    files["mari.gpkg"] = new Uint8Array(await legacyMap());
    p.map.relative_path = "mari.gpkg";
  } else if (p.map.relative_path)
    p.map.relative_path = await add(p.map.relative_path);
  for (const o of p.map.raster_overlays) o.path = await add(o.path);
  for (const pt of [...p.points, ...p.map.annotations]) {
    const a = [];
    for (const path of pt.attachments || []) a.push(await add(path));
    pt.attachments = a;
  }
  files["project.gpmap"] = strToU8(encode(p));
  return save(name + ".zip", zipSync(files, { level: 3 }));
}
export function localImage(bytes: ArrayBuffer, ext: string) {
  return (
    "data:image/" +
    (ext === "jpg" ? "jpeg" : ext) +
    ";base64," +
    b64(new Uint8Array(bytes))
  );
}
export async function customIcon(path: string) {
  const buf = await read(path);
  if (buf.byteLength > 4 * 1024 * 1024) throw Error("Максимум 4 МБ");
  if (
    ext(path) === "svg" &&
    /<(?:script|image|!doctype|!entity)|href\s*=/i.test(text(buf))
  )
    throw Error("Выберите автономный SVG");
  const img = new Image();
  img.src = localImage(buf, ext(path) === "svg" ? "svg+xml" : ext(path));
  await img.decode();
  const c = document.createElement("canvas");
  c.width = c.height = 96;
  const s = 96 / Math.max(img.width, img.height);
  c.getContext("2d")!.drawImage(
    img,
    (96 - img.width * s) / 2,
    (96 - img.height * s) / 2,
    img.width * s,
    img.height * s,
  );
  return "png:" + c.toDataURL().split(",")[1];
}
