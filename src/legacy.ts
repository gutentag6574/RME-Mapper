import { lookup, validateTemplate, type Prefs } from "./domain";
import { fields } from "./exchange";

type Settings = Record<string, string>;
export type Preset = {
  name: string;
  crs: string;
  encoding: string;
  delimiter: string;
  fields: Record<string, string>;
  header?: number;
};
export function legacyData(
  raw: Settings,
  existing: Preset[],
  sources: Prefs["sources"],
) {
  const changes: Partial<Prefs> = {};
  const bool = (
    k: string,
    prop:
      | "points"
      | "zones"
      | "scale"
      | "grid"
      | "properties"
      | "navigator"
      | "showTools"
      | "statusBar"
      | "pointsBottom"
      | "autoProperties",
  ) => {
    if (/^(0|1|true|false)$/i.test(raw[k]))
      changes[prop] = /^(1|true)$/i.test(raw[k]);
  };
  bool("show_points_visible", "points");
  bool("left_panel_visible", "navigator");
  bool("right_panel_visible", "properties");
  bool("toolbar_visible", "showTools");
  bool("statusbar_visible", "statusBar");
  bool("points_bottom", "pointsBottom");
  bool("auto_properties", "autoProperties");
  try {
    const defaults = JSON.parse(raw.defaults || "{}");
    if (lookup.has(defaults.symbol)) changes.defaultSymbol = defaults.symbol;
    if (Number.isFinite(defaults.size))
      changes.size = Math.max(4, Math.min(50, defaults.size));
    if (
      typeof defaults.color === "string" &&
      /^#[a-f0-9]{6}$/i.test(defaults.color)
    )
      changes.color = defaults.color;
    if (typeof defaults.zone_enabled === "boolean")
      changes.defaultZone = defaults.zone_enabled;
    if (Number.isFinite(defaults.radius_m))
      changes.defaultRadius = Math.max(
        0,
        Math.min(10000000, defaults.radius_m),
      );
  } catch {
    /* Ignore malformed optional style without dropping the other settings. */
  }
  bool("show_zones_visible", "zones");
  bool("show_scale_indicator", "scale");
  bool("show_coordinate_grid", "grid");
  if (["ru", "en"].includes(raw.language)) changes.lang = raw.language;
  if (["m", "km", "auto"].includes(raw.distance_unit))
    changes.units = raw.distance_unit;
  if (["hidden", "all", "selected"].includes(raw.point_labels_mode)) {
    changes.labels = raw.point_labels_mode !== "hidden";
    changes.selectedLabels = raw.point_labels_mode === "selected";
  }
  if (["name", "number", "number_name"].includes(raw.point_label_content))
    changes.markerLabel =
      raw.point_label_content === "number_name"
        ? "both"
        : raw.point_label_content;
  if (raw.startup_behavior)
    changes.restoreLast = raw.startup_behavior === "restore_last_project";
  if (Number(raw.timeout_sec) >= 5 && Number(raw.timeout_sec) <= 120)
    changes.timeout = Number(raw.timeout_sec);
  const mb = Number(raw.cache_max_mb);
  if (Number.isInteger(mb) && mb >= 0 && mb <= 100000) changes.cacheMB = mb;
  const presets: Preset[] = [];
  let skipped = 0;
  try {
    for (const item of JSON.parse(raw.mapping_presets || "[]")) {
      const name = typeof item?.name === "string" ? item.name.trim() : "";
      const map = item?.column_mapping;
      if (
        !name ||
        !map ||
        typeof map !== "object" ||
        [...existing, ...presets].some((p) => p.name === name)
      ) {
        skipped++;
        continue;
      }
      const mapped: Record<string, string> = {};
      const alias: Record<string, string> = {
        x: "longitude",
        y: "latitude",
        radius: "radius_m",
        marker_opacity: "opacity",
      };
      for (const [key, value] of Object.entries(map)) {
        const k = alias[key] || key;
        if (
          Object.hasOwn(fields, k) &&
          typeof value === "string" &&
          value.trim()
        )
          mapped[k] = value;
      }
      if (!(
        (mapped.latitude && mapped.longitude) ||
        (mapped.lat_deg && mapped.lon_deg)
      )) {
        skipped++;
        continue;
      }
      const crs =
        typeof item.source_crs === "string" && item.source_crs
          ? item.source_crs
          : "EPSG:4326";
      presets.push({
        name,
        fields: mapped,
        header: Math.max(1, Math.floor(+item.header_row) || 1),
        encoding: /1251/.test(item.encoding) ? "windows-1251" : "utf-8",
        delimiter: [",", ";", "\t", " "].includes(item.delimiter)
          ? item.delimiter
          : "",
        crs: mapped.lat_deg ? "EPSG:4326" : crs,
      });
    }
  } catch {
    skipped++;
  }
  const added: Prefs["sources"] = [];
  try {
    for (const s of JSON.parse(raw.custom_providers || "[]")) {
      if (
        !/^custom_[A-Za-z0-9_-]+$/.test(s?.id) ||
        typeof s.url_template !== "string" ||
        !validateTemplate(s.url_template) ||
        [...sources, ...added].some((v) => v.id === s.id)
      ) {
        skipped++;
        continue;
      }
      added.push({
        id: s.id,
        name: String(s.display_name || s.name || s.id),
        credit: String(s.attribution || ""),
        url: s.url_template,
      });
    }
  } catch {
    skipped++;
  }
  if (added.length) changes.sources = sources.concat(added);
  return { changes, presets, skipped, added };
}
