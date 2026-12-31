import { boundingExtent } from "ol/extent";
import Feature from "ol/Feature";
import { GeoJSON, WKB } from "ol/format";
import ImageLayer from "ol/layer/Image";
import TileLayer from "ol/layer/Tile";
import { get, transformExtent } from "ol/proj";
import { register } from "ol/proj/proj4";
import ImageSource from "ol/source/Image";
import XYZ from "ol/source/XYZ";
import proj4 from "proj4";
import { ensureCRS } from "./projections";
import wasm from "sql.js/dist/sql-wasm.wasm?url";
import type { Overlay, XY } from "./domain";
import { ext, read, text } from "./files";
async function database(buf?: ArrayBuffer) {
  const SQL = (await import("sql.js")).default;
  return new (await SQL({ locateFile: () => wasm })).Database(
    buf ? new Uint8Array(buf) : undefined,
  );
}
export function known(crs: string) {
  if (get(crs)) return crs;
  if (crs.startsWith("EPSG:")) {
    ensureCRS(crs);
    register(proj4);
    return crs;
  }
  if (!crs.trim()) throw Error("Неизвестная система координат " + crs);
  const key =
    "LOCAL:" +
    Math.abs([...crs].reduce((a, c) => (a * 31 + c.charCodeAt(0)) | 0, 0));
  proj4.defs(key, crs);
  register(proj4);
  return key;
}
export async function gpkg(buffer: ArrayBuffer) {
  const db = await database(buffer),
    layers: { name: string; features: Feature[] }[] = [];
  try {
    const wkb = new WKB({ hex: false, ewkb: false });
    for (const [table, column, id, definition] of db.exec(
      "SELECT g.table_name,g.column_name,g.srs_id,s.definition FROM gpkg_geometry_columns g JOIN gpkg_spatial_ref_sys s ON s.srs_id=g.srs_id",
    )[0]?.values || []) {
      const key = "EPSG:" + id;
      let crs: string;
      try {
        crs = known(key);
      } catch {
        crs = known(String(definition));
      }
      const features: Feature[] = [];
      const stmt = db.prepare(
        'SELECT * FROM "' + String(table).replaceAll('"', '""') + '"',
      );
      while (stmt.step()) {
        const row = stmt.getAsObject(),
          blob = row[String(column)];
        if (
          !(blob instanceof Uint8Array) ||
          blob.length < 8 ||
          blob[0] !== 71 ||
          blob[1] !== 80 ||
          blob[3] & 16
        )
          continue;
        const offset = 8 + [0, 32, 48, 48, 64][(blob[3] >> 1) & 7];
        const f = wkb.readFeature(blob.slice(offset).buffer, {
          dataProjection: crs,
          featureProjection: "EPSG:3857",
        });
        delete row[String(column)];
        delete row.geometry;
        f.setProperties(row);
        features.push(f);
      }
      stmt.free();
      layers.push({ name: String(table), features });
    }
    if (!layers.length) throw Error("В GeoPackage нет векторных слоёв");
    return layers;
  } finally {
    db.close();
  }
}
export async function writePackage(data: any) {
  const db = await database();
  try {
    db.run(
      "PRAGMA application_id=1196444487; PRAGMA user_version=10300; CREATE TABLE gpkg_spatial_ref_sys(srs_name TEXT NOT NULL,srs_id INTEGER PRIMARY KEY,organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,definition TEXT NOT NULL,description TEXT); CREATE TABLE gpkg_contents(table_name TEXT PRIMARY KEY,data_type TEXT NOT NULL,identifier TEXT UNIQUE,description TEXT DEFAULT '',last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),min_x REAL,min_y REAL,max_x REAL,max_y REAL,srs_id INTEGER REFERENCES gpkg_spatial_ref_sys); CREATE TABLE gpkg_geometry_columns(table_name TEXT NOT NULL,column_name TEXT NOT NULL,geometry_type_name TEXT NOT NULL,srs_id INTEGER NOT NULL,z TINYINT NOT NULL,m TINYINT NOT NULL,PRIMARY KEY(table_name,column_name),UNIQUE(table_name));CREATE TABLE objects(fid INTEGER PRIMARY KEY AUTOINCREMENT,geom BLOB,name TEXT,description TEXT,category TEXT,object_number TEXT);",
    );
    db.run(
      "INSERT INTO gpkg_spatial_ref_sys VALUES ('Undefined Cartesian',-1,'NONE',-1,'undefined',''),('Undefined geographic',0,'NONE',0,'undefined',''),('WGS 84',4326,'EPSG',4326,?,'')",
      [
        'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]',
      ],
    );
    db.run(
      "INSERT INTO gpkg_contents(table_name,data_type,identifier,srs_id) VALUES('objects','features','objects',4326);INSERT INTO gpkg_geometry_columns VALUES('objects','geom','GEOMETRY',4326,0,0);BEGIN;",
    );
    const writer = new WKB({ hex: false, ewkb: false, geometryLayout: "XY" });
    const put = db.prepare(
      "INSERT INTO objects(geom,name,description,category,object_number) VALUES(?,?,?,?,?)",
    );
    for (const f of new GeoJSON().readFeatures(data)) {
      const raw = new Uint8Array(writer.writeGeometry(f.getGeometry()!) as any),
        buf = new Uint8Array(raw.length + 8);
      buf.set([71, 80, 0, 1, 230, 16, 0, 0]);
      buf.set(raw, 8);
      put.run([
        buf,
        ...["name", "description", "category", "object_number"].map((k) =>
          String(f.get(k) || ""),
        ),
      ]);
    }
    put.free();
    db.run("COMMIT;");
    return db.export();
  } finally {
    db.close();
  }
}
export async function mbtiles(buf: ArrayBuffer) {
  const db = await database(buf);
  const rows = Object.fromEntries(
    db.exec("SELECT name,value FROM metadata")[0]?.values || [],
  );
  const stmt = db.prepare(
    "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
  );
  const source = new XYZ({
    url: "local/{z}/{x}/{y}",
    minZoom: Number(rows.minzoom || 0),
    maxZoom: Number(rows.maxzoom || 22),
    tileLoadFunction(tile, url) {
      const [, z, x, y] = url.split("/").map(Number);
      const bytes = stmt.getAsObject([
        z,
        x,
        rows.scheme === "xyz" ? y : 2 ** z - y - 1,
      ]).tile_data;
      const img = (tile as any).getImage() as HTMLImageElement;
      if (bytes instanceof Uint8Array) {
        img.onload = img.onerror = () => URL.revokeObjectURL(img.src);
        img.src = URL.createObjectURL(new Blob([new Uint8Array(bytes)]));
      } else
        img.src = "data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=";
    },
  });
  return {
    layer: new TileLayer({ source }),
    extent: transformExtent(
      String(rows.bounds || "-180,-85,180,85")
        .split(",")
        .map(Number),
      "EPSG:4326",
      "EPSG:3857",
    ),
    close: () => {
      stmt.free();
      db.close();
    },
  };
}
export type Raster = {
  canvas: HTMLCanvasElement;
  affine?: number[];
  crs?: string;
  original: XY;
  region?: (
    box: number[],
    width: number,
    height: number,
  ) => Promise<HTMLCanvasElement>;
};
export function world(s: string) {
  const [a, d, b, e, x, y] = s
    .trim()
    .split(/\s+/)
    .map((v) => Number(v.replace(",", ".")));
  const values = [a, b, x - (a + b) / 2, d, e, y - (d + e) / 2];
  if (!values.every(Number.isFinite) || a * e === b * d)
    throw Error("Ошибка файла привязки");
  return values;
}
export async function decodeImage(
  buf: ArrayBuffer,
  path: string,
): Promise<Raster> {
  const canvas = document.createElement("canvas"),
    ctx = canvas.getContext("2d")!;
  if (["tif", "tiff"].includes(ext(path))) {
    const tiff = await (await import("geotiff")).fromArrayBuffer(buf),
      img = await tiff.getImage();
    const w = img.getWidth(),
      h = img.getHeight(),
      s = Math.min(1, 6144 / Math.max(w, h));
    if (w < 1 || h < 1) throw Error("Пустой растр");
    const dir = img.getFileDirectory();
    async function readPart(window: number[], width: number, height: number) {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d")!;
      const spec = {
        window,
        interleave: true as const,
        width: canvas.width,
        height: canvas.height,
      };
      const rgb = await img.readRGB(spec);
      const data = ctx.createImageData(canvas.width, canvas.height);
      const extras = Array.from(dir.getValue("ExtraSamples") || []) as number[];
      const index = extras.findIndex((v) => v === 1 || v === 2);
      const sample = img.getSamplesPerPixel() - extras.length + index;
      const alpha =
        index < 0
          ? undefined
          : await img.readRasters({ ...spec, samples: [sample] });
      const nodata = img.getGDALNoData();
      const gray =
        nodata !== null && img.getSamplesPerPixel() - extras.length === 1
          ? await img.readRasters({ ...spec, samples: [0] })
          : undefined;
      const toByte = (bits: number) => (bits === 16 ? 255 / 65535 : 1);
      const colorFactor =
        dir.getValue("PhotometricInterpretation") === 2
          ? toByte(img.getBitsPerSample(0))
          : 1;
      const maskFactor = alpha ? toByte(img.getBitsPerSample(sample)) : 1;
      for (let i = 0; i < canvas.width * canvas.height; i++) {
        let opacity = alpha ? alpha[i] * maskFactor : 255;
        if (gray && (gray[i] === nodata || Number.isNaN(gray[i]))) opacity = 0;
        for (let j = 0; j < 3; j++)
          data.data[4 * i + j] =
            rgb[3 * i + j] *
            colorFactor *
            (extras[index] === 1 && opacity > 0 ? 255 / opacity : 1);
        data.data[4 * i + 3] = opacity;
      }
      ctx.putImageData(data, 0, 0);
      return canvas;
    }
    // Limit the uncompressed input of each geotiff.js call, even on a zoomed-out view.
    async function region(box: number[], width: number, height: number) {
      const [x0, y0, x1, y1] = box;
      const nx = Math.ceil((x1 - x0) / 2048),
        ny = Math.ceil((y1 - y0) / 2048);
      if (nx * ny > 4096) throw Error("Слишком большой растр");
      if (nx * ny === 1) return readPart(box, width, height);
      const out = document.createElement("canvas");
      out.width = width;
      out.height = height;
      const ctx = out.getContext("2d")!;
      for (let j = 0; j < ny; j++)
        for (let i = 0; i < nx; i++) {
          const left = Math.round((i * width) / nx),
            right = Math.round(((i + 1) * width) / nx);
          const top = Math.round((j * height) / ny),
            bottom = Math.round(((j + 1) * height) / ny);
          if (left === right || top === bottom) continue;
          const srcX = (n: number) => x0 + Math.round((n * (x1 - x0)) / nx);
          const srcY = (n: number) => y0 + Math.round((n * (y1 - y0)) / ny);
          const tile = await readPart(
            [srcX(i), srcY(j), srcX(i + 1), srcY(j + 1)],
            right - left,
            bottom - top,
          );
          ctx.drawImage(tile, left, top);
          tile.width = 0;
        }
      return out;
    }
    const overview = await region(
      [0, 0, w, h],
      Math.max(1, Math.round(w * s)),
      Math.max(1, Math.round(h * s)),
    );
    const keys = img.getGeoKeys();
    const code = keys?.ProjectedCSTypeGeoKey || keys?.GeographicTypeGeoKey;
    let affine;
    try {
      const model = dir.getValue("ModelTransformation");
      if (model)
        affine = [model[0], model[1], model[3], model[4], model[5], model[7]];
      else {
        const [x, y] = img.getOrigin(),
          [dx, dy] = img.getResolution();
        const tie = dir.getValue("ModelTiepoint");
        affine = [
          dx,
          0,
          x - (tie?.[0] || 0) * dx,
          0,
          dy,
          y - (tie?.[1] || 0) * dy,
        ];
      }
      if (keys?.GTRasterTypeGeoKey === 2 && affine) {
        affine[2] -= (affine[0] + affine[1]) / 2;
        affine[5] -= (affine[3] + affine[4]) / 2;
      }
    } catch {}
    return {
      canvas: overview,
      region: s < 1 ? region : undefined,
      original: [w, h],
      affine,
      crs: code && code !== 32767 ? "EPSG:" + code : undefined,
    };
  }
  const image = await createImageBitmap(new Blob([buf]));
  canvas.width = image.width;
  canvas.height = image.height;
  ctx.drawImage(image, 0, 0);
  image.close();
  return { canvas, original: [canvas.width, canvas.height] };
}
export async function binding(path: string, files: string[]) {
  const image = await decodeImage(await read(path), path);
  const stem = path.replace(/\.[^.]+$/, "");
  async function side(suffix: string) {
    const name = stem + "." + suffix;
    const explicit = files.find((f) => f.toLowerCase() === name.toLowerCase());
    try {
      return text(await read(explicit || name, explicit ? undefined : path));
    } catch {
      return "";
    }
  }
  if (!image.affine)
    for (const e of [
      ext(path) === "png" ? "pgw" : ext(path).startsWith("t") ? "tfw" : "jgw",
      ext(path) + "w",
      "wld",
    ]) {
      const w = await side(e);
      if (w) {
        image.affine = world(w);
        break;
      }
    }
  if (!image.crs) image.crs = (await side("prj")).trim();
  if (
    image.crs?.includes("3857") &&
    /AUTHORITY\[\s*"EPSG"\s*,\s*"3857"\s*\]\s*\]$/i.test(image.crs)
  )
    image.crs = "EPSG:3857";
  return image;
}
export function affineFit(pairs: number[][]) {
  if (pairs.length < 3) throw Error("Нужны минимум три контрольные точки");
  const [cu, cv, cx, cy] = [0, 1, 2, 3].map(
    (i) => pairs.reduce((s, p) => s + p[i], 0) / pairs.length,
  );
  const span = pairs.reduce(
    (s, p) => Math.max(s, Math.abs(p[0] - cu), Math.abs(p[1] - cv)),
    0,
  );
  if (!span || !pairs.every((r) => r.slice(0, 4).every(Number.isFinite)))
    throw Error("Проверьте координаты");
  const m = Array.from({ length: 3 }, () => Array(5).fill(0));
  for (const [u, v, x, y] of pairs) {
    const row = [(u - cu) / span, (v - cv) / span, 1, x - cx, y - cy];
    m.forEach((a, i) => row.forEach((b, j) => (a[j] += row[i] * b)));
  }
  for (let c = 0; c < 3; c++) {
    let n = c;
    for (let i = c + 1; i < 3; i++)
      if (Math.abs(m[i][c]) > Math.abs(m[n][c])) n = i;
    [m[n], m[c]] = [m[c], m[n]];
    if (Math.abs(m[c][c]) < 1e-10) throw Error("Точки лежат на прямой");
    m[c] = m[c].map((k) => k / m[c][c]);
    for (let i = 0; i < 3; i++)
      if (i !== c) m[i] = m[i].map((k, j) => k - m[i][c] * m[c][j]);
  }
  return [3, 4].flatMap((k) => {
    const a = m[0][k] / span,
      b = m[1][k] / span;
    return [a, b, (k === 3 ? cx : cy) + m[2][k] - a * cu - b * cv];
  });
}
export function imageLayer(image: Raster, ref: Overlay) {
  const [a, b, c, d, e, f] = ref.affine!,
    crs = known(ref.crs!),
    [w, h] = image.original;
  if (
    ![a, b, c, d, e, f].every(Number.isFinite) ||
    !Number.isFinite(a * e - d * b) ||
    a * e === d * b
  )
    throw Error("Проверьте параметры привязки");
  const bounds = boundingExtent(
    [
      [0, 0],
      [w, 0],
      [w, h],
      [0, h],
    ].map(([x, y]) => [a * x + b * y + c, d * x + e * y + f]),
  );
  const extent = transformExtent(bounds, crs, "EPSG:3857", 8);
  if (!extent.every(Number.isFinite))
    throw Error("Не удалось определить границы карты");
  const source = new ImageSource({
    projection: crs,
    loader: async (box, res, pixel) => {
      const canvas = document.createElement("canvas");
      const k = pixel / res;
      canvas.width = Math.max(1, Math.round((box[2] - box[0]) * k));
      canvas.height = Math.max(1, Math.round((box[3] - box[1]) * k));
      if (canvas.width * canvas.height > 64000000)
        throw Error("Слишком большая область карты");
      const ctx = canvas.getContext("2d")!;
      ctx.setTransform(
        a * k,
        -d * k,
        b * k,
        -e * k,
        (c - box[0]) * k,
        (box[3] - f) * k,
      );
      const scale = Math.min(1, Math.hypot(a, d) * k, Math.hypot(b, e) * k);
      if (!image.region || scale <= image.canvas.width / w) {
        ctx.drawImage(image.canvas, 0, 0, w, h);
        return canvas;
      }
      const inv = ctx.getTransform().inverse();
      const [l, t, r, bottom] = boundingExtent(
        [
          [0, 0],
          [canvas.width, 0],
          [0, canvas.height],
          [canvas.width, canvas.height],
        ].map(([x, y]) => {
          const pt = inv.transformPoint({ x, y });
          return [pt.x, pt.y];
        }),
      );
      const x = Math.max(0, Math.floor(l) - 1),
        y = Math.max(0, Math.floor(t) - 1);
      const right = Math.min(w, Math.ceil(r) + 1),
        end = Math.min(h, Math.ceil(bottom) + 1);
      if (x >= right || y >= end) return canvas;
      const ratio = Math.min(scale, 6144 / Math.max(right - x, end - y));
      const part = await image.region(
        [x, y, right, end],
        Math.max(1, Math.ceil((right - x) * ratio)),
        Math.max(1, Math.ceil((end - y) * ratio)),
      );
      ctx.drawImage(part, x, y, right - x, end - y);
      return canvas;
    },
  });
  return {
    layer: new ImageLayer({
      source,
      extent,
      opacity: ref.opacity,
      visible: ref.visible,
    }),
    extent,
  };
}
