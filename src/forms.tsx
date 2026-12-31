import { fromLonLat } from "ol/proj";
import { legacyData, type Preset } from "./legacy";
import { CRSField } from "./projections";
import { tr, language, translatedLabel } from "./language";
import { invoke } from "@tauri-apps/api/core";
import {
  Send,
  Mail,
  ArrowRight,
  ImagePlus,
  Paperclip,
  Trash2,
  X,
} from "lucide-react";
import React, { useEffect, useRef, useState } from "react";
import {
  channels,
  uid,
  validateTemplate,
  tokenPattern,
  coord,
  coords,
  folders,
  isPoint,
  lookup,
  marker,
  metrics,
  parseCoords,
  rgb,
  setShape,
  summary,
  symbols,
  tools,
  valid,
  type AnyObj,
  type Group,
  type Overlay,
  type Point,
  type Prefs,
  type XY,
} from "./domain";
import {
  detect,
  fields,
  fromTable,
  table,
  type Batch,
  type Table,
} from "./exchange";
import { base, desktop, choose, customIcon, ext, read, save } from "./files";
import { affineFit, type Raster } from "./raster";
import { cacheSize, clearCache } from "./tiles";
export function Dialog({
  title,
  children,
  close,
  wide = false,
  footer,
}: {
  title: string;
  children: React.ReactNode;
  close: () => void;
  wide?: boolean;
  footer?: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <header>
        <h2>{translatedLabel(title)}</h2>
        <button aria-label={tr("Закрыть")} onClick={close}>
          <X />
        </button>
      </header>
      <section>{children}</section>
      {footer && <footer>{footer}</footer>}
    </dialog>
  );
}
export function Tabs({
  tabs,
  value,
  onChange,
}: {
  tabs: string[];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="tabs">
      {tabs.map((t) => (
        <button
          key={t}
          className={value === t ? "active" : ""}
          onClick={() => onChange(t)}
        >
          {tr(t)}
        </button>
      ))}
    </div>
  );
}
export function NumberBox({
  value,
  set,
  min,
  max,
  label,
  step = "any",
}: {
  value: number;
  set: (n: number) => void;
  min?: number;
  max?: number;
  label: string;
  step?: string;
}) {
  return (
    <label>
      {tr(label)}
      <input
        type="number"
        step={step}
        min={min}
        max={max}
        value={Number.isFinite(value) ? value : ""}
        onChange={(e) => set(e.target.valueAsNumber)}
      />
    </label>
  );
}
export function Tick({
  value,
  set,
  label,
}: {
  value?: boolean;
  set: (v: boolean) => void;
  label: string;
}) {
  return (
    <label className="tick">
      <input
        type="checkbox"
        checked={!!value}
        onChange={(e) => set(e.target.checked)}
      />
      {tr(label)}
    </label>
  );
}
export function SymbolView({
  id,
  size = 25,
  color,
}: {
  id: string;
  size?: number;
  color?: string;
}) {
  if (id.startsWith("png:"))
    return (
      <img
        width={size}
        height={size}
        src={"data:image/png;base64," + id.slice(4)}
      />
    );
  const s = lookup.get(id) || symbols[0];
  return (
    <svg
      style={{ width: size, height: size, color }}
      className={s.group}
      viewBox="-54 -54 108 108"
    >
      <path d={s.path} fill="currentColor" fillRule="evenodd" />
    </svg>
  );
}
function Gallery({
  value,
  chooseId,
}: {
  value: string;
  chooseId: (s: string) => void;
}) {
  const [group, setGroup] = useState(""),
    [query, setQuery] = useState("");
  const [fav, star] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem("favoriteSymbols") || "[]"),
  );
  const list = symbols.filter(
    (s) =>
      (!group ||
        group === s.group ||
        (group === "fav" && fav.includes(s.id))) &&
      (s.ru + " " + s.en + " " + s.id)
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return (
    <div className="gallery">
      <div className="row">
        <input
          aria-label={tr("Поиск формы")}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={tr("Найти форму")}
        />
        <select value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="">{tr("Все категории")}</option>
          <option value="fav">{tr("Избранное")}</option>
          {Object.entries(folders).map(([k, v]) => (
            <option key={k} value={k}>
              {v[language() === "en" ? 1 : 0]}
            </option>
          ))}
        </select>
        <button
          title={tr("Добавить или убрать из избранного")}
          onClick={() => {
            const next = fav.includes(value)
              ? fav.filter((x) => x !== value)
              : [...fav, value];
            localStorage.setItem("favoriteSymbols", JSON.stringify(next));
            star(next);
          }}
        >
          {fav.includes(value) ? "★" : "☆"}
        </button>
      </div>
      <div className="symbols">
        {list.map((s) => (
          <button
            className={s.id === value ? "active" : ""}
            key={s.id}
            onClick={() => chooseId(s.id)}
          >
            <SymbolView id={s.id} />
            {language() === "en" ? s.en : s.ru}
          </button>
        ))}
        {!list.length && <p>{tr("Нет совпадений")}</p>}
      </div>
    </div>
  );
}
export function Editor({
  obj,
  groups,
  source,
  close,
  accept,
  bulk = false,
  fresh = false,
  categories = [],
  firstTab = "Основное",
  error,
}: {
  obj: AnyObj;
  groups: Group[];
  source: string;
  close: () => void;
  accept: (p: AnyObj, changes: Record<string, any>) => void;
  bulk?: boolean;
  fresh?: boolean;
  categories?: string[];
  firstTab?: string;
  error: (e: unknown) => void;
}) {
  const [o, set] = useState<AnyObj>(obj),
    [tab, show] = useState(bulk ? "Оформление" : firstTab),
    [edits, update] = useState<Record<string, any>>({}),
    [warning, warn] = useState("");
  const [xy, location] = useState(isPoint(obj) ? coords(coord(obj)) : "");
  const pt = isPoint(o);
  function patch(v: Record<string, any>) {
    set({ ...o, ...v });
    update({ ...edits, ...v });
    warn("");
  }
  const color = (key: string, name: string) => (
    <label>
      {tr(name)}
      <input
        type="color"
        value={pt ? rgb(o, key) : o[key] || "#5752c9"}
        onChange={(e) =>
          patch(pt ? channels(e.target.value, key) : { [key]: e.target.value })
        }
      />
    </label>
  );
  const num = (
    key: string,
    name: string,
    min: number,
    max: number,
    def = 0,
  ) => (
    <NumberBox
      label={name}
      value={o[key] ?? def}
      min={min}
      max={max}
      set={(n) => patch({ [key]: n })}
    />
  );
  const field = (key: string, name: string) => (
    <label>
      {tr(name)}
      <input
        list={key === "category" ? "category-options" : undefined}
        value={o[key] || ""}
        onChange={(e) => patch({ [key]: e.target.value })}
      />
    </label>
  );
  const tick = (key: string, name: string) => (
    <Tick label={name} value={o[key]} set={(v) => patch({ [key]: v })} />
  );
  const tabs = bulk
    ? ["Оформление", "Основное", ...(pt ? ["Зона"] : [])]
    : [
        "Основное",
        "Координаты",
        "Оформление",
        ...(pt ? ["Зона"] : []),
        "Вложения",
      ];
  function apply() {
    if (!bulk && !o.name.trim()) {
      warn("Укажите название");
      return;
    }
    if (
      Object.values(o).some(
        (v) => typeof v === "number" && !Number.isFinite(v),
      ) ||
      o.opacity < 0 ||
      o.opacity > 100 ||
      (pt &&
        (o.size < 4 ||
          o.size > 50 ||
          o.radius_m < 0 ||
          o.radius_m > 1e7 ||
          o.stroke_width < 0 ||
          o.stroke_width > 10 ||
          o.zone_opacity < 0 ||
          o.zone_opacity > 100))
    ) {
      warn("Проверьте размер, радиус и прозрачность");
      return;
    }
    if (pt && !bulk) {
      const pos =
        xy === coords(coord(obj as Point))
          ? coord(obj as Point)
          : parseCoords(xy);
      if (!valid(pos)) {
        warn("Введите широту и долготу в градусах");
        return;
      }
      accept({ ...o, latitude: pos[1], longitude: pos[0] }, edits);
    } else accept(o, edits);
  }
  return (
    <Dialog
      wide
      title={
        bulk
          ? "Изменить выбранные объекты"
          : fresh
            ? pt
              ? "Добавить точку"
              : tools[o.tool] || "Новая фигура"
            : "Свойства объекта"
      }
      close={close}
      footer={
        <>
          <span className="error">{tr(warning)}</span>
          <button onClick={close}>{tr("Отмена")}</button>
          <button className="primary" onClick={apply}>
            {tr(fresh ? "Добавить" : "Сохранить")}
          </button>
        </>
      }
    >
      <Tabs tabs={tabs} value={tab} onChange={show} />
      <div className="form">
        {tab === "Основное" && (
          <>
            {!bulk &&
              field(
                "name",
                pt
                  ? "Название"
                  : o.kind === "text"
                    ? "Текст"
                    : "Название объекта",
              )}
            {pt ? (
              <>
                <div className="row">
                  {!bulk && field("object_number", "Номер")}
                  {field("category", "Категория")}
                  <datalist id="category-options">
                    {categories.map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </datalist>
                </div>
                <label>
                  {tr("Группа")}
                  <select
                    value={o.group_id || ""}
                    onChange={(e) =>
                      patch({ group_id: e.target.value || null })
                    }
                  >
                    <option value="">{tr("Без группы")}</option>
                    {groups.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              field("folder", "Папка")
            )}
            <label>
              {tr("Описание")}
              <textarea
                rows={3}
                value={o.description || ""}
                onChange={(e) => patch({ description: e.target.value })}
              />
            </label>
            <div className="row">
              {tick("visible", "На карте")}
              {tick("locked", "Заблокировать")}
            </div>
          </>
        )}
        {tab === "Координаты" &&
          (pt ? (
            <>
              <label>
                {tr("Широта, долгота · DD или DMS")}
                <input value={xy} onChange={(e) => location(e.target.value)} />
              </label>
              {valid(parseCoords(xy)) && (
                <>
                  <output>{coords(parseCoords(xy), "DMS")}</output>
                  <output>
                    EPSG:3857 · {coords(parseCoords(xy), "EPSG:3857")}
                  </output>
                </>
              )}
            </>
          ) : (
            <>
              <p>{summary(metrics(o))}</p>
              {o.coordinates.map((p: XY, i: number) => (
                <div className="row" key={i}>
                  <span>{i + 1}</span>
                  <NumberBox
                    label="Широта"
                    value={p[1]}
                    set={(n) =>
                      patch({
                        coordinates: o.coordinates.map((a: XY, j: number) =>
                          i === j ? [a[0], n] : a,
                        ),
                      })
                    }
                  />
                  <NumberBox
                    label="Долгота"
                    value={p[0]}
                    set={(n) =>
                      patch({
                        coordinates: o.coordinates.map((a: XY, j: number) =>
                          i === j ? [n, a[1]] : a,
                        ),
                      })
                    }
                  />
                  <button
                    onClick={() =>
                      patch({
                        coordinates: o.coordinates.filter(
                          (_: any, j: number) => i !== j,
                        ),
                      })
                    }
                  >
                    <Trash2 />
                  </button>
                </div>
              ))}
            </>
          ))}
        {tab === "Оформление" &&
          (pt ? (
            <>
              <div className="preview">
                <SymbolView
                  id={marker(o)}
                  color={rgb(o)}
                  size={Math.max(o.size, 24)}
                />
                <b>
                  {lookup.get(marker(o))?.[language() === "en" ? "en" : "ru"] ||
                    tr("Свой значок")}
                </b>
                <button
                  onClick={async () => {
                    try {
                      const [f] = await choose(["png", "svg"]);
                      if (f)
                        patch({
                          ...setShape(await customIcon(f)),
                          size: Math.max(o.size, 24),
                        });
                    } catch (e) {
                      warn(String(e));
                    }
                  }}
                >
                  <ImagePlus /> PNG / SVG
                </button>
              </div>
              <Gallery value={marker(o)} chooseId={(v) => patch(setShape(v))} />
              <div className="row">
                {num("size", "Размер, px", 4, 50)}
                {color("", "Цвет")}
                {num("opacity", "Видимость, %", 0, 100)}
                {color("stroke_", "Обводка")}
                {num("stroke_width", "Толщина, px", 0, 10)}
              </div>
            </>
          ) : (
            <>
              <div className="row">
                {color("color", "Контур")}
                {num("width", "Толщина", 1, 20, 3)}
                {num("opacity", "Видимость, %", 0, 100, 100)}
                {num("font", "Шрифт", 8, 60, 13)}
              </div>
              <label>
                {tr("Линия")}
                <select
                  value={o.dash || "solid"}
                  onChange={(e) => patch({ dash: e.target.value })}
                >
                  <option value="solid">{tr("Сплошная")}</option>
                  <option value="dash">{tr("Штриховая")}</option>
                  <option value="dot">{tr("Пунктирная")}</option>
                  <option value="dashdot">{tr("Штрихпунктирная")}</option>
                </select>
              </label>
              {o.kind === "polygon" && (
                <div className="row">
                  {color("fill", "Заливка")}
                  {num("alpha", "Заливка, %", 0, 100, 20)}
                  {tick("hatch", "Штриховка")}
                </div>
              )}
              <div className="row">
                {tick("label", "Название")}
                {tick("metrics", "Размеры")}
                {o.kind === "line" && tick("closed", "Замкнуть")}
              </div>
            </>
          ))}
        {tab === "Зона" && (
          <>
            {tick("zone_enabled", "Показывать зону вокруг точки")}
            <div className="row">
              {num("radius_m", "Радиус, м", 0, 1e7)}
              {color("zone_", "Цвет")}
              {num("zone_opacity", "Заливка, %", 0, 100)}
            </div>
            <div className="row">
              {color("zone_border_", "Обводка")}
              {num("zone_border_width", "Толщина", 0, 10)}
              <label>
                {tr("Контур")}
                <select
                  value={o.zone_border_style}
                  onChange={(e) => patch({ zone_border_style: e.target.value })}
                >
                  <option value="solid">{tr("Сплошной")}</option>
                  <option value="dash">{tr("Штрихи")}</option>
                  <option value="dot">{tr("Точки")}</option>
                </select>
              </label>
            </div>
          </>
        )}
        {tab === "Вложения" && (
          <>
            <button
              className="secondary"
              onClick={async () => {
                const add = await choose([], true);
                if (add.length)
                  patch({
                    attachments: [
                      ...new Set([...(o.attachments || []), ...add]),
                    ],
                  });
              }}
            >
              <Paperclip />
              {tr("Прикрепить файлы")}
            </button>
            {(o.attachments || []).map((file: string) => (
              <div className="row" key={file}>
                <span title={file}>{base(file)}</span>
                {["jpg", "jpeg", "png", "webp"].includes(ext(file)) && (
                  <button
                    onClick={async () => {
                      try {
                        const bytes = await read(file).catch(() =>
                          read(file, source),
                        );
                        const image = new Image();
                        image.src = URL.createObjectURL(new Blob([bytes]));
                        await image.decode();
                        const modal = document.createElement("dialog");
                        modal.className = "viewer";
                        modal.append(image);
                        modal.onclick = () => modal.close();
                        modal.onclose = () => {
                          URL.revokeObjectURL(image.src);
                          modal.remove();
                        };
                        document.body.append(modal);
                        modal.showModal();
                      } catch {
                        warn("Не удалось открыть, проверьте путь");
                      }
                    }}
                  >
                    {tr("Просмотр")}
                  </button>
                )}
                {desktop && (
                  <button
                    onClick={() =>
                      invoke("open_attachment", {
                        path: file,
                        origin: source || null,
                      }).catch((e) => warn(String(e)))
                    }
                  >
                    {tr("Открыть файл")}
                  </button>
                )}
                <button onClick={() => navigator.clipboard.writeText(file)}>
                  {tr("Копировать путь")}
                </button>
                <button
                  onClick={() =>
                    patch({
                      attachments: o.attachments.filter(
                        (s: string) => s !== file,
                      ),
                    })
                  }
                >
                  <Trash2 />
                </button>
              </div>
            ))}
          </>
        )}
      </div>
    </Dialog>
  );
}

export function Importer({
  path,
  close,
  add,
  existing,
  bounds,
}: {
  existing: Point[];
  bounds: number[];
  path: string;
  close: () => void;
  add: (v: Batch) => void;
}) {
  const [pasted, paste] = useState(""),
    [heading, hasHeading] = useState(!!path);
  const [header, rowNumber] = useState(1),
    [skip, duplicates] = useState(false),
    [outside, limit] = useState(false);
  const [t, set] = useState<Table>(),
    [map, bind] = useState<Record<string, number>>({}),
    [sheet, pick] = useState(0),
    [encoding, enc] = useState("auto"),
    [delimiter, sep] = useState(""),
    [crs, system] = useState("EPSG:4326"),
    [error, fail] = useState(""),
    [preview, check] = useState<Batch>();
  const [presets, persist] = useState<Preset[]>(() =>
    JSON.parse(localStorage.getItem("table-presets") || "[]"),
  );
  const [preset, rename] = useState(""),
    pending = useRef<Preset | null>(null);
  function store(items: Preset[]) {
    localStorage.setItem("table-presets", JSON.stringify(items));
    persist(items);
  }
  function load(preset: Preset) {
    rename(preset.name);
    system(preset.crs);
    rowNumber(preset.header || 1);
    if (
      (preset.header || 1) === header &&
      preset.encoding === encoding &&
      preset.delimiter === delimiter &&
      t
    ) {
      apply(t, preset);
      return;
    }
    pending.current = preset;
    enc(preset.encoding);
    sep(preset.delimiter);
  }
  function apply(v: Table, item: Preset) {
    bind(
      Object.fromEntries(
        Object.keys(fields).map((k) => {
          const name = item.fields[k];
          return [k, name ? v.fields.indexOf(name) : -1];
        }),
      ),
    );
  }
  useEffect(() => {
    let alive = true;
    set(undefined);
    fail("");
    check(undefined);
    if (!path && !pasted.trim()) return;
    table(
      path,
      sheet,
      path ? encoding : "utf-8",
      delimiter,
      header,
      path ? undefined : pasted,
      heading,
    )
      .then((v) => {
        if (alive) {
          set(v);
          if (pending.current) {
            apply(v, pending.current);
            pending.current = null;
          } else bind(detect(v));
        }
      })
      .catch((e) => {
        if (alive) fail(String(e));
      });
    return () => {
      alive = false;
    };
  }, [path, sheet, encoding, delimiter, header, pasted, heading]);
  function review() {
    if (
      (map.latitude >= 0 && map.latitude === map.longitude) ||
      (map.lat_deg >= 0 && map.lat_deg === map.lon_deg)
    ) {
      fail(tr("Для X и Y выберите разные столбцы"));
      return;
    }
    const b = fromTable(t!, map, crs, heading ? header : header - 1);
    const key = (p: Point) =>
      p.latitude.toFixed(7) + "," + p.longitude.toFixed(7);
    const known = new Set(existing.map(key));
    let repeated = 0,
      beyond = 0;
    b.points = b.points.filter((p) => {
      if (outside) {
        const [x, y] = fromLonLat(coord(p));
        if (x < bounds[0] || y < bounds[1] || x > bounds[2] || y > bounds[3]) {
          beyond++;
          return false;
        }
      }
      if (skip && known.has(key(p))) {
        repeated++;
        return false;
      }
      known.add(key(p));
      return true;
    });
    if (repeated) b.errors.push(tr("Дубли координат") + " · " + repeated);
    if (beyond) b.errors.push(tr("Вне карты") + " · " + beyond);
    check(b);
  }
  return (
    <Dialog
      wide
      title={
        path ? "Импорт · " + base(path) : tr("Координаты из буфера обмена")
      }
      close={close}
      footer={
        <>
          <button onClick={close}>{tr("Отмена")}</button>
          {preview ? (
            <>
              <button onClick={() => check(undefined)}>{tr("Назад")}</button>
              <button
                className="primary"
                disabled={!preview.points.length}
                onClick={() => add({ ...preview, errors: [] })}
              >
                {tr("Добавить ")}
                {preview.points.length}
              </button>
            </>
          ) : (
            <button
              className="primary"
              disabled={
                !t ||
                !(
                  (map.latitude >= 0 && map.longitude >= 0) ||
                  (crs === "EPSG:4326" && map.lat_deg >= 0 && map.lon_deg >= 0)
                )
              }
              onClick={review}
            >
              {tr("Проверить строки ")}
              <ArrowRight />
            </button>
          )}
        </>
      }
    >
      {preview ? (
        <>
          <h3>
            {tr("Готово к добавлению · ")}
            {preview.points.length} {tr("из ")}
            {t?.rows.length}
          </h3>
          {preview.errors.length > 0 && (
            <div className="error">
              {tr("Строки с ошибками будут пропущены")}
              {preview.errors.map((e, i) => (
                <div key={i}>{e}</div>
              ))}
            </div>
          )}
          <table>
            <tbody>
              {preview.points.slice(0, 20).map((p) => (
                <tr key={p.id}>
                  <td>{p.object_number}</td>
                  <td>{p.name}</td>
                  <td>{coords(coord(p))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <div className="form">
          <div className="row">
            {!path && (
              <label>
                {tr("Вставьте строки таблицы")}
                <textarea
                  rows={4}
                  autoFocus
                  placeholder={"X\tY\t" + tr("Название")}
                  value={pasted}
                  onChange={(e) => paste(e.target.value)}
                />
              </label>
            )}
          </div>
          <div className="row">
            {ext(path) === "xlsx" ? (
              <label>
                {tr("Лист")}
                <select value={sheet} onChange={(e) => pick(+e.target.value)}>
                  {t?.sheets?.map((s, i) => (
                    <option key={i} value={i}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <>
                {path ? (
                  <label>
                    {tr("Кодировка")}
                    <select
                      value={encoding}
                      onChange={(e) => enc(e.target.value)}
                    >
                      <option value="auto">{tr("Авто")}</option>
                      <option>utf-8</option>
                      <option>windows-1251</option>
                    </select>
                  </label>
                ) : (
                  <Tick
                    label="Первая строка содержит заголовки"
                    value={heading}
                    set={hasHeading}
                  />
                )}
                <label>
                  {tr("Разделитель")}
                  <select
                    value={delimiter}
                    onChange={(e) => sep(e.target.value)}
                  >
                    {[
                      "Авто",
                      "Запятая",
                      "Точка с запятой",
                      "Табуляция",
                      "Пробел",
                    ].map((l, i) => (
                      <option key={i} value={["", ",", ";", "\t", " "][i]}>
                        {tr(l)}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            <label>
              {tr("Система координат")}
              <CRSField value={crs} set={system} />
            </label>
          </div>
          <div className="row">
            <NumberBox
              label={tr(heading ? "Строка заголовков" : "Начать со строки")}
              min={1}
              max={100000}
              step="1"
              value={header}
              set={(v) => rowNumber(Math.max(1, Math.floor(v) || 1))}
            />
            <Tick
              label="Пропускать дубли координат"
              value={skip}
              set={duplicates}
            />
            <Tick label="Только в пределах карты" value={outside} set={limit} />
          </div>
          {error && <p className="error">{error}</p>}
          {t && (
            <>
              <div className="row">
                <select
                  aria-label={tr("Шаблоны импорта")}
                  value=""
                  onChange={(e) => load(presets[+e.target.value])}
                >
                  <option value="" disabled>
                    {tr("Шаблоны импорта")}
                  </option>
                  {presets.map((item, i) => (
                    <option key={item.name} value={i}>
                      {item.name}
                    </option>
                  ))}
                </select>
                <input
                  placeholder={tr("Название шаблона")}
                  value={preset}
                  onChange={(e) => rename(e.target.value)}
                />
                <button
                  className="secondary"
                  disabled={!preset.trim()}
                  onClick={() =>
                    store([
                      ...presets.filter((p) => p.name !== preset),
                      {
                        name: preset,
                        header,
                        crs,
                        delimiter,
                        encoding,
                        fields: Object.fromEntries(
                          Object.entries(map).map(([k, i]) => [
                            k,
                            t.fields[i] || "",
                          ]),
                        ),
                      },
                    ])
                  }
                >
                  {tr("Сохранить")}
                </button>
                <button
                  title={tr("Удалить шаблон")}
                  disabled={!presets.some((p) => p.name === preset)}
                  onClick={() => {
                    store(presets.filter((p) => p.name !== preset));
                    rename("");
                  }}
                >
                  <Trash2 />
                </button>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {t.fields.map((s, i) => (
                        <th key={i}>{s}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {t.rows.slice(0, 4).map((r, i) => (
                      <tr key={i}>
                        {r.map((v, j) => (
                          <td key={j}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="columns">
                {Object.entries(fields).map(([k, names]) => (
                  <label key={k}>
                    {tr(
                      k === "latitude"
                        ? "Широта / Y"
                        : k === "longitude"
                          ? "Долгота / X"
                          : names[0],
                    )}
                    <select
                      value={map[k]}
                      onChange={(e) => bind({ ...map, [k]: +e.target.value })}
                    >
                      <option value={-1}>{tr("Пропустить")}</option>
                      {t.fields.map((v, i) => (
                        <option key={i} value={i}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </Dialog>
  );
}
export function Binding({
  image,
  path,
  close,
  apply,
  original,
}: {
  original?: Overlay;
  image: Raster;
  path: string;
  close: () => void;
  apply: (o: Overlay) => void;
}) {
  const [mode, set] = useState(image.affine ? "Матрица" : "Границы"),
    [system, crs] = useState(image.crs || "EPSG:4326"),
    [west, w] = useState(""),
    [east, e] = useState(""),
    [south, s] = useState(""),
    [north, n] = useState(""),
    [mat, m] = useState(image.affine?.join(" ") || ""),
    [pairs, update] = useState<number[][]>(() =>
      (original?.control_points || []).map((p: any, i: number) =>
        Array.isArray(p)
          ? [...p.slice(0, 4), 1, i]
          : [
              p.pixel_x,
              p.pixel_y,
              p.target_x,
              p.target_y,
              p.enabled === false ? 0 : 1,
              i,
            ],
      ),
    ),
    [error, fail] = useState("");
  const holder = useRef<HTMLDivElement>(null);
  const enabled = pairs.filter((r) => r[4] !== 0);
  function residuals() {
    try {
      const [a, b, c, d, e, f] = affineFit(enabled);
      return pairs.map(([u, v, x, y]) => {
        const dx = a * u + b * v + c - x,
          dy = d * u + e * v + f - y;
        return {
          residual_x: dx,
          residual_y: dy,
          residual_total: Math.hypot(dx, dy),
        };
      });
    } catch {
      return [];
    }
  }
  const offsets = residuals();
  const rms = offsets.length
    ? Math.sqrt(
        offsets.reduce(
          (sum, o, i) => sum + (pairs[i][4] !== 0 ? o.residual_total ** 2 : 0),
          0,
        ) / enabled.length,
      )
    : null;
  useEffect(() => {
    holder.current?.replaceChildren(image.canvas);
  }, []);
  async function confirm(exportOnly = false) {
    try {
      let affine: number[] = [];
      if (mode === "Границы") {
        if (
          !west ||
          !east ||
          !north ||
          !south ||
          +east <= +west ||
          +south >= +north
        )
          throw Error("Укажите границы изображения");
        affine = [
          (+east - +west) / image.original[0],
          0,
          +west,
          0,
          (+south - +north) / image.original[1],
          +north,
        ];
      } else if (mode === "Матрица")
        affine = mat.trim().split(/\s+/).map(Number);
      else affine = affineFit(enabled);
      if (
        affine.length !== 6 ||
        !affine.every(Number.isFinite) ||
        affine[0] * affine[4] === affine[1] * affine[3]
      )
        throw Error("Проверьте параметры привязки");
      if (exportOnly) {
        const [a, b, c, d, e, f] = affine;
        const kind =
          ext(path) === "png"
            ? "pgw"
            : ext(path).startsWith("t")
              ? "tfw"
              : ext(path) === "webp"
                ? "wld"
                : "jgw";
        const stem = base(path).replace(/\.[^.]+$/, "");
        const output = await save(
          stem + "." + kind,
          [a, d, b, e, c + (a + b) / 2, f + (d + e) / 2].join("\r\n"),
        );
        if (output) await save(stem + ".prj", system);
        return;
      }
      apply({
        ...original,
        path,
        affine,
        crs: system,
        visible: original?.visible ?? true,
        opacity: original?.opacity ?? 0.8,
        control_points:
          mode !== "По точкам"
            ? original?.control_points
            : pairs.map(([pixel_x, pixel_y, target_x, target_y], i) => ({
                id: crypto.randomUUID(),
                name: tr("Точка") + " " + (i + 1),
                ...(pairs[i].length > 5
                  ? original?.control_points?.[pairs[i][5]]
                  : {}),
                ...offsets[i],
                pixel_x,
                pixel_y,
                target_x,
                target_y,
                enabled: pairs[i][4] !== 0,
              })),
      });
    } catch (err) {
      fail(String(err));
    }
  }
  return (
    <Dialog
      wide
      title={"Геопривязка · " + base(path)}
      close={close}
      footer={
        <>
          <span className="error">{tr(error)}</span>
          <button onClick={close}>{tr("Отмена")}</button>
          <button onClick={() => confirm(true)}>
            {tr("Сохранить привязку")}
          </button>
          <button className="primary" onClick={() => confirm()}>
            {tr("Применить")}
          </button>
        </>
      }
    >
      <div className="form">
        <Tabs
          tabs={["Границы", "Матрица", "По точкам"]}
          value={mode}
          onChange={set}
        />
        <div className="image-bind">
          <div
            className="image-content"
            onClick={(ev) => {
              if (mode !== "По точкам") return;
              const r = image.canvas.getBoundingClientRect();
              update([
                ...pairs,
                [
                  ((ev.clientX - r.left) / r.width) * image.original[0],
                  ((ev.clientY - r.top) / r.height) * image.original[1],
                  0,
                  0,
                  1,
                ],
              ]);
            }}
          >
            <div ref={holder} />
            {mode === "По точкам" &&
              pairs.map(([x, y], i) => (
                <b
                  key={i}
                  style={{
                    left: (x / image.original[0]) * 100 + "%",
                    top: (y / image.original[1]) * 100 + "%",
                  }}
                >
                  {i + 1}
                </b>
              ))}
          </div>
        </div>
        <label>
          {tr("Система координат")}
          <CRSField value={system} set={crs} />
        </label>
        {mode === "Границы" ? (
          <div className="row">
            {[
              ["Запад", west, w],
              ["Юг", south, s],
              ["Восток", east, e],
              ["Север", north, n],
            ].map(([l, v, fn]: any) => (
              <label key={l}>
                {tr(l)}
                <input
                  type="number"
                  value={v}
                  onChange={(ev) => fn(ev.target.value)}
                />
              </label>
            ))}
          </div>
        ) : mode === "Матрица" ? (
          <label>
            {tr("Коэффициенты A B C D E F")}
            <input value={mat} onChange={(ev) => m(ev.target.value)} />
          </label>
        ) : (
          <>
            <small>
              {tr(
                "Нажмите на изображение минимум в трёх местах и укажите их координаты.",
              )}
            </small>
            {rms !== null && (
              <b>
                {tr("Среднеквадратическая ошибка")} · {+rms.toPrecision(5)} (
                {system})
              </b>
            )}
            {pairs.map((row, i) => (
              <div className="row" key={i}>
                <input
                  type="checkbox"
                  title={tr("Учитывать при расчёте")}
                  checked={row[4] !== 0}
                  onChange={(ev) =>
                    update(
                      pairs.map((r, j) =>
                        i === j
                          ? r.map((x, k) =>
                              k === 4 ? Number(ev.target.checked) : x,
                            )
                          : r,
                      ),
                    )
                  }
                />
                <b>{i + 1}</b>
                {offsets[i] && (
                  <small>Δ {+offsets[i].residual_total.toPrecision(3)}</small>
                )}
                {[2, 3].map((j) => (
                  <NumberBox
                    key={j}
                    value={row[j]}
                    label={j === 2 ? "X / долгота" : "Y / широта"}
                    set={(v) =>
                      update(
                        pairs.map((a, k) =>
                          i === k ? a.map((q, r) => (r === j ? v : q)) : a,
                        ),
                      )
                    }
                  />
                ))}
                <button onClick={() => update(pairs.filter((_, k) => k !== i))}>
                  <Trash2 />
                </button>
              </div>
            ))}
          </>
        )}
      </div>
    </Dialog>
  );
}
export function Settings({
  prefs,
  close,
  apply,
  about = false,
}: {
  prefs: Prefs;
  close: () => void;
  apply: (p: Prefs) => void;
  about?: boolean;
}) {
  const [endpoint, server] = useState(""),
    [layers, chooseLayers] = useState(""),
    [error, fail] = useState("");
  const [customId, sourceId] = useState(""),
    [customName, sourceName] = useState(""),
    [customCredit, sourceCredit] = useState(""),
    [secret, token] = useState("");
  function saveSource() {
    if (!customName.trim() || !validateTemplate(p.xyz)) {
      fail(
        tr("Укажите название и HTTPS-шаблон. Для ключа используйте {api_key}."),
      );
      return;
    }
    const id = customId || "custom_" + uid();
    const item = {
      id,
      name: customName.trim(),
      url: p.xyz,
      credit: customCredit.trim(),
    };
    patch({
      sources: [...p.sources.filter((s) => s.id !== id), item],
      tokens: { ...p.tokens, [id]: secret },
    });
    sourceId(id);
    fail("");
  }
  function wms() {
    try {
      const u = new URL(endpoint);
      if (!layers.trim() || u.protocol !== "https:") throw Error();
      for (const k of [...u.searchParams.keys()])
        if (
          [
            "SERVICE",
            "VERSION",
            "REQUEST",
            "LAYERS",
            "STYLES",
            "SRS",
            "CRS",
            "WIDTH",
            "HEIGHT",
            "FORMAT",
            "TRANSPARENT",
            "BBOX",
          ].includes(k.toUpperCase())
        )
          u.searchParams.delete(k);
      for (const [k, v] of Object.entries({
        SERVICE: "WMS",
        VERSION: "1.1.1",
        REQUEST: "GetMap",
        LAYERS: layers.trim(),
        STYLES: "",
        SRS: "EPSG:3857",
        WIDTH: "256",
        HEIGHT: "256",
        FORMAT: "image/png",
        TRANSPARENT: "TRUE",
      }))
        u.searchParams.set(k, v);
      u.hash = "";
      patch({ xyz: u.toString() + "&BBOX={bbox}" });
      fail("");
    } catch {
      fail("Укажите HTTPS-адрес сервера WMS и список слоёв");
    }
  }
  const [migration, staged] = useState<ReturnType<typeof legacyData>>();
  async function fromLegacy() {
    try {
      const raw = await invoke<Record<string, string>>("read_legacy");
      const data = legacyData(
        raw,
        JSON.parse(localStorage.getItem("table-presets") || "[]"),
        p.sources,
      );
      staged(data);
      patch(data.changes);
      fail("");
    } catch (e) {
      fail(String(e));
    }
  }
  const [p, set] = useState(prefs),
    [tab, show] = useState(about ? "О программе" : "Вид"),
    [count, total] = useState({ count: 0, mb: 0 });
  const patch = (v: Partial<Prefs>) => set({ ...p, ...v });
  useEffect(() => {
    cacheSize()
      .then(total)
      .catch(() => {});
  }, []);
  const toggle = (k: keyof Prefs, n: string) => (
    <Tick value={!!p[k]} label={n} set={(v) => patch({ [k]: v })} />
  );
  return (
    <Dialog
      wide
      title={tr("Настройки")}
      close={close}
      footer={
        <>
          <button onClick={close}>{tr("Отмена")}</button>
          {error && <span className="error">{error}</span>}
          <button
            className="primary"
            onClick={() => {
              if (p.xyz && !validateTemplate(p.xyz)) {
                fail(
                  tr(
                    "Укажите название и HTTPS-шаблон. Для ключа используйте {api_key}.",
                  ),
                );
                return;
              }
              if (
                !["DD", "DMS"].includes(p.format) &&
                coords([47.9, 56.55], p.format) === "—"
              ) {
                fail(tr("Проверьте систему координат"));
                return;
              }
              if (
                !Number.isFinite(p.defaultRadius) ||
                p.defaultRadius < 0 ||
                p.defaultRadius > 10000000 ||
                (p.defaultZone && p.defaultRadius === 0) ||
                !(p.size >= 4 && p.size <= 50) ||
                !Number.isInteger(p.start) ||
                p.start < 0
              ) {
                fail(tr("Проверьте размер, номер и радиус точки"));
                return;
              }
              if (migration?.presets.length) {
                const existing = JSON.parse(
                  localStorage.getItem("table-presets") || "[]",
                );
                localStorage.setItem(
                  "table-presets",
                  JSON.stringify(existing.concat(migration.presets)),
                );
              }
              apply({
                ...p,
                timeout: Math.min(
                  120,
                  Math.max(5, Math.round(p.timeout) || 15),
                ),
                cacheMB: Math.max(0, p.cacheMB || 0),
              });
            }}
          >
            {tr("Применить")}
          </button>
        </>
      }
    >
      <Tabs
        tabs={["Вид", "Точки", "Карты и кэш", "О программе"]}
        value={tab}
        onChange={show}
      />
      <div className="form">
        {tab === "Вид" ? (
          <>
            <label>
              {tr("Язык")}
              <select
                value={p.lang}
                onChange={(e) => patch({ lang: e.target.value })}
              >
                <option value="ru">Русский</option>
                <option value="en">English</option>
              </select>
            </label>
            <label>
              {tr("Оформление")}
              <select
                value={p.theme}
                onChange={(e) => patch({ theme: e.target.value })}
              >
                <option value="light">{tr("Светлое")}</option>
                <option value="dark">{tr("Тёмное")}</option>
                <option value="auto">{tr("Системное")}</option>
              </select>
            </label>
            <div className="row">
              <label>
                {tr("Координаты")}
                <CRSField
                  display
                  value={p.format}
                  set={(format) => patch({ format })}
                />
              </label>
              <label>
                {tr("Расстояния")}
                <select
                  value={p.units}
                  onChange={(e) => patch({ units: e.target.value })}
                >
                  <option value="auto">{tr("Автоматически")}</option>
                  <option value="m">{tr("Метры")}</option>
                  <option value="km">{tr("Километры")}</option>
                </select>
              </label>
            </div>
            <div className="columns">
              {toggle("navigator", "Навигатор")}
              {toggle("showTools", "Панель инструментов")}
              {toggle("statusBar", "Строка состояния")}
              {toggle("pointsBottom", "Таблица точек снизу")}
              {toggle("properties", "Свойства справа")}
              {toggle("autoProperties", "Показывать свойства при выборе")}
            </div>
            {toggle("grid", "Координатная сетка")}
            {toggle("scale", "Масштабная линейка")}
            {toggle("overview", "Обзорная карта")}
            {toggle("snap", "Привязка к вершинам")}
            {toggle("autosave", "Восстанавливать несохранённый проект")}
            {desktop &&
              toggle("restoreLast", "Открывать последний проект при запуске")}
            {desktop && (
              <>
                <button className="secondary" onClick={fromLegacy}>
                  {tr("Загрузить настройки вида и шаблоны импорта из 1.5.3")}
                </button>
                {migration && (
                  <small>
                    {tr("Настройки")} · {Object.keys(migration.changes).length}{" "}
                    · {tr("Новые шаблоны")} · {migration.presets.length} ·{" "}
                    {tr("Подложки")} · {migration.added.length} ·{" "}
                    {tr("Пропущено")} · {migration.skipped}
                  </small>
                )}
              </>
            )}
          </>
        ) : tab === "Точки" ? (
          <>
            <div className="row">
              <label>
                {tr("Название быстрых точек")}
                <input
                  value={p.quick}
                  onChange={(e) => patch({ quick: e.target.value })}
                />
              </label>
              <NumberBox
                label="Первый номер"
                value={p.start}
                set={(start) => patch({ start })}
              />
              <NumberBox
                label="Размер, px"
                value={p.size}
                min={4}
                max={50}
                set={(size) => patch({ size })}
              />
              <label>
                {tr("Цвет")}
                <input
                  type="color"
                  value={p.color}
                  onChange={(e) => patch({ color: e.target.value })}
                />
              </label>
            </div>
            <label>
              {tr("Подпись")}
              <select
                value={p.markerLabel}
                onChange={(e) => patch({ markerLabel: e.target.value })}
              >
                <option value="name">{tr("Название")}</option>
                <option value="number">{tr("Номер")}</option>
                <option value="both">{tr("Номер и название")}</option>
              </select>
            </label>
            {toggle("selectedLabels", "Подписи только у выбранных точек")}
            <div className="row">
              {toggle("defaultZone", "Зона у новых точек")}
              <NumberBox
                label="Радиус по умолчанию, м"
                min={0}
                max={10000000}
                value={p.defaultRadius}
                set={(defaultRadius) => patch({ defaultRadius })}
              />
            </div>
            <Gallery
              value={p.defaultSymbol}
              chooseId={(v) => patch({ defaultSymbol: v })}
            />
          </>
        ) : tab === "Карты и кэш" ? (
          <>
            <label>
              {tr("Подложки")}
              <select
                value={customId}
                onChange={(e) => {
                  const id = e.target.value,
                    s = p.sources.find((v) => v.id === id);
                  sourceId(id);
                  sourceName(s?.name || "");
                  sourceCredit(s?.credit || "");
                  token(p.tokens[id] || "");
                  patch({ xyz: s?.url || "" });
                  fail("");
                }}
              >
                <option value="">{tr("Новая подложка")}</option>
                {p.sources.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="row">
              <label>
                {tr("Название подложки")}
                <input
                  value={customName}
                  onChange={(e) => sourceName(e.target.value)}
                />
              </label>
              <label>
                {tr("Авторство")}
                <input
                  value={customCredit}
                  onChange={(e) => sourceCredit(e.target.value)}
                />
              </label>
            </div>
            <label>
              {tr("Шаблон XYZ или WMS")}
              <input
                value={p.xyz}
                placeholder="https://…/{z}/{x}/{y}.png"
                onChange={(e) => patch({ xyz: e.target.value })}
              />
            </label>
            {p.xyz.match(tokenPattern) && (
              <label>
                {tr("Ключ подложки на время сеанса")}
                <input
                  type="password"
                  autoComplete="off"
                  value={secret}
                  onChange={(e) => token(e.target.value)}
                />
              </label>
            )}
            <div className="row">
              <button className="secondary" onClick={saveSource}>
                {tr("Сохранить подложку")}
              </button>
              {customId && (
                <button
                  onClick={() => {
                    patch({
                      sources: p.sources.filter((s) => s.id !== customId),
                      provider:
                        p.provider === customId ? "osm_standard" : p.provider,
                      xyz: "",
                    });
                    sourceId("");
                    sourceName("");
                    sourceCredit("");
                    token("");
                  }}
                >
                  <Trash2 />
                  {tr("Удалить")}
                </button>
              )}
            </div>
            <details>
              <summary>{tr("Настроить WMS 1.1.1 · EPSG:3857")}</summary>
              <div className="form">
                <label>
                  {tr("Адрес сервера")}
                  <input
                    value={endpoint}
                    onChange={(e) => server(e.target.value)}
                  />
                </label>
                <label>
                  {tr("Слои через запятую")}
                  <input
                    value={layers}
                    onChange={(e) => chooseLayers(e.target.value)}
                  />
                </label>
                <button onClick={wms} className="secondary">
                  {tr("Заполнить шаблон")}
                </button>
                {error && <p className="error">{error}</p>}
              </div>
            </details>
            <label>
              {tr("Токен Mapbox для текущего сеанса")}
              <input
                type="password"
                value={p.key}
                onChange={(e) => patch({ key: e.target.value })}
              />
            </label>
            {toggle("offline", "Только сохранённые тайлы")}
            <NumberBox
              label="Ожидание загрузки тайла, с"
              value={p.timeout}
              min={5}
              max={120}
              step="1"
              set={(timeout) => patch({ timeout })}
            />
            <NumberBox
              label="Ориентировочный размер кэша, МБ"
              value={p.cacheMB}
              min={0}
              set={(cacheMB) => patch({ cacheMB })}
            />
            <button
              className="secondary"
              onClick={() =>
                clearCache().then(() => total({ count: 0, mb: 0 }))
              }
            >
              {tr("Очистить кэш · ")}
              {count.count} {tr("тайлов")} · {count.mb.toFixed(1)} {tr("МБ")}
            </button>
          </>
        ) : (
          <>
            <div className="about">
              <img src="/icon.png" />
              <h2>GeoPoint Mapper</h2>
              <span>2.0.0</span>
            </div>
            <b>{tr("Кульдеев Вадим Алексеевич")}</b>
            <div className="contacts">
              {[
                ["telegram", "https://t.me/enotis03", "@enotis03"],
                [
                  "mail",
                  "mailto:zingeevruslan@gmail.com",
                  "zingeevruslan@gmail.com",
                ],
              ].map(([target, url, text]) => (
                <a
                  key={target}
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => {
                    if (desktop) {
                      e.preventDefault();
                      invoke("open_contact", { target }).catch(() => {
                        void navigator.clipboard.writeText(url);
                        fail(tr("Ссылка скопирована"));
                      });
                    }
                  }}
                >
                  {target === "telegram" ? <Send /> : <Mail />}
                  {text}
                </a>
              ))}
            </div>
            {error && <small>{error}</small>}
            <div className="keys">
              {[
                ["Ctrl + O", "Открыть проект"],
                ["Ctrl + S", "Сохранить"],
                ["Ctrl + Z / Y", "Отменить / вернуть"],
                ["Ctrl + P", "Добавить точку"],
                ["Ctrl + 0", "Вся карта"],
                ["F11", "Фокус на карте"],
                ["Alt + щелчок", "Удалить вершину"],
                ["Enter / Esc", "Завершить / отменить"],
              ].map(([key, title]) => (
                <div key={key}>
                  {tr(title)}
                  <kbd>{tr(key)}</kbd>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </Dialog>
  );
}
