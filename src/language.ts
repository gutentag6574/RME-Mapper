import labels from "./english.json";
const text: Record<string, string> = {
  ...labels,
  Язык: "Language",
  Удалить: "Delete",
  Лист: "Sheet",
  "Показать на карте": "Show on map",
  Пунктирная: "Dotted",
  Готово: "Done",
  Обновления: "Updates",
  Файл: "File",
};
let locale = "ru";
export function language() {
  return locale;
}
export function setLanguage(key: string) {
  locale = key === "en" ? "en" : "ru";
  document.documentElement.lang = locale;
}
export function tr(value: string) {
  if (locale !== "en" || typeof value !== "string") return value;
  const key = value.trim();
  return Object.hasOwn(text, key) ? value.replace(key, text[key]) : value;
}
export function translatedLabel(value: string) {
  if (locale !== "en" || typeof value !== "string") return value;
  const label = tr(value);
  if (label !== value) return label;
  const prefix = Object.keys(text).find(
    (k) =>
      k.length > 5 && (value.startsWith(k + " ") || value.startsWith(k + "…")),
  );
  return prefix ? text[prefix] + value.slice(prefix.length) : value;
}
