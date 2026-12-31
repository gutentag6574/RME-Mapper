import { tr, setLanguage, translatedLabel, language } from "./language";
import { testOnlineMap, resizeCache } from "./tiles";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWindow } from "@tauri-apps/api/window";
import {
  booleanPointInPolygon,
  convex,
  featureCollection,
  kinks,
  point as turfPoint,
  polygon as turfPolygon,
} from "@turf/turf";
import {
  ArrowDown,
  Copy as RestoreIcon,
  ArrowUp,
  Bookmark,
  ChartColumn,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Circle,
  Clipboard,
  Copy,
  Download,
  Ellipsis,
  Eye,
  EyeOff,
  FileArchive,
  FileInput,
  FileOutput,
  FilePlus2,
  Files,
  Focus,
  FolderOpen,
  FolderPlus,
  Globe2,
  Grid2x2,
  History,
  ImagePlus,
  Info,
  Lasso,
  ListFilter,
  LocateFixed,
  Lock,
  Magnet,
  Map as MapIcon,
  MapPin,
  MapPinPlus,
  MapPinned,
  Maximize,
  Maximize2,
  Minimize2,
  Minus,
  Moon,
  Mountain,
  MousePointer2,
  Move,
  MoveUpRight,
  Navigation,
  PanelLeft,
  PenTool,
  Pencil,
  Plus,
  Redo2,
  RefreshCcw,
  Route,
  Rows3,
  Ruler,
  Save,
  Scaling,
  Scan,
  Search,
  Settings,
  Shapes,
  SlidersHorizontal,
  Square,
  SquareDashed,
  Sun,
  Table2,
  Trash2,
  Triangle,
  Type,
  Undo2,
  Unlock,
  Upload,
  Waypoints,
  X,
} from "lucide-react";
import { transformExtent } from "ol/proj";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Atlas, type Events } from "./atlas";
import { Customize, Updates, versionCheck } from "./customize";
import {
  blank,
  channels,
  circle,
  coord,
  coords,
  destination,
  dist,
  duplicates,
  fmt,
  isPoint,
  leg,
  lookup,
  marker,
  metrics,
  parseCoords,
  parseProject,
  point,
  providers as builtins,
  attribution,
  rgb,
  ring,
  setShape,
  settingsDefault,
  shape,
  summary,
  survey,
  tools,
  transform,
  uid,
  valid,
  vertices,
  type AnyObj,
  type Group,
  type Overlay,
  type Prefs,
  type Project,
  type Shape,
  type XY,
} from "./domain";
import { legacyData } from "./legacy";
import { NumberBox } from "./forms";
import { CRSField } from "./projections";
import {
  defaults,
  exportColumns,
  exportData,
  vector,
  type Batch,
} from "./exchange";
import {
  auxExt,
  base,
  choose,
  desktop,
  encode,
  ext,
  mapsExt,
  pack,
  projectExt,
  rasterExt,
  read,
  recovery,
  save,
  stash,
  text,
  vectorExt,
} from "./files";
import {
  Binding,
  Dialog,
  Editor,
  Importer,
  Settings as Preferences,
  SymbolView,
  Tabs,
  Tick,
} from "./forms";
import { Offline } from "./offline";
import { known, binding, decodeImage, imageLayer, type Raster } from "./raster";
import { LayoutOptions, keepLayout, options, sheet } from "./layout";
import "./ui.css";

const modes: Record<string, any> = {
  pan: MousePointer2,
  add: MapPinPlus,
  quick: MapPinned,
  distance: Ruler,
  area: Scaling,
  select: SquareDashed,
  lasso: Lasso,
  line: Waypoints,
  polygon: Triangle,
  route: Route,
  rectangle: Square,
  circle: Circle,
  arrow: MoveUpRight,
  text: Type,
  free: Pencil,
};
type Command = [string, any, () => any, boolean?, string?];
const filename = (s: string) => base(s).replace(/\.[^.]+$/, "");
const fmtName = (s: string) =>
  s
    .replace(/[<>:"/\\|?*]+/g, "-")
    .trim()
    .slice(0, 90) || "Проект";
const preset = () => {
  try {
    return {
      ...settingsDefault,
      ...JSON.parse(localStorage.getItem("prefs") || "{}"),
    };
  } catch {
    return settingsDefault;
  }
};
function App() {
  const [maps, rememberMaps] = useState<string[]>([]);
  const [recent, rememberRecent] = useState<string[]>([]);
  const [maximized, maximize] = useState(false);
  useEffect(() => {
    if (!desktop) return;
    const w = getCurrentWindow();
    const state = () =>
      void w
        .isMaximized()
        .then(maximize)
        .catch(() => {});
    state();
    const off = w.onResized(state);
    return () => {
      void off.then((f) => f());
    };
  }, []);
  const [generation, nextGeneration] = useState(0);
  const [doc, put] = useState<Project>(blank),
    [home, launch] = useState(true),
    [source, file] = useState(""),
    [target, written] = useState(""),
    [name, title] = useState("");
  const [prefs, settings] = useState<Prefs>(preset),
    [selected, select] = useState<string[]>([]),
    [tool, mode] = useState("pan");
  const providers: Record<string, string> = {
    ...builtins,
    ...Object.fromEntries(prefs.sources.map((s) => [s.id, s.name])),
  };
  const [focus, full] = useState(false),
    side = prefs.navigator,
    [tab, show] = useState("Объекты"),
    [rows, table] = useState(false),
    [search, query] = useState(""),
    [category, chooseCategory] = useState(""),
    [filter, restrict] = useState("*"),
    [folder, subfolder] = useState(""),
    [sort, order] = useState(""),
    [page, turn] = useState(0);
  const [popup, open] = useState<any>(null),
    [menu, pop] = useState<{ x: number; y: number; items: Command[] } | null>(
      null,
    );
  const [cursor, status] = useState({ xy: [0, 0], scale: 0, zoom: 1 }),
    [progress, measure] = useState(""),
    [message, notify] = useState(""),
    [busy, wait] = useState(""),
    [layers, layerNames] = useState<string[]>([]),
    [split, compare] = useState(100);
  const [history, remember] = useState<{
    undo: [Project, string][];
    redo: [Project, string][];
  }>({ undo: [], redo: [] });
  const [saved, clean] = useState(doc);
  const dirty = doc !== saved;
  const viewport = useRef<HTMLDivElement>(null),
    map = useRef<Atlas>(null),
    events = useRef<Events>(null),
    clip = useRef<AnyObj[]>([]),
    styleClip = useRef<{ point: boolean; style: Record<string, any> } | null>(
      null,
    ),
    timer = useRef(0),
    reopen = useRef(false),
    tasks = useRef(Promise.resolve()),
    last = useRef<any>(null);
  const all = useMemo<AnyObj[]>(
      () => [...doc.points, ...doc.map.annotations],
      [doc],
    ),
    byId = useMemo(() => new Map(all.map((p) => [p.id, p])), [all]);
  const chosen = selected.map((id) => byId.get(id)).filter(Boolean) as AnyObj[],
    one = chosen.length === 1 ? chosen[0] : null;
  const m = doc.map,
    selectedPoints = chosen.filter(isPoint);
  const visible = useMemo(
    () =>
      all
        .filter((o) => {
          if (category && (!isPoint(o) || o.category !== category))
            return false;
          if (filter !== "*" && (!isPoint(o) || (o.group_id || "") !== filter))
            return false;
          if (folder && (isPoint(o) || o.folder !== folder)) return false;
          return (
            !search ||
            [o.name, o.object_number, o.category, o.description, o.folder]
              .join(" ")
              .toLowerCase()
              .includes(search.toLowerCase())
          );
        })
        .sort((a, b) =>
          sort
            ? String(a[sort]).localeCompare(String(b[sort]), "ru", {
                numeric: true,
              })
            : 0,
        ),
    [all, filter, folder, search, sort, category],
  );
  const categories = useMemo(
    () =>
      [...new Set(doc.points.map((p) => p.category).filter(Boolean))].sort(),
    [doc.points],
  );
  const displayed = visible.filter(isPoint);
  setLanguage(prefs.lang);
  const dark =
    prefs.theme === "dark" ||
    (prefs.theme === "auto" &&
      matchMedia("(prefers-color-scheme:dark)").matches);
  function toast(v: unknown) {
    window.clearTimeout(timer.current);
    notify(translatedLabel(String(v).replace(/^Error: /, "")));
    timer.current = window.setTimeout(() => notify(""), 5500);
  }
  function run(fn: () => any) {
    pop(null);
    try {
      const p = fn();
      if (p?.catch) p.catch(toast);
    } catch (e) {
      toast(e);
    }
  }
  function close() {
    open(null);
  }
  function pref(change: Partial<Prefs>) {
    const p = { ...prefs, ...change };
    if (prefs.cacheMB !== p.cacheMB) void resizeCache(p.cacheMB);
    settings(p);
    localStorage.setItem(
      "prefs",
      JSON.stringify({ ...p, key: "", tokens: {} }),
    );
  }
  function panel(navigator: boolean) {
    pref({ navigator });
  }
  function chooseTool(k: string) {
    mode(k);
    pop(null);
  }
  function commit(next: Project, label: string) {
    if (next.points.length > 100000) {
      toast("Превышено ограничение в 100 000 точек");
      return false;
    }
    const used = new Set();
    for (const o of [...next.points, ...next.map.annotations]) {
      if (
        !o.id ||
        used.has(o.id) ||
        !(isPoint(o)
          ? valid(coord(o))
          : o.coordinates.length >= (o.kind === "text" ? 1 : ring(o) ? 3 : 2) &&
            o.coordinates.every(valid))
      ) {
        toast("Проверьте координаты и количество вершин");
        map.current?.render(doc, prefs, selected);
        return false;
      }
      used.add(o.id);
    }
    remember({ undo: [...history.undo.slice(-49), [doc, label]], redo: [] });
    put(next);
    return true;
  }
  function patchMap(changes: Partial<Project["map"]>, label: string) {
    return commit({ ...doc, map: { ...m, ...changes } }, label);
  }
  function undo(reverse = false) {
    const stack = reverse ? history.redo : history.undo;
    if (!stack.length) return;
    const [next, label] = stack.at(-1)!;
    const entry: [Project, string] = [doc, label];
    remember(
      reverse
        ? { undo: [...history.undo, entry], redo: stack.slice(0, -1) }
        : { undo: stack.slice(0, -1), redo: [...history.redo, entry] },
    );
    put(next);
    select([]);
    map.current?.reset();
    toast((reverse ? "Повторено · " : "Отменено · ") + label);
  }
  function change(items: AnyObj[], label: string, unlock = false) {
    const changes = new Map(items.map((a) => [a.id, a]));
    const replace = <T extends AnyObj>(o: T): T =>
      changes.has(o.id) && (!o.locked || unlock) ? (changes.get(o.id) as T) : o;
    return commit(
      {
        ...doc,
        points: doc.points.map(replace),
        map: { ...m, annotations: m.annotations.map(replace) },
      },
      label,
    );
  }
  function add(
    items: AnyObj[],
    label: string,
    zoom = false,
    groups = doc.groups,
  ) {
    if (!items.length) return;
    if (
      commit(
        {
          ...doc,
          groups,
          points: doc.points.concat(items.filter(isPoint)),
          map: {
            ...m,
            annotations: m.annotations.concat(
              items.filter((o) => !isPoint(o)) as Shape[],
            ),
          },
        },
        label,
      )
    ) {
      select(items.slice(0, 1000).map((o) => o.id));
      show("Объекты");
      query("");
      restrict("*");
      chooseCategory("");
      subfolder("");
      turn(0);
      if (zoom)
        window.setTimeout(
          () => map.current?.fit(map.current.objects.getExtent()!),
          100,
        );
    }
  }
  function remove(items: AnyObj[]) {
    const ids = new Set(items.filter((o) => !o.locked).map((o) => o.id));
    if (!ids.size) return toast("Выберите незаблокированные объекты");
    open({
      type: "confirm",
      title: "Удалить объекты?",
      body: "Будет удалено: " + ids.size + ". Действие можно отменить.",
      action: "Удалить",
      go: () => {
        commit(
          {
            ...doc,
            points: doc.points.filter((p) => !ids.has(p.id)),
            map: {
              ...m,
              annotations: m.annotations.filter((o) => !ids.has(o.id)),
            },
          },
          "Удаление",
        );
        select([]);
      },
    });
  }
  function copy(items: AnyObj[]) {
    clip.current = structuredClone(items);
    toast("Скопировано · " + items.length);
  }
  function paste(items = clip.current) {
    if (!items.length) return toast("Сначала скопируйте объекты");
    const shifted = (xy: XY) => destination(xy, 135, (cursor.scale || 1) * 20);
    add(
      items.map((o) => {
        const common = { id: uid(), name: o.name + " · копия", locked: false };
        if (isPoint(o)) {
          const [longitude, latitude] = shifted(coord(o));
          return {
            ...o,
            ...common,
            longitude,
            latitude,
            group_id: doc.groups.some((g) => g.id === o.group_id)
              ? o.group_id
              : null,
          };
        }
        return { ...o, ...common, coordinates: o.coordinates.map(shifted) };
      }),
      "Копирование",
    );
  }
  function ask(
    title: string,
    fields: Record<string, string>,
    done: (inputs: Record<string, string>) => any,
  ) {
    open({ type: "ask", title, fields, done });
  }
  function edit(o: AnyObj, fresh = false, bulk = false, firstTab = "Основное") {
    if (o.locked && !fresh) return toast("Сначала разблокируйте объект");
    open({ type: "edit", obj: o, fresh, bulk, firstTab });
  }
  function saveEdit(o: AnyObj, fields: Record<string, any>) {
    if (!isPoint(o)) {
      if (
        !o.coordinates.every(valid) ||
        o.coordinates.length < (o.kind === "text" ? 1 : ring(o) ? 3 : 2)
      )
        return open({ ...popup, warning: "Проверьте вершины" });
      if (
        o.kind === "polygon" &&
        kinks(turfPolygon([vertices(o)])).features.length
      )
        return window.alert("Стороны полигона пересекаются");
    }
    if (popup.bulk)
      change(
        chosen
          .filter((p) => isPoint(o) === isPoint(p) && !p.locked)
          .map((p) => ({ ...p, ...fields })),
        "Групповое изменение",
      );
    else if (popup.fresh) add([o], "Добавление");
    else change([o], "Свойства");
    close();
    mode("pan");
    map.current?.reset();
  }
  function newPoint(xy: XY, quick = false) {
    const taken = new Set(doc.points.map((p) => p.object_number));
    let n = prefs.start || 1;
    while (taken.has(String(n))) n++;
    const o = point(xy, tr(prefs.quick) + " " + n, {
      object_number: String(n),
      size: prefs.size,
      zone_enabled: prefs.defaultZone,
      radius_m: prefs.defaultRadius,
      ...channels(prefs.color),
      ...setShape(prefs.defaultSymbol),
      group_id: filter === "*" ? null : filter || null,
    });
    if (quick) add([o], "Быстрая точка");
    else edit(o, true);
  }
  function fresh(next: Project, location = "", modified = false) {
    nextGeneration((i) => i + 1);
    map.current?.reset();
    map.current?.overlayCache.clear();
    reopen.current = true;
    launch(false);
    file(location);
    written("");
    title(location ? filename(location) : "");
    put(next);
    clean(modified ? blank() : next);
    select([]);
    remember({ undo: [], redo: [] });
    query("");
    restrict("*");
    chooseCategory("");
    subfolder("");
    turn(0);
    mode("pan");
    close();
    show("Объекты");
    layerNames([]);
    compare(100);
  }
  function guard(fn: () => any) {
    if (!dirty) {
      run(fn);
      return;
    }
    open({ type: "guard", go: fn });
  }
  function offerNew() {
    guard(() => {
      const next = blank(prefs.provider);
      next.map.name = providers[prefs.provider];
      fresh(next);
    });
  }
  async function track(path?: string, clear = false, maps = false) {
    if (!desktop) return [];
    const paths = await invoke<string[]>("recent", {
      path: path || null,
      clear,
      maps,
    });
    if (maps) rememberMaps(paths);
    else rememberRecent(paths);
    return paths;
  }
  async function store(as = false) {
    const defaultName =
      fmtName(name) + (target ? "" : source ? " — копия" : "");
    const data = {
      ...doc,
      map: { ...m, view: map.current!.map.getView().calculateExtent() },
    };
    const path = await save(
      defaultName + ".gpmap",
      encode(data),
      as ? "" : target,
      source,
    );
    if (!path) return false;
    track(path).catch(toast);
    written(path);
    title(filename(path));
    clean(doc);
    toast("Сохранено · " + base(path));
    return true;
  }
  function provider(id: string) {
    if (
      (id === "custom" && !prefs.xyz) ||
      (id.startsWith("mapbox") && !prefs.key)
    ) {
      open({ type: "settings" });
      return toast("Укажите параметры подложки в настройках");
    }
    const next = blank(id);
    next.map.name = providers[id];
    if (home) fresh(next);
    else
      patchMap(
        {
          ...next.map,
          annotations: m.annotations,
          raster_overlays: m.raster_overlays,
          drawing_folders: m.drawing_folders,
          bookmarks: m.bookmarks,
          relative_path: undefined,
          affine_transform: undefined,
          view: undefined,
        },
        "Смена подложки",
      );
    pref({ provider: id });
  }
  async function loadProject(path: string) {
    const next = parseProject(text(await read(path)));
    fresh(next, path);
    track(path).catch(toast);
  }
  function batch(b: Batch) {
    if (b.errors.length && !b.points.length && !b.shapes.length)
      throw Error(b.errors[0]);
    if (b.errors.length) {
      open({
        type: "confirm",
        title: "Пропустить неподдерживаемые объекты?",
        body: b.errors.slice(0, 10).join("\n"),
        action: "Добавить остальные",
        go: () => batch({ ...b, errors: [] }),
      });
      return;
    }
    close();
    if (!b.points.length && !b.shapes.length)
      return toast("В файле нет объектов");
    const groups = [...doc.groups];
    const points = b.points.map((p) => {
      if (!p.importGroup) return p;
      const { importGroup, ...data } = p;
      let group = groups.find((g) => g.name === importGroup);
      if (!group) {
        group = {
          id: uid(),
          name: importGroup,
          visible: true,
          description: "",
        };
        groups.push(group);
      }
      return { ...data, group_id: group.id };
    });
    add([...points, ...b.shapes], "Импорт", true, groups);
  }
  async function rebind() {
    const path = m.relative_path!;
    const image = await decodeImage(
      await read(path).catch(() => read(path, source)),
      path,
    );
    const original = {
      path,
      control_points: m.control_points,
      affine: m.affine_transform,
      crs: m.crs,
      visible: true,
      opacity: 1,
    };
    open({
      type: "binding",
      original,
      path,
      image: { ...image, affine: original.affine, crs: original.crs },
      overlay: false,
    });
  }
  function applyRaster(
    path: string,
    image: Raster,
    ref: Overlay,
    overlay: boolean,
    index?: number,
  ) {
    const result = imageLayer(image, ref);
    map.current!.overlayCache.set(path, image);
    if (!overlay && index == null) track(path, false, true).catch(toast);
    if (overlay) {
      const list = [...m.raster_overlays];
      list[index ?? list.length] = ref;
      patchMap({ raster_overlays: list }, "Наложение");
      show("Слои");
      panel(true);
      map.current!.fit(result.extent);
    } else {
      reopen.current = true;
      patchMap(
        {
          map_id: uid(),
          relative_path: path,
          name: base(path),
          source_type: "georeferenced_image",
          provider_id: undefined,
          affine_transform: ref.affine,
          control_points: ref.control_points,
          crs: ref.crs,
          view: undefined,
        },
        "Растровая карта",
      );
    }
    close();
  }
  async function input(paths: string[], how = "auto") {
    if (!paths.length) return;
    let path =
        paths.find((f) => ![...auxExt, "dbf", "shx"].includes(ext(f))) ||
        paths[0],
      suffix = ext(path);
    if (auxExt.includes(suffix)) {
      const aux = path;
      const possible =
        suffix.startsWith("p") && suffix !== "prj"
          ? ["png"]
          : suffix.startsWith("t")
            ? ["tif", "tiff"]
            : suffix.startsWith("j")
              ? ["jpg", "jpeg"]
              : rasterExt;
      const found = desktop
        ? await invoke<string[]>("sibling_image", {
            path: aux,
            extensions: possible,
          })
        : [];
      if (found.length !== 1)
        throw Error("Выберите изображение вместе с файлом привязки");
      path = found[0];
      suffix = ext(path);
      paths = [path, ...paths];
    }
    if (projectExt.includes(suffix)) {
      if (path === source || path === target)
        return toast("Этот проект уже открыт");
      return guard(() => loadProject(path));
    }
    launch(false);
    if (["csv", "txt", "tsv", "xlsx"].includes(suffix))
      return open({ type: "import", path });
    wait("Открываю " + base(path));
    try {
      if (rasterExt.includes(suffix)) {
        const image = await binding(path, paths),
          overlay = how === "overlay" || (how === "auto" && !home);
        if (!image.affine || !image.crs || how === "bind")
          open({ type: "binding", image, path, overlay });
        else
          applyRaster(
            path,
            image,
            {
              path,
              affine: image.affine,
              crs: image.crs,
              visible: true,
              opacity: overlay ? 0.8 : 1,
            },
            overlay,
          );
      } else if (["gpkg", "mbtiles"].includes(suffix) && how !== "import") {
        reopen.current = true;
        track(path, false, true).catch(toast);
        patchMap(
          {
            map_id: uid(),
            provider_id: undefined,
            affine_transform: undefined,
            control_points: undefined,
            relative_path: path,
            name: base(path),
            source_type: suffix === "gpkg" ? "geopackage" : "mbtiles",
            crs: "EPSG:3857",
            view: undefined,
          },
          "Открытие карты",
        );
      } else if (vectorExt.includes(suffix) || suffix === "gpkg")
        batch(await vector(path, paths));
      else throw Error("Выберите изображение вместе с файлом привязки");
    } finally {
      wait("");
    }
  }
  async function pick(how: string) {
    const extensions =
      how === "project"
        ? projectExt
        : how === "import"
          ? [...vectorExt, "gpkg"]
          : how === "map"
            ? mapsExt
            : mapsExt.filter((x) => !["gpkg", "mbtiles"].includes(x));
    return input(await choose(extensions, how !== "project"), how);
  }

  function locate() {
    const xy = parseCoords(search, prefs.format);
    if (valid(xy)) {
      map.current?.centerOn(xy);
      return;
    }
    if (visible[0]) focusObject(visible[0]);
    else toast("Ничего не найдено");
  }
  function focusObject(o: AnyObj) {
    select([o.id]);
    map.current?.focus(o);
  }
  function lock(items: AnyObj[]) {
    const to = !items.every((o) => o.locked);
    change(
      items.map((o) => ({ ...o, locked: to })),
      "Блокировка",
      true,
    );
  }
  function visibility(items: AnyObj[], value: boolean) {
    change(
      items.map((o) => ({ ...o, visible: value })),
      "Видимость",
      true,
    );
  }
  function group(g?: Group) {
    ask(
      g ? "Свойства группы" : "Новая группа",
      { Название: g?.name || "", Описание: g?.description || "" },
      (v) => {
        if (
          !v.Название.trim() ||
          doc.groups.some((a) => a.name === v.Название && a.id !== g?.id)
        )
          throw Error("Укажите уникальное название");
        const next = {
          ...g,
          id: g?.id || uid(),
          visible: g?.visible ?? true,
          name: v.Название,
          description: v.Описание,
        };
        commit(
          {
            ...doc,
            groups: g
              ? doc.groups.map((a) => (a.id === g.id ? next : a))
              : [...doc.groups, next],
          },
          "Группа",
        );
        show("Группы");
      },
    );
  }
  function assign(id: string | null) {
    change(
      selectedPoints.map((o) => ({ ...o, group_id: id })),
      "Перенос в группу",
    );
  }
  function bookmark() {
    const extent = map.current!.map.getView().calculateExtent();
    ask("Сохранить вид", { Название: "Вид " + (m.bookmarks.length + 1) }, (v) =>
      patchMap(
        {
          bookmarks: [
            ...m.bookmarks,
            {
              name: v.Название,
              crs: "EPSG:3857",
              extent: [
                extent[0],
                -extent[3],
                extent[2] - extent[0],
                extent[3] - extent[1],
              ],
              bounds: extent,
            },
          ],
        },
        "Закладка",
      ),
    );
  }
  function restore(v: any) {
    const valid = (e: any) =>
      Array.isArray(e) && e.length === 4 && e.every(Number.isFinite);
    if (valid(v.bounds)) return map.current?.fit(v.bounds);
    try {
      if (!valid(v.extent)) throw Error();
      const [x, y, w, h] = v.extent;
      if (w <= 0 || h <= 0) throw Error();
      const extent = transformExtent(
        [x, -y - h, x + w, -y],
        known(v.crs || m.crs || "EPSG:3857"),
        "EPSG:3857",
        16,
      );
      if (!valid(extent)) throw Error();
      map.current?.fit(extent);
    } catch {
      toast("Проверьте границы и систему координат закладки");
    }
  }
  async function inspect() {
    const refs = new Set<string>();
    if (m.relative_path && m.map_id !== "mari_el") refs.add(m.relative_path);
    for (const o of m.raster_overlays) refs.add(o.path);
    for (const o of all) for (const path of o.attachments || []) refs.add(path);
    const paths = [...refs];
    const access = desktop
      ? await invoke<boolean[]>("accessible", { paths, origin: source || null })
      : await Promise.all(
          paths.map((p) =>
            read(p)
              .then(() => true)
              .catch(() => false),
          ),
        );
    const lines: any[] = [];
    function repair(path: string) {
      return async () => {
        const [replacement] = await choose([ext(path)]);
        if (!replacement) return;
        const replace = (p: string) => (path === p ? replacement : p);
        const update = <T extends AnyObj>(o: T): T =>
          o.attachments ? { ...o, attachments: o.attachments.map(replace) } : o;
        if (m.relative_path === path) reopen.current = true;
        commit(
          {
            ...doc,
            points: doc.points.map(update),
            map: {
              ...m,
              relative_path: m.relative_path && replace(m.relative_path),
              annotations: m.annotations.map(update),
              raster_overlays: m.raster_overlays.map((l) => ({
                ...l,
                path: replace(l.path),
              })),
            },
          },
          "Восстановление связи",
        );
        close();
      };
    }
    paths.forEach((p, i) => {
      if (!access[i]) lines.push([p, "Указать файл", repair(p)]);
    });
    const pairs = await duplicates(doc.points, 2);
    for (const [i, j, d] of pairs.slice(0, 500)) {
      const a = doc.points[i],
        b = doc.points[j];
      lines.push([
        a.name + " ↔ " + b.name,
        dist(d),
        () => {
          close();
          select([a.id, b.id]);
          map.current?.focus(a);
        },
      ]);
    }
    open({
      type: "report",
      title: "Проверка проекта",
      lines: [
        ["Файлов без доступа", access.filter((x) => !x).length],
        ["Близкие точки (до 2 м)", pairs.length],
        ...lines,
      ],
    });
  }
  function stats() {
    const report = doc.map.annotations.map((o) => metrics(o));
    open({
      type: "report",
      title: "Статистика проекта",
      lines: [
        ["Точки", doc.points.length],
        ["Группы", doc.groups.length],
        ["Фигуры и маршруты", report.length],
        ["Зоны", doc.points.filter((p) => p.zone_enabled).length],
        ["Заблокировано", all.filter((o) => o.locked).length],
        [
          "Вложения",
          doc.points.reduce((n, o) => n + (o.attachments || []).length, 0),
        ],
        [
          "Длина маршрутов",
          dist(
            report.reduce(
              (n, r, i) =>
                n + (m.annotations[i].kind === "line" ? r.length : 0),
              0,
            ),
          ),
        ],
        ...doc.groups.map((g) => [
          g.name,
          doc.points.filter((p) => p.group_id === g.id).length,
        ]),
      ],
    });
  }
  async function report(s: Shape) {
    const r = await survey(s);
    open({
      type: "report",
      title: s.name,
      lines: [
        ["Итого", summary(r)],
        ...r.legs.map(([d, a], i) => [
          "Отрезок " + (i + 1),
          dist(d) + " · " + fmt(a, 2) + "°",
        ]),
      ],
    });
  }
  function checkDuplicates() {
    ask("Поиск дубликатов", { "Радиус, м": "2" }, async (v) => {
      const list =
        filter === "*"
          ? doc.points
          : doc.points.filter((p) => (p.group_id || "") === filter);
      const pairs = await duplicates(list, Number(v["Радиус, м"]));
      if (!pairs.length) return toast("Дубликаты не найдены");
      open({
        type: "report",
        title: "Близкие точки · " + pairs.length,
        lines: pairs.map(([i, j, d]) => [
          list[i].name + " ↔ " + list[j].name,
          dist(d),
          () => {
            close();
            select([list[i].id, list[j].id]);
            map.current?.focus(list[i]);
          },
        ]),
      });
    });
  }
  function nearest(xy: XY, except = "") {
    const match = doc.points
      .filter((o) => o.id !== except)
      .map((o) => ({ o, d: leg(xy, coord(o))[0] }))
      .sort((a, b) => a.d - b.d)[0];
    if (!match) return toast("Других точек нет");
    focusObject(match.o);
    toast(match.o.name + " · " + dist(match.d));
  }
  function construct(
    radial: boolean,
    xy = selectedPoints[0] ? coord(selectedPoints[0]) : cursor.xy,
  ) {
    const f: Record<string, string> = radial
      ? { "Радиус, м": "100" }
      : { "Азимут, °": "90", "Длина, м": "100" };
    ask(
      radial ? "Окружность по радиусу" : "Линия по азимуту",
      { Начало: coords(xy), ...f },
      (v) => {
        const start = parseCoords(v.Начало),
          r = Number(v[radial ? "Радиус, м" : "Длина, м"]),
          angle = Number(v["Азимут, °"] || 0);
        if (
          !valid(start) ||
          !Number.isFinite(angle) ||
          !Number.isFinite(r) ||
          r <= 0
        )
          throw Error("Проверьте параметры");
        edit(
          radial
            ? shape("circle", circle(start, r), { radius_m: r })
            : shape("line", [start, destination(start, angle, r)]),
          true,
        );
      },
    );
  }
  function hull() {
    const result = convex(
      featureCollection(selectedPoints.map((p) => turfPoint(coord(p)))),
    );
    if (!result) throw Error("Выберите минимум три точки вне одной прямой");
    edit(shape("polygon", result.geometry.coordinates[0]), true);
  }
  function shiftObjects() {
    ask(
      "Переместить выбранные объекты",
      { "Азимут, °": "90", "Длина, м": "100" },
      (v) => {
        const a = Number(v["Азимут, °"]),
          d = Number(v["Длина, м"]);
        if (!Number.isFinite(a) || !Number.isFinite(d) || d < 0)
          throw Error("Проверьте параметры переноса");
        const shift = (xy: XY) => destination(xy, a, d);
        change(
          chosen.map((o) => {
            if (isPoint(o)) {
              const [longitude, latitude] = shift(coord(o));
              return { ...o, longitude, latitude };
            }
            return { ...o, coordinates: o.coordinates.map(shift) };
          }),
          "Перенос объектов",
        );
      },
    );
  }
  function numbering() {
    ask(
      "Нумерация точек",
      {
        "Начать с": "1",
        "Число цифр": "3",
        "Новое название (необязательно)": "",
      },
      (v) => {
        const start = Number(v["Начать с"]),
          digits = Number(v["Число цифр"]);
        if (
          !Number.isInteger(start) ||
          start < 0 ||
          !Number.isInteger(digits) ||
          digits > 16 ||
          digits < 1
        )
          throw Error("Проверьте параметры");
        const points = selectedPoints.length ? selectedPoints : displayed;
        const pool = points.filter((p) => !p.locked),
          ids = new Set(pool.map((o) => o.id)),
          taken = new Set(
            doc.points
              .filter((p) => !ids.has(p.id))
              .map((p) => p.object_number),
          );
        let n = start;
        change(
          pool.map((p) => {
            while (taken.has(String(n).padStart(digits, "0"))) n++;
            const no = String(n++).padStart(digits, "0");
            return {
              ...p,
              object_number: no,
              name: v["Новое название (необязательно)"]
                ? v["Новое название (необязательно)"] + " " + no
                : p.name,
            };
          }),
          "Нумерация",
        );
      },
    );
  }
  function copyStyle(o: AnyObj) {
    const fields = isPoint(o)
      ? "symbol marker_shape size opacity red green blue stroke_red stroke_green stroke_blue stroke_width zone_enabled zone_red zone_green zone_blue zone_opacity zone_border_style zone_border_width zone_border_red zone_border_green zone_border_blue radius_m"
      : "width opacity dash color fill alpha hatch font label metrics";
    styleClip.current = {
      point: isPoint(o),
      style: Object.fromEntries(fields.split(" ").map((k) => [k, o[k]])),
    };
    toast("Оформление скопировано");
  }
  function inside(o: Shape) {
    const area = turfPolygon([vertices(o)]);
    const ids = doc.points
      .filter((p) => booleanPointInPolygon(coord(p), area))
      .map((p) => p.id);
    select(ids);
    show("Объекты");
    toast("Точек внутри · " + ids.length);
  }
  function more(o: AnyObj): Command[] {
    const list = selected.includes(o.id) ? chosen : [o];
    return [
      ["Свойства", SlidersHorizontal, () => edit(o)],
      ["Показать на карте", LocateFixed, () => focusObject(o)],
      [
        o.locked ? "Разблокировать" : "Заблокировать",
        o.locked ? Unlock : Lock,
        () => lock(list),
      ],
      ["Копировать оформление", Shapes, () => copyStyle(o)],
      [
        "Вставить оформление",
        Clipboard,
        () =>
          change(
            list
              .filter((x) => isPoint(x) === isPoint(o))
              .map((x) => ({ ...x, ...styleClip.current!.style })),
            "Оформление",
          ),
        styleClip.current?.point !== isPoint(o),
      ],
      ["Копировать", Copy, () => copy(list)],
      ["Дублировать", Files, () => paste(list)],
      ...((isPoint(o)
        ? [
            [
              "Копировать координаты",
              Clipboard,
              () =>
                navigator.clipboard.writeText(coords(coord(o), prefs.format)),
            ],
            ["Найти ближайшую", LocateFixed, () => nearest(coord(o), o.id)],
            ["Окружность по радиусу", Circle, () => construct(true, coord(o))],
            ["Линия по азимуту", Navigation, () => construct(false, coord(o))],
          ]
        : o.kind === "text"
          ? []
          : [
              ...(ring(o)
                ? [["Выбрать точки внутри", Lasso, () => inside(o)]]
                : []),
              ["Параметры измерения", Ruler, () => report(o)],
              [
                "Расставить точки",
                MapPinPlus,
                () =>
                  ask("Точки вдоль линии", { "Шаг, м": "100" }, async (v) => {
                    const r = await survey(o, Number(v["Шаг, м"]));
                    add(
                      r.samples.map((p, i) => point(p, o.name + " " + (i + 1))),
                      "Расстановка точек",
                    );
                  }),
              ],
              [
                "Поворот и масштаб",
                Scaling,
                () =>
                  ask(
                    "Преобразование",
                    { "Поворот, °": "0", Масштаб: "1" },
                    (v) =>
                      change(
                        [
                          transform(
                            o,
                            Number(v["Поворот, °"]),
                            Number(v.Масштаб),
                          ),
                        ],
                        "Преобразование",
                      ),
                  ),
              ],
            ]) as Command[]),
      [
        "Удалить",
        Trash2,
        () => remove(list),
        list.every((a) => a.locked),
        "Del",
      ],
    ];
  }
  function context(xy: XY, [x, y]: XY, id?: string) {
    const obj = id ? byId.get(id) : undefined;
    if (obj && !selected.includes(obj.id)) select([obj.id]);
    pop({
      x,
      y,
      items: obj
        ? more(obj)
        : [
            ["Добавить точку", MapPinPlus, () => newPoint(xy)],
            [
              "Копировать координаты",
              Copy,
              () => navigator.clipboard.writeText(coords(xy, prefs.format)),
            ],
            [
              "Измерить отсюда",
              Ruler,
              () => {
                mode("distance");
                map.current?.setTool("distance");
                map.current!.path = [xy];
                map.current?.preview();
              },
            ],
            ["Ближайшая точка", LocateFixed, () => nearest(xy)],
            ["По азимуту", Navigation, () => construct(false, xy)],
            ["По радиусу", Circle, () => construct(true, xy)],
            ["Вставить", Clipboard, () => paste(), !clip.current.length],
            ["Сохранить вид", Bookmark, bookmark],
          ],
    });
  }
  async function snapshot(type: string) {
    wait(tr("Подготовка…"));
    const { canvas: c, extent: bounds } = await sheet(
      map.current!,
      doc,
      prefs,
      selected,
      { ...popup, format: type },
      name,
    ).finally(() => wait(""));
    const { type: _, format: __, ...values } = popup;
    keepLayout(values);
    if (type === "world") {
      const dx = (bounds[2] - bounds[0]) / c.width,
        dy = (bounds[3] - bounds[1]) / c.height;
      const { zipSync, strToU8 } = await import("fflate");
      const binary = await new Promise<Blob>((ok, no) =>
        c.toBlob((blob) =>
          blob ? ok(blob) : no(Error("Не удалось создать файл")),
        ),
      );
      const pgw = [dx, 0, 0, -dy, bounds[0] + dx / 2, bounds[3] - dy / 2].join(
        "\r\n",
      );
      const prj =
        'PROJCS["WGS 84 / Pseudo-Mercator",GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],PROJECTION["Mercator_1SP"],PARAMETER["central_meridian",0],PARAMETER["scale_factor",1],PARAMETER["false_easting",0],PARAMETER["false_northing",0],UNIT["metre",1],EXTENSION["PROJ4","+proj=merc +a=6378137 +b=6378137 +lat_ts=0 +lon_0=0 +x_0=0 +y_0=0 +k=1 +units=m +no_defs"],AUTHORITY["EPSG","3857"]]';
      return save(
        fmtName(name) + "-map.zip",
        zipSync(
          {
            "map.png": new Uint8Array(await binary.arrayBuffer()),
            "map.pgw": strToU8(pgw),
            "map.prj": strToU8(prj),
            "credits.txt": strToU8(
              (m.name || "") + " · © OpenStreetMap contributors",
            ),
          },
          { level: 1 },
        ),
      );
    }
    if (type === "pdf") {
      const { jsPDF } = await import("jspdf");
      const pdf = new jsPDF({
        orientation: c.width > c.height ? "l" : "p",
        unit: "pt",
        format: [(c.width * 72) / popup.dpi, (c.height * 72) / popup.dpi],
      });
      pdf.addImage(
        c.toDataURL(),
        "PNG",
        0,
        0,
        (c.width * 72) / popup.dpi,
        (c.height * 72) / popup.dpi,
      );
      return save(
        fmtName(name) + ".pdf",
        new Uint8Array(pdf.output("arraybuffer")),
      );
    }
    const blob = await new Promise<Blob>((ok, no) =>
      c.toBlob(
        (b) => (b ? ok(b) : no(Error("Не удалось создать изображение"))),
        "image/" + (type === "jpg" ? "jpeg" : "png"),
        popup.quality / 100,
      ),
    );
    return save(
      fmtName(name) + "." + type,
      new Uint8Array(await blob.arrayBuffer()),
    );
  }
  const startMeasure = () => {
    const s = map.current?.measure;
    if (s)
      edit(
        { ...s, tool: s.kind === "polygon" ? "polygon" : "route", label: true },
        true,
      );
    else toast("Сначала завершите измерение");
  };
  function menuAt(e: React.MouseEvent, items: Command[]) {
    const r = e.currentTarget.getBoundingClientRect();
    pop({ x: r.left, y: r.bottom + 5, items });
  }
  function drawings(): Command[] {
    return [
      ...Object.keys(modes)
        .slice(7)
        .map((k) => [tools[k], modes[k], () => chooseTool(k)] as Command),
      ["По азимуту и длине", Navigation, () => construct(false)],
      ["По заданному радиусу", Circle, () => construct(true)],
    ];
  }
  const menus: Record<string, Command[]> = {
    Файл: [
      ["Новый проект", FilePlus2, offerNew, false, "Ctrl+N"],
      ["Открыть проект…", FolderOpen, () => pick("project"), false, "Ctrl+O"],
      ["Сохранить", Save, () => store(), home, "Ctrl+S"],
      ["Сохранить как…", Files, () => store(true), home],
      [
        "Недавние проекты",
        History,
        () => open({ type: "recent" }),
        !recent.length,
      ],
      ["Проверить проект", Check, inspect, home],
      [
        "Упаковать проект",
        FileArchive,
        () => pack(doc, fmtName(name), source),
        home,
      ],
      ["Импорт данных…", Upload, () => pick("import")],
      [
        "Координаты из буфера обмена",
        Clipboard,
        () => {
          launch(false);
          open({ type: "import", path: "" });
        },
      ],
      [
        "Экспорт…",
        Download,
        () => open({ type: "export", ...options(map.current!, prefs) }),
        home,
      ],
      [
        "Начальный экран",
        Mountain,
        () =>
          guard(() => {
            fresh(blank());
            launch(true);
          }),
        home,
      ],
    ],
    Правка: [
      ["Отменить", Undo2, () => undo(), !history.undo.length, "Ctrl+Z"],
      ["Вернуть", Redo2, () => undo(true), !history.redo.length, "Ctrl+Y"],
      ["Копировать", Copy, () => copy(chosen), !chosen.length, "Ctrl+C"],
      ["Вставить", Clipboard, () => paste(), !clip.current.length, "Ctrl+V"],
      ["Дублировать", Files, () => paste(chosen), !chosen.length, "Ctrl+D"],
      ["Выделить всё", SquareDashed, () => select(visible.map((o) => o.id))],
      ["Удалить", Trash2, () => remove(chosen), !chosen.length, "Del"],
      ["История", History, () => open({ type: "history" })],
    ],
    Карта: [
      ["Открыть карту…", FolderOpen, () => pick("map")],
      ...(maps.length
        ? [
            [
              "Недавние карты",
              History,
              () => open({ type: "recent", maps: true }),
            ] as Command,
          ]
        : []),

      ...Object.entries(providers).map(
        ([key, title]) => [title, Globe2, () => provider(key)] as Command,
      ),
      ["Наложить карту…", ImagePlus, () => pick("overlay")],
      ["Привязать изображение…", Scan, () => pick("bind")],
      ["Вся карта", Maximize, () => map.current?.fit(), false, "Ctrl+0"],
      ["Сохранить вид", Bookmark, bookmark, !map.current || home],
      [
        "Офлайн-участки",
        Download,
        () =>
          open({
            type: "offline",
            bounds: map.current!.map.getView().calculateExtent(),
            zoom: cursor.zoom,
          }),
        home,
      ],
    ],
    Объекты: [
      [
        "Добавить точку",
        MapPinPlus,
        () => newPoint(cursor.xy),
        false,
        "Ctrl+P",
      ],
      ["Быстрые точки", MapPinned, () => mode("quick")],
      ["Выделить рамкой", SquareDashed, () => mode("select")],
      ["Лассо", Lasso, () => mode("lasso")],
      [
        "Стиль выбранных",
        Shapes,
        () => edit(chosen[0], false, true),
        !chosen.length,
      ],
      ["Переместить выбранные", Move, shiftObjects, !chosen.length],
      ["Нумерация", Rows3, numbering],
      ["Поиск дубликатов", Search, checkDuplicates],
      [
        "Соединить в маршрут",
        Route,
        () => edit(shape("route", selectedPoints.map(coord)), true),
        selectedPoints.length < 2,
      ],
      ["Построить границу", Triangle, hull, selectedPoints.length < 3],
      [
        "Расстояние между точками",
        Ruler,
        () => report(shape("route", selectedPoints.map(coord))),
        selectedPoints.length !== 2,
      ],
      ["Статистика проекта", ChartColumn, stats],
    ],
    Вид: [
      [
        "Рабочее пространство",
        SlidersHorizontal,
        () => open({ type: "layout" }),
      ],
      [
        "Сбросить расположение",
        RefreshCcw,
        () => {
          table(false);
          full(false);
          show("Объекты");
          pref({
            toolbar: settingsDefault.toolbar,
            navigator: true,
            properties: false,
            autoProperties: false,
            pointsBottom: true,
            statusBar: true,
            showTools: true,
          });
        },
      ],
      ["Навигатор", PanelLeft, () => panel(!side)],
      ["Таблица точек", Table2, () => table(!rows)],
      [
        "Свойства справа",
        Info,
        () => pref({ properties: !prefs.properties, autoProperties: false }),
      ],
      ["Сетка", Grid2x2, () => pref({ grid: !prefs.grid })],
      ["Подписи", Type, () => pref({ labels: !prefs.labels })],
      ["Показать точки", MapPin, () => pref({ points: !prefs.points })],
      ["Зоны", Circle, () => pref({ zones: !prefs.zones })],
      ["Обзорная карта", MapIcon, () => pref({ overview: !prefs.overview })],
      ["Фокус на карте", Focus, () => full(!focus), false, "F11"],
      ["Настройки", Settings, () => open({ type: "settings" })],
      ["Обновления", RefreshCcw, () => open({ type: "updates" })],
      ["О программе", Info, () => open({ type: "about" })],
    ],
  };

  events.current = {
    select,
    edit: (id) => {
      const o = byId.get(id);
      if (o) edit(o);
    },
    add: newPoint,
    draw: (s) => edit(s, true),
    move: (objs) => change(objs, "Перемещение"),
    menu: context,
    status: (xy, scale, zoom) => status({ xy, scale, zoom }),
    progress: measure,
    error: toast,
    layerNames,
    mode,
  };
  last.current = { guard, dirty, input, doc, source, open, popup, home };
  useEffect(() => {
    const proxy = new Proxy({} as Events, {
      get: (_, key) => (events.current as any)[key],
    });
    map.current = new Atlas(viewport.current!, proxy);
    const a = map.current;
    const listeners: Promise<() => void>[] = [];
    async function boot() {
      if (desktop && (await invoke("self_test", { result: null }))) {
        let code = 11;
        try {
          const paths = await invoke<string[]>("startup");
          if (
            !paths.length ||
            (await getCurrentWindow().isDecorated()) ||
            !document.querySelector(".windowBtns")
          )
            throw Error("window");
          const sample = parseProject(text(await read(paths[0])));
          code = 12;
          const r = await survey(
            shape("line", [
              [0, 0],
              [1, 0],
            ]),
          );
          if (Math.abs(r.length - 111319.49) > 0.1) throw Error("survey");
          code = 13;
          a.render(sample, prefs, []);
          if (paths.length && !a.objects.getFeatures().length)
            throw Error("objects");
          code = 15;
          const samplePrefs = legacyData(
            {
              show_scale_indicator: "false",
              point_labels_mode: "selected",
              mapping_presets: JSON.stringify([
                {
                  name: "survey",
                  column_mapping: { x: "easting", y: "northing" },
                  source_crs: "EPSG:32638",
                },
              ]),
              custom_providers: JSON.stringify([
                {
                  id: "custom_1",
                  display_name: "Test",
                  url_template: "https://example.invalid/{z}/{x}/{y}",
                },
              ]),
            },
            [],
            [],
          );
          if (
            samplePrefs.changes.scale !== false ||
            !samplePrefs.changes.selectedLabels ||
            samplePrefs.presets[0]?.fields.latitude !== "northing" ||
            samplePrefs.added.length !== 1
          )
            throw Error("legacy prefs");
          code = 14;
          await a.background(
            sample,
            { ...prefs, offline: true },
            paths[0] || "",
            false,
          );
          if (sample.map.map_id === "mari_el" && !a.local.length)
            throw Error("offline");
          code = 21;
          if (await invoke<boolean>("network_test")) {
            code = 22;
            // Exercise the same API and pinned manifest fallback as the Updates dialog.
            await versionCheck();
            code = 23;
            await testOnlineMap(settingsDefault);
          }
          code = 0;
        } finally {
          await invoke("self_test", { result: code });
        }
        return;
      }
      const projects = await track().catch(() => []);
      await track(undefined, false, true).catch(toast);
      if (
        prefs.updateCheck &&
        !prefs.offline &&
        Date.now() - Number(localStorage.getItem("checked")) > 86400000
      ) {
        versionCheck()
          .then((release) => {
            localStorage.setItem("checked", String(Date.now()));
            if (release && !last.current.popup)
              open({ type: "updates", release });
          })
          .catch(() => {});
      }
      const previous = await recovery("read");
      const paths = desktop ? await invoke<string[]>("startup") : [];
      if (previous) {
        const old = parseProject(previous);
        const origin = String(old._recovery_source || "");
        delete old._recovery_source;
        if (origin && desktop)
          try {
            await read(origin);
          } catch {}
        open({
          type: "confirm",
          title: "Восстановить проект?",
          body: "Остались несохранённые изменения предыдущего сеанса.",
          action: "Восстановить",
          cancel: "Пропустить",
          go: () => fresh(old, origin, true),
          no: () => {
            recovery("clear");
            if (paths.length) run(() => input(paths));
          },
        });
      } else if (paths.length) run(() => input(paths));
      else if (
        prefs.restoreLast &&
        projects.length &&
        last.current.home &&
        !last.current.popup
      )
        run(() => input([projects[0]]));
      if (desktop) {
        listeners.push(
          listen<string[]>("open-files", (e) => {
            if (!last.current.popup) run(() => last.current.input(e.payload));
          }),
        );
        listeners.push(
          getCurrentWindow().onCloseRequested((e) => {
            e.preventDefault();
            last.current.guard(async () => {
              await tasks.current;
              await recovery("clear");
              await getCurrentWindow().destroy();
            });
          }),
        );
      }
    }
    boot().catch(toast);
    return () => {
      a.dispose();
      listeners.forEach((l) => l.then((stop) => stop()));
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.title =
      (dirty ? "● " : "") +
      (name ? name + " — " : "") +
      "GeoPoint Mapper 2.0.0";
    if (desktop) getCurrentWindow().setTitle(document.title).catch(toast);
  }, [name, dirty, dark]);
  useEffect(() => {
    if (home) return;
    const fn = () => {
      if (last.current.doc !== doc) return;
      const data =
        dirty && prefs.autosave
          ? encode({ ...doc, _recovery_source: source })
          : undefined;
      tasks.current = tasks.current
        .then(async () => {
          await recovery(data ? "write" : "clear", data);
        })
        .catch(toast);
    };
    const timer = window.setTimeout(fn, dirty ? 950 : 50);
    return () => clearTimeout(timer);
  }, [doc, dirty, prefs.autosave, home]);
  useEffect(() => {
    const a = map.current!;
    if (home) return;
    const fit = reopen.current;
    reopen.current = false;
    a.map.updateSize();
    if (fit) a.render(doc, prefs, selected);
    a.background(doc, prefs, source, fit).catch(toast);
  }, [
    home,
    generation,
    source,
    m.map_id,
    m.relative_path,
    m.source_type,
    m.affine_transform,
    m.provider_id,
    prefs.key,
    prefs.xyz,
    prefs.sources,
    prefs.tokens,
    prefs.offline,
    prefs.overview,
    prefs.cacheMB,
    prefs.timeout,
  ]);
  useEffect(() => {
    if (!home) map.current?.overlays(doc, source).catch(toast);
  }, [home, m.raster_overlays, source]);
  useEffect(() => {
    const a = map.current!;
    a.compare = split;
    a.map.render();
  }, [split]);
  useEffect(() => {
    if (!home) {
      map.current?.render(doc, prefs, selected);
      map.current?.local.forEach((layer) =>
        layer.setVisible(doc.layers[layer.get("key")] !== false),
      );
    }
  }, [doc, selected, prefs, home]);
  useEffect(() => {
    map.current?.setTool(tool);
  }, [tool]);
  useEffect(() => {
    turn(0);
  }, [search, filter, sort, folder, category]);
  useEffect(() => {
    if (category && !categories.includes(category)) chooseCategory("");
  }, [categories, category]);
  useEffect(() => {
    const handle = (e: KeyboardEvent) => {
      if (popup) return;
      const k = e.code.startsWith("Key")
          ? e.code.slice(3).toLowerCase()
          : e.key.toLowerCase(),
        ctrl = e.ctrlKey || e.metaKey;
      if (k === "escape") {
        if (map.current?.cancelGesture()) {
          e.preventDefault();
          return;
        }
        pop(null);
        mode("pan");
        map.current?.reset();
        select([]);
        full(false);
        return;
      }
      if (
        (e.target as HTMLElement)?.matches(
          "input,textarea,select,[contenteditable=true]",
        )
      )
        return;
      if (!ctrl && !e.altKey && !home) {
        const bind = Object.entries(prefs.bindings).find(
          ([, v]) => v === k.toUpperCase(),
        );
        if (bind) {
          e.preventDefault();
          mode(bind[0]);
          return;
        }
      }
      let action: (() => any) | undefined;
      if (ctrl)
        action = (
          {
            o: () => pick("project"),
            n: offerNew,
            s: () => store(e.shiftKey),
            z: () => undo(e.shiftKey),
            y: () => undo(true),
            p: () => newPoint(cursor.xy),
            d: () => paste(chosen),
            a: () => select(visible.map((o) => o.id)),
            c: () => copy(chosen),
            v: () => paste(),
            f: () =>
              document
                .querySelector<HTMLInputElement>(".search input")
                ?.focus(),
            "0": () => map.current?.fit(),
            m: () => mode("distance"),
            g: () => mode("area"),
            e: () => open({ type: "export", ...options(map.current!, prefs) }),
            ",": () => open({ type: "settings" }),
          } as Record<string, () => any>
        )[k];
      else
        action = (
          {
            delete: () => remove(chosen),
            backspace: () => map.current?.back(),
            enter: () =>
              map.current?.path.length
                ? map.current.finish()
                : one && edit(one),
            f11: () => full(!focus),
            f10: () => full(!focus),
          } as Record<string, () => any>
        )[k];
      if (action && (!home || ["o", "n", ","].includes(k))) {
        e.preventDefault();
        run(action);
      }
    };
    document.addEventListener("keydown", handle);
    return () => document.removeEventListener("keydown", handle);
  });
  const button = (
    Icon: any,
    label: string,
    fn: () => any,
    active = false,
    disabled = false,
  ) => (
    <button
      type="button"
      className={"icon " + (active ? "active" : "")}
      aria-label={tr(label)}
      title={tr(label)}
      onClick={() => run(fn)}
      disabled={disabled}
    >
      <Icon />
    </button>
  );
  const toolBtn = (k: string) => (
    <React.Fragment key={k}>
      {button(
        modes[k],
        tools[k],
        () => mode(tool === k ? "pan" : k),
        tool === k,
      )}
    </React.Fragment>
  );
  function layerAction(
    i: number,
    op: "up" | "down" | "remove" | Partial<Overlay>,
  ) {
    const list = [...m.raster_overlays];
    if (op === "remove") list.splice(i, 1);
    else if (op === "up" || op === "down") {
      const j = i + (op === "up" ? 1 : -1);
      [list[i], list[j]] = [list[j], list[i]];
    } else list[i] = { ...list[i], ...op };
    patchMap({ raster_overlays: list }, "Наложения");
  }
  const pageSize = 100;
  const pages = (count: number) =>
    count > pageSize ? (
      <div className="paging">
        <button disabled={page <= 0} onClick={() => turn(page - 1)}>
          ←
        </button>
        {page + 1} / {Math.ceil(count / pageSize)}
        <button
          disabled={(page + 1) * pageSize >= count}
          onClick={() => turn(page + 1)}
        >
          →
        </button>
      </div>
    ) : null;
  const selectRow = (o: AnyObj, ctrl: boolean) =>
    select(
      ctrl
        ? selected.includes(o.id)
          ? selected.filter((v) => v !== o.id)
          : [...selected, o.id]
        : [o.id],
    );
  const step =
    10 ** Math.floor(Math.log10(Math.max(0.0000001, cursor.scale) * 115));
  const length =
    [5, 2, 1].map((n) => n * step).find((n) => n <= cursor.scale * 115) || step;
  const drawTool = Object.keys(modes).indexOf(tool) >= 7;
  return (
    <main
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (!desktop) run(() => input(stash([...e.dataTransfer.files])));
      }}
    >
      {!focus && (
        <nav data-tauri-drag-region="">
          <div className="brand" data-tauri-drag-region="">
            <img src="/icon.png" />
            GeoPoint <span>Mapper</span>
          </div>
          {Object.entries(menus).map(([k, v]) =>
            home && k !== "Файл" && k !== "Карта" ? null : (
              <button key={k} onClick={(e) => menuAt(e, v)}>
                {tr(k)}
              </button>
            ),
          )}
          <div className="stretch dragSpace" data-tauri-drag-region="">
            {!home && (dirty || name) && (
              <b className="docname" title={source || name}>
                {dirty ? "● " : ""}
                {name}
              </b>
            )}
          </div>
          {!home && (
            <>
              {button(Save, "Сохранить", () => store())}
              <i />
            </>
          )}
          {home &&
            button(RefreshCcw, "Обновления", () => open({ type: "updates" }))}
          {button(dark ? Sun : Moon, "Сменить тему", () =>
            pref({ theme: dark ? "light" : "dark" }),
          )}
          {button(Settings, "Настройки", () => open({ type: "settings" }))}
          {desktop && (
            <div className="windowBtns">
              {button(Minus, "Свернуть", () => getCurrentWindow().minimize())}
              {button(
                maximized ? RestoreIcon : Square,
                maximized ? "Восстановить" : "Развернуть",
                () => getCurrentWindow().toggleMaximize(),
              )}
              {button(X, "Закрыть окно", () => getCurrentWindow().close())}
            </div>
          )}
        </nav>
      )}
      {home && (
        <div className="landing">
          <div className="start">
            <div className="hero">
              <div>
                <div className="edition">
                  GEOPOINT MAPPER <span>2.0.0</span>
                </div>
                <h1>{tr("Работа с картами")}</h1>
                <button
                  className="white"
                  onClick={() => run(() => pick("project"))}
                >
                  <FolderOpen />
                  {tr("Открыть проект")}
                </button>
                <button className="glass" onClick={offerNew}>
                  <Plus />
                  {tr("Новый проект")}
                </button>
              </div>
            </div>
            <div className="start-grid">
              {(
                [
                  [
                    Globe2,
                    "Онлайн-карта",
                    "OpenStreetMap и XYZ",
                    () => provider("osm_standard"),
                  ],
                  [
                    MapIcon,
                    "Карта из файла",
                    "GeoPackage, GeoTIFF, MBTiles",
                    () => pick("map"),
                  ],
                  [
                    FileInput,
                    "Импорт данных",
                    "Excel, CSV, GPX, KML, GeoJSON",
                    () => pick("import"),
                  ],
                ] as [any, string, string, () => any][]
              ).map(([Icon, t, h, fn]) => (
                <button key={t} onClick={() => run(fn)}>
                  <span>
                    <Icon />
                  </span>
                  <b>{tr(t)}</b>
                  <small>{tr(h)}</small>
                  <ChevronRight />
                </button>
              ))}
            </div>
            <div className="launchBottom">
              <button
                className="drop"
                onClick={() => run(() => pick("project"))}
              >
                <Upload />
                {tr("Перетащите карту или проект в окно")}
              </button>
            </div>
            {!!recent.length && (
              <button
                className="recent"
                onClick={() => open({ type: "recent" })}
              >
                <History />
                {tr("Недавние проекты")}
                <small>{base(recent[0])}</small>
                <ChevronRight />
              </button>
            )}
            <div className="row low">
              <small>GeoPoint Mapper 2.0.0</small>
              <button onClick={() => open({ type: "about" })}>
                <Info />
                {tr("О программе")}
              </button>
            </div>
          </div>
        </div>
      )}
      <div className={"workspace " + (home ? "hidden" : "")}>
        {!focus && side && (
          <aside>
            <div className="heading">
              <h2>{tr("Навигатор")}</h2>
              {button(PanelLeft, "Свернуть навигатор", () => panel(false))}
            </div>
            <Tabs
              tabs={["Объекты", "Слои", "Группы", "Виды"]}
              value={tab}
              onChange={show}
            />
            <div className="side-content">
              {tab === "Объекты" && (
                <>
                  <div className="row">
                    <select
                      aria-label={tr("Группа")}
                      value={filter}
                      onChange={(e) => {
                        restrict(e.target.value);
                        subfolder("");
                      }}
                    >
                      <option value="*">{tr("Все группы")}</option>
                      <option value="">{tr("Без группы")}</option>
                      {doc.groups.map((g) => (
                        <option value={g.id} key={g.id}>
                          {g.name}
                        </option>
                      ))}
                    </select>
                    {button(Plus, "Создать точку", () => newPoint(cursor.xy))}
                  </div>
                  {categories.length > 0 && (
                    <select
                      aria-label={tr("Фильтр по категории")}
                      value={category}
                      onChange={(e) => chooseCategory(e.target.value)}
                    >
                      <option value="">{tr("Все категории")}</option>
                      {categories.map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  )}
                  {m.annotations.some((s) => s.folder) && (
                    <select
                      value={folder}
                      onChange={(e) => {
                        subfolder(e.target.value);
                        restrict("*");
                        chooseCategory("");
                      }}
                    >
                      <option value="">{tr("Все папки")}</option>
                      {Array.from(
                        new Set(
                          m.annotations.map((s) => s.folder).filter(Boolean),
                        ),
                      ).map((f) => (
                        <option key={f}>{f}</option>
                      ))}
                    </select>
                  )}
                  <div className="label">
                    {tr("На карте · ")}
                    {visible.length}
                  </div>
                  {!visible.length && (
                    <div className="empty">
                      <MapPin />
                      <b>
                        {tr(
                          search
                            ? "Ничего не найдено"
                            : "Здесь появятся объекты",
                        )}
                      </b>
                      <small>
                        {tr("Выберите инструмент «Точка» и нажмите на карту")}
                      </small>
                      <button
                        className="secondary"
                        onClick={() => run(() => pick("import"))}
                      >
                        <Upload />
                        {tr("Импорт")}
                      </button>
                    </div>
                  )}
                  {visible
                    .slice(page * pageSize, page * pageSize + pageSize)
                    .map((o) => (
                      <div
                        key={o.id}
                        className={
                          "object " + (selected.includes(o.id) ? "picked" : "")
                        }
                        onClick={(e) => selectRow(o, e.ctrlKey)}
                        onDoubleClick={() => edit(o)}
                        onContextMenu={(e) => {
                          e.preventDefault();
                          context(cursor.xy, [e.clientX, e.clientY], o.id);
                        }}
                      >
                        {isPoint(o) ? (
                          <SymbolView id={marker(o)} size={19} color={rgb(o)} />
                        ) : (
                          <Waypoints style={{ color: o.color }} />
                        )}
                        <span>
                          <b>{o.name}</b>
                          <small>
                            {isPoint(o)
                              ? [
                                  o.object_number,
                                  o.category ||
                                    lookup.get(marker(o))?.[
                                      language() === "en" ? "en" : "ru"
                                    ],
                                ]
                                  .filter(Boolean)
                                  .join(" · ")
                              : o.kind === "text"
                                ? "Текст"
                                : summary(metrics(o), prefs.units)}
                          </small>
                        </span>
                        {o.locked && <Lock />}
                        <button
                          title={tr("Показать")}
                          onClick={(e) => {
                            e.stopPropagation();
                            focusObject(o);
                          }}
                        >
                          <LocateFixed />
                        </button>
                        <button
                          title={tr("Видимость")}
                          onClick={(e) => {
                            e.stopPropagation();
                            visibility([o], !o.visible);
                          }}
                        >
                          {o.visible ? <Eye /> : <EyeOff />}
                        </button>
                      </div>
                    ))}
                  {pages(visible.length)}
                </>
              )}
              {tab === "Слои" && (
                <>
                  <div className="label">{tr("Подложка")}</div>
                  <select
                    aria-label={tr("Подложка")}
                    value={
                      m.source_type === "online_xyz" ? m.provider_id : "file"
                    }
                    onChange={(e) => provider(e.target.value)}
                  >
                    {m.source_type !== "online_xyz" && (
                      <option value="file">{m.name}</option>
                    )}
                    {Object.entries(providers).map(([k, v]) => (
                      <option value={k} key={k}>
                        {tr(v)}
                      </option>
                    ))}
                  </select>
                  <button
                    className="secondary"
                    onClick={() => run(() => pick("map"))}
                  >
                    <FolderOpen />
                    {tr("Открыть карту")}
                  </button>
                  {m.relative_path &&
                    rasterExt.includes(ext(m.relative_path)) && (
                      <button className="secondary" onClick={() => run(rebind)}>
                        <Scan />
                        {tr("Изменить привязку")}
                      </button>
                    )}
                  {layers.map((k) => (
                    <Tick
                      key={k}
                      label={
                        k === "_roads"
                          ? "Дороги"
                          : k === "gis_osm_adminareas_a_free"
                            ? "Граница РМЭ"
                            : k
                      }
                      value={doc.layers[k] !== false}
                      set={(v) =>
                        commit(
                          { ...doc, layers: { ...doc.layers, [k]: v } },
                          "Видимость слоёв",
                        )
                      }
                    />
                  ))}
                  <div className="label">{tr("Наложения")}</div>
                  <button
                    className="secondary"
                    onClick={() => run(() => pick("overlay"))}
                  >
                    <ImagePlus />
                    {tr("Наложить карту")}
                  </button>
                  {m.raster_overlays
                    .map((o, i) => (
                      <div className="layer" key={i}>
                        <Tick
                          label={base(o.path)}
                          value={o.visible}
                          set={(visible) => layerAction(i, { visible })}
                        />
                        <div className="row">
                          <input
                            aria-label={tr("Непрозрачность")}
                            type="range"
                            min="0"
                            max="1"
                            step=".01"
                            value={o.opacity}
                            onChange={(e) =>
                              layerAction(i, { opacity: +e.target.value })
                            }
                          />
                          <small>{Math.round(o.opacity * 100)}%</small>
                        </div>
                        <div className="row">
                          {button(LocateFixed, "Показать слой", () =>
                            map.current?.fit(
                              map.current.images
                                .find((l) => l.get("index") === i)
                                ?.getExtent(),
                            ),
                          )}
                          {button(Scan, "Геопривязка", () => {
                            const image = map.current?.overlayCache.get(o.path);
                            if (image)
                              open({
                                type: "binding",
                                original: o,
                                image: {
                                  ...image,
                                  affine: o.affine,
                                  crs: o.crs,
                                },
                                path: o.path,
                                index: i,
                                overlay: true,
                              });
                          })}
                          {button(
                            ArrowUp,
                            "Вверх",
                            () => layerAction(i, "up"),
                            false,
                            i === m.raster_overlays.length - 1,
                          )}
                          {button(
                            ArrowDown,
                            "Вниз",
                            () => layerAction(i, "down"),
                            false,
                            i === 0,
                          )}
                          {button(Trash2, "Убрать слой", () =>
                            layerAction(i, "remove"),
                          )}
                        </div>
                      </div>
                    ))
                    .reverse()}
                  {!!m.raster_overlays.length && (
                    <label>
                      {tr("Сравнение карт")}
                      <input
                        type="range"
                        min="0"
                        max="100"
                        value={split}
                        onChange={(e) => compare(+e.target.value)}
                      />
                    </label>
                  )}
                  <div className="label">{tr("Отображение")}</div>
                  <Tick
                    label="Точки"
                    value={prefs.points}
                    set={(points) => pref({ points })}
                  />
                  <Tick
                    label="Подписи"
                    value={prefs.labels}
                    set={(labels) => pref({ labels })}
                  />
                  <Tick
                    label="Зоны"
                    value={prefs.zones}
                    set={(zones) => pref({ zones })}
                  />
                  <Tick
                    label="Сетка"
                    value={prefs.grid}
                    set={(grid) => pref({ grid })}
                  />
                </>
              )}

              {tab === "Группы" && (
                <>
                  <button className="secondary" onClick={() => group()}>
                    <FolderPlus />
                    {tr("Новая группа")}
                  </button>
                  {!!selectedPoints.length && (
                    <button onClick={() => assign(null)}>
                      {tr("Убрать выбранные из групп")}
                    </button>
                  )}
                  {doc.groups.map((g) => (
                    <div className="layer" key={g.id}>
                      <Tick
                        label={
                          g.name +
                          " · " +
                          doc.points.filter((p) => p.group_id === g.id).length
                        }
                        value={g.visible}
                        set={(visible) =>
                          commit(
                            {
                              ...doc,
                              groups: doc.groups.map((a) =>
                                a.id === g.id ? { ...g, visible } : a,
                              ),
                            },
                            "Видимость группы",
                          )
                        }
                      />
                      <small>{g.description}</small>
                      <div className="row">
                        {button(ListFilter, "Показать список", () => {
                          restrict(g.id);
                          subfolder("");
                          show("Объекты");
                        })}
                        {button(
                          Plus,
                          "Перенести выбранные в группу",
                          () => assign(g.id),
                          false,
                          !selectedPoints.length,
                        )}
                        {button(Pencil, "Изменить группу", () => group(g))}
                        {button(Trash2, "Удалить группу", () =>
                          open({
                            type: "confirm",
                            title: "Удалить группу?",
                            body: "Точки останутся в проекте.",
                            action: "Удалить",
                            go: () =>
                              commit(
                                {
                                  ...doc,
                                  groups: doc.groups.filter((a) => a !== g),
                                  points: doc.points.map((p) =>
                                    p.group_id === g.id
                                      ? { ...p, group_id: null }
                                      : p,
                                  ),
                                },
                                "Удаление группы",
                              ),
                          }),
                        )}
                      </div>
                    </div>
                  ))}
                </>
              )}
              {tab === "Виды" && (
                <>
                  <button className="secondary" onClick={bookmark}>
                    <Bookmark />
                    {tr("Сохранить текущий вид")}
                  </button>
                  {m.bookmarks.map((v: any, i: number) => (
                    <div className="row" key={i}>
                      <button
                        className="stretch"
                        onClick={() => run(() => restore(v))}
                      >
                        {v.name}
                      </button>
                      {button(Trash2, "Удалить вид", () =>
                        patchMap(
                          { bookmarks: m.bookmarks.filter((_, k) => i !== k) },
                          "Удаление вида",
                        ),
                      )}
                    </div>
                  ))}
                </>
              )}
            </div>
            {!!chosen.length && (
              <div className="selection">
                <div className="row">
                  <b className="stretch">
                    {one?.name || "Выбрано · " + chosen.length}
                  </b>
                  {button(X, "Снять выделение", () => select([]))}
                </div>
                <div className="row">
                  <button
                    className="secondary stretch"
                    onClick={() => edit(chosen[0], false, !one)}
                  >
                    <Pencil />
                    {tr("Изменить")}
                  </button>
                  {button(
                    chosen.every((o) => o.locked) ? Lock : Unlock,
                    "Блокировка",
                    () => lock(chosen),
                  )}
                  {button(Trash2, "Удалить", () => remove(chosen))}
                  <button
                    className="icon"
                    title={tr("Ещё")}
                    onClick={(e) => menuAt(e, more(chosen[0]))}
                  >
                    <Ellipsis />
                  </button>
                </div>
              </div>
            )}
          </aside>
        )}
        <div
          className={
            "content" +
            (!focus && rows && !prefs.pointsBottom ? " tableRight" : "")
          }
        >
          {!focus && prefs.showTools && (
            <div className="tools">
              {!side && button(PanelLeft, "Навигатор", () => panel(true))}
              {button(
                Undo2,
                "Отменить",
                () => undo(),
                false,
                !history.undo.length,
              )}
              {button(
                Redo2,
                "Вернуть",
                () => undo(true),
                false,
                !history.redo.length,
              )}
              <i />
              {prefs.toolbar.map(toolBtn)}
              <button
                className={drawTool ? "active" : ""}
                onClick={(e) => menuAt(e, drawings())}
              >
                <PenTool />
                <span>{tr(drawTool ? tools[tool] : "Рисовать")}</span>
                <ChevronDown />
              </button>
              {button(
                Magnet,
                "Привязка к вершинам",
                () => pref({ snap: !prefs.snap }),
                prefs.snap,
              )}
              <div className="stretch" />
              <form
                className="search"
                onSubmit={(e) => {
                  e.preventDefault();
                  run(locate);
                }}
              >
                <input
                  placeholder={tr("Поиск или координаты")}
                  value={search}
                  onChange={(e) => query(e.target.value)}
                />
                <button title={tr("Найти")}>
                  <Search />
                </button>
              </form>
              {button(FileOutput, "Экспорт", () =>
                open({ type: "export", ...options(map.current!, prefs) }),
              )}
            </div>
          )}
          <div
            className="stage"
            style={
              {
                "--base-filter":
                  "brightness(" +
                  prefs.brightness +
                  "%) saturate(" +
                  prefs.saturation +
                  "%) contrast(" +
                  prefs.contrast +
                  "%)",
              } as React.CSSProperties
            }
          >
            <div
              ref={viewport}
              className={"map " + (tool === "pan" ? "" : "drawing")}
            />
            {split < 100 && (
              <div className="compare" style={{ left: split + "%" }} />
            )}
            <div className="zoom">
              {button(Plus, "Приблизить", () => map.current?.zoom(1))}
              {button(Minus, "Отдалить", () => map.current?.zoom(-1))}
              <hr />
              {button(Maximize, "Вся карта", () => map.current?.fit())}
              {button(focus ? Minimize2 : Maximize2, "Фокус на карте", () =>
                full(!focus),
              )}
            </div>
            {tool !== "pan" && (
              <div className="instruction row">
                <b>{tr(tools[tool])}</b>
                {progress ? (
                  <>
                    <span>{progress}</span>
                    {map.current?.measure ? (
                      <>
                        {button(ChartColumn, "Отрезки", () =>
                          report(map.current!.measure!),
                        )}
                        <button className="primary" onClick={startMeasure}>
                          {tr("Сохранить")}
                        </button>
                      </>
                    ) : (
                      <>
                        {button(Undo2, "Убрать вершину", () =>
                          map.current?.back(),
                        )}
                        {button(Check, "Завершить", () =>
                          map.current?.finish(),
                        )}
                      </>
                    )}
                  </>
                ) : (
                  <small>
                    {tr(
                      tool === "select" || tool === "free" || tool === "lasso"
                        ? "Зажмите кнопку мыши"
                        : "Нажмите на карту",
                    )}
                  </small>
                )}
                {button(X, "Завершить режим", () => mode("pan"))}
              </div>
            )}
            {prefs.scale && cursor.scale > 0 && (
              <div className="scale">
                <div>
                  {dist(length)}
                  <small>
                    1 ∶{" "}
                    {Math.round((cursor.scale * 96) / 0.0254).toLocaleString(
                      "ru",
                    )}
                  </small>
                </div>
                <div
                  className="rule"
                  style={{ width: length / cursor.scale }}
                />
              </div>
            )}
            <div className="credit">
              {m.map_id === "mari_el"
                ? "© OpenStreetMap contributors"
                : m.source_type === "online_xyz"
                  ? attribution(m.provider_id, prefs)
                  : m.name}
            </div>
          </div>
          {!focus && (
            <>
              {prefs.statusBar && (
                <div className="bar">
                  <button onClick={() => table(!rows)}>
                    <Table2 />
                    {tr("Точки · ")}
                    {displayed.length}
                    {rows ? <ChevronDown /> : <ChevronUp />}
                  </button>
                  <div className="stretch" />
                  <small>{coords(cursor.xy, prefs.format)}</small>
                  <i />
                  <small>{m.name || providers[m.provider_id || "none"]}</small>
                </div>
              )}
              {rows && (
                <div className="sheet">
                  <table>
                    <thead>
                      <tr>
                        {[
                          ["object_number", "№"],
                          ["name", "Название"],
                          ["latitude", "Широта"],
                          ["longitude", "Долгота"],
                          ["category", "Категория"],
                          ["group_id", "Группа"],
                          ["description", "Описание"],
                        ].map(([key, title]) => (
                          <th
                            key={key}
                            onClick={() => order(sort === key ? "" : key)}
                          >
                            {tr(title)} {key === sort ? "↑" : ""}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {displayed
                        .slice(page * pageSize, page * pageSize + pageSize)
                        .map((o) => (
                          <tr
                            className={selected.includes(o.id) ? "picked" : ""}
                            key={o.id}
                            onClick={(e) => selectRow(o, e.ctrlKey)}
                            onDoubleClick={() => edit(o)}
                            onContextMenu={(e) => {
                              e.preventDefault();
                              context(coord(o), [e.clientX, e.clientY], o.id);
                            }}
                          >
                            <td>{o.object_number}</td>
                            <td>{o.name}</td>
                            <td>{o.latitude.toFixed(7)}</td>
                            <td>{o.longitude.toFixed(7)}</td>
                            <td>{o.category}</td>
                            <td>
                              {
                                doc.groups.find((g) => g.id === o.group_id)
                                  ?.name
                              }
                            </td>
                            <td>{o.description}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                  {pages(displayed.length)}
                </div>
              )}
            </>
          )}
        </div>
        {!focus &&
          (prefs.properties || (prefs.autoProperties && chosen.length > 0)) && (
            <section className="inspector">
              <div className="row">
                <h2 className="stretch">{tr("Свойства")}</h2>
                {button(X, "Закрыть", () =>
                  pref({ properties: false, autoProperties: false }),
                )}
              </div>
              {one ? (
                <>
                  <h3>{one.name}</h3>
                  {isPoint(one) ? (
                    <>
                      <small>{tr("Координаты")}</small>
                      <b>{coords(coord(one), prefs.format)}</b>
                      <button
                        onClick={() =>
                          navigator.clipboard
                            .writeText(coords(coord(one), prefs.format))
                            .catch(toast)
                        }
                      >
                        <Copy />
                        {tr("Копировать координаты")}
                      </button>
                      <small>{tr("Группа")}</small>
                      <span>
                        {doc.groups.find((g) => g.id === one.group_id)?.name ||
                          tr("Без группы")}
                      </span>
                      {one.category && (
                        <>
                          <small>{tr("Категория")}</small>
                          <span>{one.category}</span>
                        </>
                      )}
                      {one.zone_enabled && (
                        <>
                          <small>{tr("Радиус")}</small>
                          <span>{dist(one.radius_m, prefs.units)}</span>
                        </>
                      )}
                    </>
                  ) : (
                    <span>{summary(metrics(one), prefs.units)}</span>
                  )}
                  {one.description && <p>{one.description}</p>}
                  <button onClick={() => focusObject(one)}>
                    <LocateFixed />
                    {tr("Показать на карте")}
                  </button>
                  <button className="primary" onClick={() => edit(one)}>
                    <Pencil />
                    {tr("Изменить")}
                  </button>
                </>
              ) : chosen.length ? (
                <>
                  <b>
                    {tr("Выбрано")} · {chosen.length}
                  </b>
                  <button onClick={() => edit(chosen[0], false, true)}>
                    {tr("Стиль выбранных")}
                  </button>
                </>
              ) : (
                <small>{tr("Выберите объект на карте")}</small>
              )}
            </section>
          )}
      </div>

      {menu && (
        <div
          className="shield"
          onMouseDown={() => pop(null)}
          onContextMenu={(e) => {
            e.preventDefault();
            pop(null);
          }}
        >
          <div
            role="menu"
            style={{
              left: Math.max(4, Math.min(innerWidth - 300, menu.x)),
              top: Math.max(
                4,
                Math.min(innerHeight - menu.items.length * 38 - 22, menu.y),
              ),
            }}
            onMouseDown={(e) => e.stopPropagation()}
          >
            {menu.items.map(([label, Icon, action, disabled, key]) => (
              <button
                key={label}
                disabled={disabled}
                onClick={() => run(action)}
              >
                <Icon />
                {tr(label)}
                <kbd>{key}</kbd>
              </button>
            ))}
          </div>
        </div>
      )}
      {popup?.type === "edit" && (
        <Editor
          {...popup}
          source={source}
          groups={doc.groups}
          categories={categories}
          close={close}
          accept={saveEdit}
          error={toast}
        />
      )}
      {["about", "settings"].includes(popup?.type) && (
        <Preferences
          prefs={prefs}
          close={close}
          about={popup.type === "about"}
          apply={(p) => {
            pref(p);
            close();
          }}
        />
      )}
      {popup?.type === "updates" && (
        <Updates
          prefs={prefs}
          save={pref}
          close={close}
          release={popup.release}
          install={async () => {
            if (dirty && !(await store())) return;
            await tasks.current;
            await recovery("clear");
            await invoke("install_update");
            await getCurrentWindow().destroy();
          }}
        />
      )}
      {popup?.type === "layout" && (
        <Customize prefs={prefs} apply={pref} close={close} />
      )}
      {popup?.type === "offline" && (
        <Offline
          {...popup}
          prefs={{
            ...prefs,
            xyz:
              prefs.sources.find((s) => s.id === m.provider_id)?.url ??
              prefs.xyz,
          }}
          close={close}
          fit={(e) => map.current?.fit(e)}
        />
      )}
      {popup?.type === "binding" && (
        <Binding
          {...popup}
          close={close}
          apply={(o) =>
            applyRaster(popup.path, popup.image, o, popup.overlay, popup.index)
          }
        />
      )}
      {popup?.type === "import" && (
        <Importer
          path={popup.path}
          close={close}
          add={batch}
          existing={doc.points}
          bounds={
            map.current!.bounds.every(Number.isFinite)
              ? map.current!.bounds
              : map.current!.map.getView().calculateExtent()
          }
        />
      )}
      {popup?.type === "guard" && (
        <Dialog
          title={tr("Сохранить изменения?")}
          close={close}
          footer={
            <>
              <button onClick={close}>{tr("Отмена")}</button>
              <button
                onClick={() => {
                  close();
                  run(popup.go);
                }}
              >
                {tr("Не сохранять")}
              </button>
              <button
                className="primary"
                onClick={() =>
                  run(async () => {
                    if (await store()) {
                      close();
                      run(popup.go);
                    }
                  })
                }
              >
                {tr("Сохранить")}
              </button>
            </>
          }
        >
          <p>
            {name
              ? tr("Проект «") + name + tr("» изменён.")
              : tr("В проекте есть несохранённые изменения.")}
          </p>
          {message && <div className="error">{message}</div>}
        </Dialog>
      )}
      {popup?.type === "confirm" && (
        <Dialog
          title={popup.title}
          close={
            popup.no
              ? () => {
                  close();
                  run(popup.no);
                }
              : close
          }
          footer={
            <>
              <button
                onClick={() => {
                  close();
                  if (popup.no) run(popup.no);
                }}
              >
                {tr(popup.cancel || "Отмена")}
              </button>
              <button
                className="primary"
                onClick={() => {
                  close();
                  run(popup.go);
                }}
              >
                {tr(popup.action)}
              </button>
            </>
          }
        >
          <p>{translatedLabel(popup.body)}</p>
        </Dialog>
      )}
      {popup?.type === "ask" && (
        <Dialog
          title={popup.title}
          close={close}
          footer={
            <>
              <button onClick={close}>{tr("Отмена")}</button>
              <button
                className="primary"
                onClick={() => {
                  close();
                  run(() => popup.done(popup.fields));
                }}
              >
                {tr("Применить")}
              </button>
            </>
          }
        >
          <div className="form">
            {Object.keys(popup.fields).map((k) => (
              <label key={k}>
                {tr(k)}
                <input
                  value={popup.fields[k]}
                  onChange={(e) =>
                    open({
                      ...popup,
                      fields: { ...popup.fields, [k]: e.target.value },
                    })
                  }
                />
              </label>
            ))}
          </div>
        </Dialog>
      )}
      {popup?.type === "report" && (
        <Dialog title={popup.title} close={close}>
          <div className="keys">
            {popup.lines.map(([a, b, go]: any[], i: number) => (
              <div key={i}>
                {tr(a)}
                <b>{typeof b === "string" ? tr(b) : b}</b>
                {go &&
                  button(
                    b === "Указать файл" ? FolderOpen : LocateFixed,
                    b === "Указать файл" ? b : "Показать",
                    go,
                  )}
              </div>
            ))}
          </div>
        </Dialog>
      )}
      {popup?.type === "recent" && (
        <Dialog
          title={tr(popup.maps ? "Недавние карты" : "Недавние проекты")}
          close={close}
          footer={
            <button
              onClick={() => {
                run(() => track(undefined, true, !!popup.maps));
                close();
              }}
            >
              {tr("Очистить список")}
            </button>
          }
        >
          <div className="form">
            {(popup.maps ? maps : recent).map((p) => (
              <button
                key={p}
                className="recent"
                title={p}
                onClick={() => {
                  close();
                  run(() => input([p], popup.maps ? "map" : "auto"));
                }}
              >
                <FolderOpen />
                {base(p)}
                <small>{p}</small>
              </button>
            ))}
          </div>
        </Dialog>
      )}
      {popup?.type === "history" && (
        <Dialog
          title={tr("История")}
          close={close}
          footer={
            <>
              <button disabled={!history.undo.length} onClick={() => undo()}>
                <Undo2 />
                {tr("Отменить")}
              </button>
              <button
                disabled={!history.redo.length}
                onClick={() => undo(true)}
              >
                <Redo2 />
                {tr("Вернуть")}
              </button>
            </>
          }
        >
          <div className="keys">
            {[...history.redo].map(([, s], i) => (
              <div key={i}>
                <small>{tr(s)}</small>
                <Redo2 />
              </div>
            ))}
            {[...history.undo].reverse().map(([, s], i) => (
              <div key={i}>
                {tr(s)}
                <Undo2 />
              </div>
            ))}
          </div>
          {!history.undo.length && !history.redo.length && "Изменений пока нет"}
        </Dialog>
      )}
      {popup?.type === "export" && (
        <Dialog
          wide
          title={tr("Экспорт")}
          close={close}
          footer={
            <>
              <button onClick={close}>{tr("Отмена")}</button>
              <button
                className="primary"
                onClick={() =>
                  run(async () => {
                    const format = popup.format || "png";
                    close();
                    if (["png", "jpg", "pdf", "world"].includes(format))
                      return snapshot(format);
                    const list =
                      popup.scope === "selected"
                        ? chosen
                        : popup.scope === "filter"
                          ? visible
                          : all;
                    if (!list.length) throw Error("Нет объектов для экспорта");
                    return exportData(list, format, fmtName(name), doc.groups, {
                      ...popup,
                      origin: source,
                    });
                  })
                }
              >
                <Download />
                {tr("Экспортировать")}
              </button>
            </>
          }
        >
          <div className="form">
            <label>
              {tr("Формат")}
              <select
                value={popup.format || "png"}
                onChange={(e) => open({ ...popup, format: e.target.value })}
              >
                {Object.entries({
                  png: "Карта · PNG",
                  jpg: "Карта · JPEG",
                  pdf: "Карта · PDF",
                  world: "Карта с привязкой · PNG, PGW и PRJ в ZIP",
                  csv: "Точки · CSV",
                  txt: "Точки · TXT",
                  xlsx: "Точки · Excel",
                  vertices: "Объекты и вершины · CSV",
                  verticesXlsx: "Объекты и вершины · Excel",
                  geojson: "GeoJSON",
                  kml: "KML",
                  kmz: "KMZ",
                  gpx: "GPX",
                  gpkg: "GeoPackage",
                  shp: "Shapefile · ZIP",
                }).map(([k, v]) => (
                  <option key={k} value={k}>
                    {tr(v)}
                  </option>
                ))}
              </select>
            </label>
            {["png", "jpg", "pdf", "world"].includes(popup.format || "png") && (
              <LayoutOptions
                screen={map.current!.map.getSize()!}
                value={popup}
                set={open}
                preview={() =>
                  sheet(map.current!, doc, prefs, selected, popup, name).then(
                    (r) => r.canvas,
                  )
                }
              />
            )}
            {["csv", "txt", "xlsx"].includes(popup.format) && (
              <details>
                <summary>
                  {tr("Поля таблицы")} · {(popup.columns || defaults).length}
                </summary>
                <div className="form">
                  <div className="row">
                    <label>
                      {tr("Система координат")}
                      <CRSField
                        value={popup.crs ?? "EPSG:4326"}
                        set={(crs) => open({ ...popup, crs })}
                      />
                    </label>
                    {popup.format !== "xlsx" && (
                      <label>
                        {tr("Разделитель")}
                        <select
                          value={
                            popup.delimiter ||
                            (popup.format === "csv" ? ";" : "\t")
                          }
                          onChange={(e) =>
                            open({ ...popup, delimiter: e.target.value })
                          }
                        >
                          <option value=";">;</option>
                          <option value=",">,</option>
                          <option value={"\t"}>{tr("Табуляция")}</option>
                        </select>
                      </label>
                    )}
                  </div>
                  <div className="row">
                    <NumberBox
                      label="Знаков после запятой · DD"
                      min={0}
                      max={14}
                      step="1"
                      value={popup.dd ?? NaN}
                      set={(n) =>
                        open({
                          ...popup,
                          dd: Number.isFinite(n) ? n : undefined,
                        })
                      }
                    />
                    <NumberBox
                      label="Знаков после запятой · X/Y"
                      min={0}
                      max={14}
                      step="1"
                      value={popup.projected ?? NaN}
                      set={(n) =>
                        open({
                          ...popup,
                          projected: Number.isFinite(n) ? n : undefined,
                        })
                      }
                    />
                    {popup.format !== "xlsx" && (
                      <Tick
                        label="UTF-8 BOM"
                        value={popup.bom !== false}
                        set={(bom) => open({ ...popup, bom })}
                      />
                    )}
                  </div>
                  <div className="row">
                    <button
                      onClick={() =>
                        open({ ...popup, columns: Object.keys(exportColumns) })
                      }
                    >
                      {tr("Выделить всё")}
                    </button>
                    <button
                      onClick={() => open({ ...popup, columns: defaults })}
                    >
                      {tr("Сбросить")}
                    </button>
                  </div>
                  <div className="columns">
                    {Object.entries(exportColumns).map(([k, t]) => (
                      <Tick
                        key={k}
                        label={t}
                        value={(popup.columns || defaults).includes(k)}
                        set={(v) => {
                          const current: string[] = popup.columns || defaults;
                          open({
                            ...popup,
                            columns: v
                              ? [...current, k]
                              : current.filter((n) => n !== k),
                          });
                        }}
                      />
                    ))}
                  </div>
                </div>
              </details>
            )}
            {popup.format === "kmz" && (
              <Tick
                label="Включить файлы вложений в KMZ"
                value={!!popup.withFiles}
                set={(withFiles) => open({ ...popup, withFiles })}
              />
            )}
            {!["png", "jpg", "pdf", "world"].includes(
              popup.format || "png",
            ) && (
              <label>
                {tr("Объекты")}
                <select
                  value={popup.scope || "all"}
                  onChange={(e) => open({ ...popup, scope: e.target.value })}
                >
                  <option value="all">{tr("Весь проект")}</option>
                  <option value="filter">{tr("По фильтру")}</option>
                  <option value="selected">{tr("Выбранные")}</option>
                </select>
              </label>
            )}
          </div>
        </Dialog>
      )}
      {(busy || message) && (
        <div className="toast" role="status">
          {busy || message}
        </div>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
