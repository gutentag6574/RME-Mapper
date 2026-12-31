import { useId } from "react";
import proj4 from "proj4";
import entries from "./projections.json";
const database: Record<string, string[]> = entries;
const choices = Object.entries(database).map(([id, [label]]) => ({
  id: "EPSG:" + id,
  label,
}));
export function ensureCRS(name: string) {
  if (name.startsWith("EPSG:") && !proj4.defs(name)) {
    const data = database[name.slice(5)];
    if (!data) throw Error("Неизвестная система координат " + name);
    new proj4.Proj(data[1]);
    proj4.defs(name, data[1]);
  }
  return name;
}
export function CRSField({
  value,
  set,
  display = false,
}: {
  value: string;
  set: (v: string) => void;
  display?: boolean;
}) {
  const id = useId();
  const key = value.toLowerCase(),
    all =
      key === "" || ["DD", "DMS"].includes(value) || !!database[value.slice(5)];
  const found = choices
    .filter((o) =>
      all
        ? ["EPSG:3857", "EPSG:4326", "EPSG:32638", "EPSG:28408"].includes(o.id)
        : o.id.toLowerCase().includes(key) ||
          o.label.toLowerCase().includes(key),
    )
    .slice(0, 80);
  return (
    <>
      <input
        list={id}
        placeholder="EPSG, WKT, PROJ"
        value={value}
        onChange={(e) => {
          const s = e.target.value;
          set(/^epsg:/i.test(s) ? s.toUpperCase() : s);
        }}
        onFocus={(e) => e.target.select()}
        onBlur={() => {
          if (/^\d+$/.test(value)) set("EPSG:" + value);
        }}
      />
      <datalist id={id}>
        {display && (
          <>
            <option value="DD">Decimal degrees</option>
            <option value="DMS">DMS</option>
          </>
        )}
        {found.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </datalist>
    </>
  );
}
