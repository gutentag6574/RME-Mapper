import notes from "../CHANGELOG.md?raw";
import { tr } from "./language";
import { invoke } from "@tauri-apps/api/core";
import { ArrowDown, ArrowUp, ExternalLink, RefreshCcw } from "lucide-react";
import { useState } from "react";
import { settingsDefault, tools, type Prefs } from "./domain";
import { desktop } from "./files";
import { Dialog, Tabs, Tick } from "./forms";
const releases = "https://github.com/gutentag6574/RME-Mapper/releases";
type Release = {
  tag_name: string;
  body: string;
  portable?: boolean;
  asset?: string;
};
export async function versionCheck(): Promise<Release | undefined> {
  if (desktop)
    return (await invoke<Release | null>("check_updates")) || undefined;
  const res = await fetch(
    "https://api.github.com/repos/gutentag6574/RME-Mapper/releases?per_page=30",
    { signal: AbortSignal.timeout(12000), cache: "no-store" },
  );
  if (!res.ok) throw Error("GitHub · HTTP " + res.status);
  const data = (await res.json()) as {
    tag_name: string;
    body: string;
    draft: boolean;
    prerelease: boolean;
  }[];
  return data
    .filter(
      (r) =>
        !r.prerelease &&
        !r.draft &&
        /^v?2\.\d+\.\d+$/.test(r.tag_name) &&
        !/^v?2\.0\.0$/.test(r.tag_name),
    )
    .sort((a, b) =>
      b.tag_name
        .replace(/^v/, "")
        .localeCompare(a.tag_name.replace(/^v/, ""), "en", { numeric: true }),
    )[0];
}
export function Updates({
  prefs,
  save,
  close,
  release,
  install,
}: {
  install: () => Promise<void>;
  prefs: Prefs;
  save: (p: Partial<Prefs>) => void;
  close: () => void;
  release?: Awaited<ReturnType<typeof versionCheck>>;
}) {
  const [ready, setReady] = useState(false);
  async function download() {
    wait(true);
    message(tr("Скачивание и проверка SHA-256…"));
    try {
      const path = await invoke<string | null>("fetch_update", {
        tag: info?.tag_name,
      });
      if (!path) {
        message("");
        return;
      }
      if (info?.portable)
        message(tr("Проверенный архив сохранён") + " · " + path);
      else {
        setReady(true);
        message(
          tr(
            "Контрольная сумма совпала. Перед запуском установщика программа сохранит изменения и закроется.",
          ),
        );
      }
    } catch (e) {
      message(String(e));
    } finally {
      wait(false);
    }
  }
  const [busy, wait] = useState(false),
    [info, load] = useState(release),
    [status, message] = useState("");
  async function check() {
    wait(true);
    message("");
    try {
      setReady(false);
      load(undefined);
      const update = await versionCheck();
      localStorage.setItem("checked", String(Date.now()));
      load(update);
      if (!update) message("Новых стабильных версий 2.x нет.");
    } catch {
      message(
        "Не удалось связаться с GitHub. Проверьте подключение и повторите попытку.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <Dialog
      wide
      title={tr("Обновления")}
      close={close}
      footer={
        <button className="primary" onClick={close}>
          {tr("Готово")}
        </button>
      }
    >
      <div className="form">
        <b>GeoPoint Mapper 2.0.0</b>
        <details>
          <summary>{tr("Что нового в 2.0.0")}</summary>
          <div style={{ whiteSpace: "pre-wrap" }}>
            {notes.replace(/^#+ /gm, "").trim()}
          </div>
        </details>
        <small>
          {tr("Последняя успешная проверка")} ·{" "}
          {Number(localStorage.getItem("checked"))
            ? new Date(Number(localStorage.getItem("checked"))).toLocaleString()
            : "—"}
        </small>
        <Tick
          label="Проверять новые версии 2.x при запуске раз в сутки"
          value={prefs.updateCheck}
          set={(v) => save({ updateCheck: v })}
        />
        <div className="row">
          <button className="secondary" disabled={busy} onClick={check}>
            <RefreshCcw />
            {tr(busy ? "Проверка…" : "Проверить обновления")}
          </button>
          <button
            onClick={() =>
              desktop
                ? invoke("open_releases")
                : window.open(releases, "_blank", "noopener")
            }
          >
            <ExternalLink />
            {tr("Релизы на GitHub")}
          </button>
        </div>
        {status && <p>{tr(status)}</p>}
        {info && (
          <>
            <h2>{info.tag_name}</h2>
            {desktop &&
              (ready ? (
                <button
                  className="primary"
                  onClick={() => install().catch((e) => message(String(e)))}
                >
                  {tr("Установить и закрыть программу")}
                </button>
              ) : info.asset ? (
                <button className="primary" disabled={busy} onClick={download}>
                  {tr(
                    info.portable
                      ? "Скачать переносной архив"
                      : "Скачать установщик",
                  )}
                </button>
              ) : (
                <p>
                  {tr(
                    "Для этого выпуска нет проверяемого пакета. Откройте страницу релиза.",
                  )}
                </p>
              ))}
            <p>{info.body || "Выпуск без описания"}</p>
          </>
        )}
      </div>
    </Dialog>
  );
}
export function Customize({
  prefs,
  apply,
  close,
}: {
  prefs: Prefs;
  apply: (v: Partial<Prefs>) => void;
  close: () => void;
}) {
  const [bar, set] = useState(prefs.toolbar),
    [keys, bind] = useState(prefs.bindings),
    [tab, show] = useState("Инструменты");
  const [style, change] = useState({
    brightness: prefs.brightness,
    saturation: prefs.saturation,
    contrast: prefs.contrast,
  });
  const list = [
    ...bar,
    ...Object.keys(tools).filter(
      (k) => !bar.includes(k) && k !== "bearing" && k !== "radius",
    ),
  ];
  function shift(k: string, d: number) {
    const a = [...bar],
      i = a.indexOf(k);
    a.splice(i, 1);
    a.splice(i + d, 0, k);
    set(a);
  }
  return (
    <Dialog
      title={tr("Рабочее пространство")}
      wide
      close={close}
      footer={
        <>
          <button
            onClick={() => {
              set(settingsDefault.toolbar);
              bind({});
              change({ brightness: 100, saturation: 100, contrast: 100 });
            }}
          >
            {tr("Сбросить")}
          </button>
          <button onClick={close}>{tr("Отмена")}</button>
          <button
            className="primary"
            onClick={() => {
              apply({ toolbar: bar, bindings: keys, ...style });
              close();
            }}
          >
            {tr("Применить")}
          </button>
        </>
      }
    >
      <Tabs tabs={["Инструменты", "Подложка"]} value={tab} onChange={show} />
      {tab === "Инструменты" ? (
        <div className="form">
          <small>
            {tr(
              "Отметьте инструменты верхней панели. В правой колонке можно назначить клавишу быстрого доступа.",
            )}
          </small>
          {list.map((k) => (
            <div key={k} className="row">
              <Tick
                value={bar.includes(k)}
                label={tools[k]}
                set={(v) => set(v ? [...bar, k] : bar.filter((x) => x !== k))}
              />
              <button
                title={tr("Поднять")}
                disabled={bar.indexOf(k) <= 0}
                onClick={() => shift(k, -1)}
              >
                <ArrowUp />
              </button>
              <button
                title={tr("Опустить")}
                disabled={!bar.includes(k) || bar.indexOf(k) === bar.length - 1}
                onClick={() => shift(k, 1)}
              >
                <ArrowDown />
              </button>
              <select
                style={{ width: 110 }}
                value={keys[k] || ""}
                onChange={(e) => bind({ ...keys, [k]: e.target.value })}
              >
                <option value="">{tr("Нет")}</option>
                {[..."ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"].map((key) => (
                  <option
                    key={key}
                    disabled={
                      key !== keys[k] && Object.values(keys).includes(key)
                    }
                  >
                    {key}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
      ) : (
        <div className="form">
          {Object.entries({
            brightness: "Яркость",
            contrast: "Контраст",
            saturation: "Насыщенность",
          }).map(([k, label]) => (
            <label key={k}>
              {tr(label)} · {style[k as keyof typeof style]}%
              <input
                type="range"
                min={k === "saturation" ? 0 : 20}
                max={180}
                value={style[k as keyof typeof style]}
                onChange={(e) =>
                  change({ ...style, [k]: Number(e.target.value) })
                }
              />
            </label>
          ))}
        </div>
      )}
    </Dialog>
  );
}
