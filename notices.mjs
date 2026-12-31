import fs from "node:fs";
import path from "node:path";
const notes = [
  "GeoPoint Mapper 2",
  "CRS definitions derived using PROJ / pyproj and EPSG Geodetic Parameter Dataset © IOGP. Converted to PROJ strings, not authoritative definitions. https://epsg.org/terms-of-use.html · https://proj.org/",
  "Встроенная карта Марий Эл использует данные © OpenStreetMap contributors (ODbL). https://www.openstreetmap.org/copyright",
  "WebView2Loader.dll — Microsoft Edge WebView2 SDK. https://developer.microsoft.com/microsoft-edge/webview2/",
  "Зависимости и тексты лицензий поставщиков, включённые в пакеты.",
];
const known = new Set();
function license(dir, info) {
  if (!fs.existsSync(dir) || known.has(info)) return;
  known.add(info);
  notes.push("\n" + "=".repeat(68) + "\n" + info);
  for (const f of fs
    .readdirSync(dir)
    .filter((name) =>
      /^(license|licence|notice|copyright)([-_.][a-z0-9._-]+)?$/i.test(name),
    )) {
    const file = path.join(dir, f);
    if (fs.statSync(file).isFile()) notes.push(fs.readFileSync(file, "utf8"));
  }
}
for (const [dir, entry] of Object.entries(
  JSON.parse(fs.readFileSync("package-lock.json", "utf8")).packages,
)) {
  if (!dir || entry.dev) continue;
  license(
    dir,
    dir.split("node_modules/").pop() +
      " " +
      entry.version +
      " · " +
      (entry.license || "npm"),
  );
}
const root = path.join(
  process.env.CARGO_HOME || path.join(process.env.USERPROFILE, ".cargo"),
  "registry",
  "src",
);
if (fs.existsSync(root))
  for (const index of fs.readdirSync(root)) {
    for (const m of fs
      .readFileSync("src-tauri/Cargo.lock", "utf8")
      .matchAll(/name = "([^"]+)"\s+version = "([^"]+)"/g)) {
      const dir = path.join(root, index, m[1] + "-" + m[2]);
      if (fs.existsSync(dir)) {
        const meta = fs.readFileSync(path.join(dir, "Cargo.toml"), "utf8");
        license(
          dir,
          m[1] +
            " " +
            m[2] +
            " · " +
            (meta.match(/^license = "(.+)"/m)?.[1] || "crates.io"),
        );
      }
    }
  }
fs.writeFileSync("NOTICE.txt", notes.join("\n"), "utf8");
