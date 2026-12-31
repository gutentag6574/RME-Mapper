import { test, expect, Page } from "@playwright/test";
import fs from "node:fs/promises";
const errors: string[] = [];
test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (e) => {
    errors.push(e.message);
    console.error(e.message);
  });
  await page.addInitScript(
    () =>
      localStorage.getItem("prefs") ||
      localStorage.setItem("prefs", JSON.stringify({ offline: true })),
  );
  await page.goto("/");
  await expect(page.getByText("Работа с картами")).toBeVisible();
});
test.afterEach(() => expect(errors).toEqual([]));
async function pick(page: Page, button: string, path: string) {
  const event = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: button }).first().click();
  await (await event).setFiles(path);
}
test("legacy project roundtrip", async ({ page }) => {
  await page.screenshot({ path: "qa/start.png" });
  await pick(page, "Открыть проект", "tests/legacy.gpmap");
  await expect(page.locator(".object")).toHaveCount(49);
  await page.getByText("Слои", { exact: true }).click();
  await expect(page.getByText("Граница РМЭ")).toBeVisible({ timeout: 12000 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: "qa/old.png" });
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const file = await d;
  await file.saveAs("qa/roundtrip.gpmap");
  const old = JSON.parse(await fs.readFile("tests/legacy.gpmap", "utf8"));
  const current = JSON.parse(await fs.readFile("qa/roundtrip.gpmap", "utf8"));
  expect(current).toMatchObject(old);
});
test("point, drag, edit, undo and closed measurement", async ({ page }) => {
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  await btn("Новый проект").click();
  await page.waitForTimeout(450);
  await btn("Добавить точку").click();
  await page.mouse.click(670, 345);
  await btn("Оформление").click();
  await btn("Дерево").first().click();
  await page.screenshot({ path: "qa/editor.png" });
  await btn("Добавить").click();
  await expect(page.locator(".object")).toHaveCount(1);
  await page.waitForTimeout(350);
  await page.mouse.click(520, 510);
  await page.mouse.move(670, 345);
  await page.mouse.down();
  await page.mouse.move(780, 460, { steps: 10 });
  await page.mouse.up();
  await page.waitForTimeout(350);
  await page.screenshot({ path: "qa/moved.png" });
  await page.mouse.dblclick(780, 460);
  await expect(page.getByText("Свойства объекта")).toBeVisible();
  await btn("Отмена").click();
  await btn("Отменить").click();
  await expect(page.locator(".object")).toHaveCount(1);
  await btn("Вернуть").click();
  await btn("Расстояние").click();
  for (const [x, y] of [
    [540, 270],
    [880, 292],
    [650, 560],
    [540, 270],
  ]) {
    await page.mouse.click(x, y);
    await page.waitForTimeout(300);
  }
  await expect(btn("Отрезки")).toBeVisible();
  await btn("Отрезки").click();
  await expect(page.locator("dialog .keys>div")).toHaveCount(4);
  await btn("Закрыть").click();
  await page.locator(".instruction .primary").click();
  await page.locator("dialog .primary").click();
  const download = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const data = JSON.parse(
    await fs.readFile(await (await download).path(), "utf8"),
  );
  expect(data.map.annotations[0].coordinates).toHaveLength(3);
  expect(data.map.annotations[0].closed).toBe(true);
});
test("context menu and recovery", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.mouse.click(600, 280, { button: "right" });
  await page.locator("[role=menu]").getByText("Добавить точку").click();
  await page.locator("dialog .primary").click();
  await page.waitForTimeout(1300);
  await page.reload();
  await page.getByText("Восстановить", { exact: true }).click();
  await expect(page.locator(".object")).toHaveCount(1);
});

async function download(page: Page, fmt: string) {
  await page.locator(".tools button[title=Экспорт]").click();
  await page.locator("dialog select").first().selectOption(fmt);
  const file = page.waitForEvent("download", { timeout: 6500 });
  await page.locator("dialog .primary").click();
  const d = await file;
  const name =
    "qa/export-" + fmt + "." + d.suggestedFilename().split(".").pop();
  await d.saveAs(name);
  expect((await fs.stat(name)).size).toBeGreaterThan(50);
  return name;
}
test("table wizard, valid rows, groups, export and re-import", async ({
  page,
}) => {
  test.setTimeout(80000);
  await pick(page, "Импорт данных", "tests/points.csv");
  await page.getByText("Проверить строки").click();
  await expect(page.locator(".error")).toContainText("диапазона");
  await page.locator("dialog .primary").click();
  await expect(page.locator(".object")).toHaveCount(2);
  await page.locator("aside .tabs").getByText("Группы").click();
  await page.getByText("Новая группа").click();
  await page.locator("dialog input").first().fill("Инвентаризация");
  await page.locator("dialog .primary").click();
  await page.getByTitle("Перенести выбранные в группу").click();
  await page.waitForTimeout(500);
  const files = new Map();
  for (const fmt of [
    "png",
    "jpg",
    "pdf",
    "world",
    "csv",
    "txt",
    "xlsx",
    "geojson",
    "gpkg",
    "kml",
    "kmz",
    "gpx",
    "shp",
  ]) {
    console.log("export", fmt);
    files.set(fmt, await download(page, fmt));
  }
  for (const fmt of [
    "geojson",
    "gpkg",
    "kml",
    "kmz",
    "gpx",
    "shp",
    "xlsx",
    "csv",
    "txt",
  ]) {
    console.log("import", fmt);
    await page.getByRole("button", { name: "Файл", exact: true }).click();
    await page.getByText("Новый проект", { exact: false }).first().click();
    if (await page.locator("dialog").count())
      await page.getByText("Не сохранять").click();
    await page.getByRole("button", { name: "Файл", exact: true }).click();
    await pick(page, "Импорт данных", files.get(fmt));
    if (["xlsx", "csv", "txt"].includes(fmt)) {
      await page.getByText("Проверить строки").click();
      await page.locator("dialog .primary").click();
    }
    await expect(page.locator(".object")).toHaveCount(2);
  }
});
test("bind a local image, save, undo and redo", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.locator("aside .tabs").getByText("Слои").click();
  await pick(page, "Наложить карту", "public/icon.png");
  for (const [i, n] of [47, 55, 48, 57].entries())
    await page.locator("dialog input[type=number]").nth(i).fill(String(n));
  await page.locator("dialog .primary").click();
  await expect(page.locator(".layer")).toHaveCount(1);
  await page.keyboard.press("Control+z");
  await expect(page.locator(".layer")).toHaveCount(0);
  await page.keyboard.press("Control+y");
  await expect(page.locator(".layer")).toHaveCount(1);
  await page.waitForTimeout(600);
  await page.screenshot({ path: "qa/image.png" });
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const project = JSON.parse(await fs.readFile(await (await d).path(), "utf8"));
  expect(project.map.raster_overlays[0].affine).toHaveLength(6);
});
test("small window with dark theme and controls", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 590 });
  await page.getByTitle("Сменить тему").click();
  await page.getByText("Новый проект").click();
  await page.getByTitle("Настройки").click();
  await page.getByText("Точки", { exact: true }).click();
  await page.screenshot({ path: "qa/dark.png" });
  expect(
    await page
      .locator("dialog section")
      .evaluate((e) => e.scrollWidth - e.clientWidth),
  ).toBeLessThan(2);
  await page.getByText("Отмена").click();
  expect(
    await page.locator(".tools").evaluate((e) => e.scrollWidth - e.clientWidth),
  ).toBeLessThan(2);
});

test("invalid input preserves unsaved project and its point", async ({
  page,
}) => {
  await page.getByText("Новый проект").click();
  await page
    .getByRole("button", { name: "Объекты", exact: true })
    .first()
    .click();
  await page.getByText("Быстрые точки").click();
  await page.mouse.click(600, 280);
  await expect(page.locator(".object")).toHaveCount(1);
  await page.keyboard.press("Escape");
  const event = page.waitForEvent("filechooser", { timeout: 5000 });
  await expect(page.getByTitle("Обзор")).toHaveClass(/active/);
  await page.waitForTimeout(150);
  await page.keyboard.press("Control+o");
  await (
    await event
  ).setFiles({
    name: "invalid.gpmap",
    mimeType: "application/json",
    buffer: Buffer.from(
      '{"version":1,"format":"GeoPoint Mapper Project","map":{},"points":[{"id":"a","latitude":500,"longitude":2}]}',
    ),
  });
  await page.getByText("Не сохранять", { exact: true }).click();
  await expect(page.locator(".toast")).toContainText("Открытие отменено");
  await expect(page.locator(".object")).toHaveCount(1);
  await expect(page.locator(".docname")).toContainText("●");
});
test("affine fit and world-file pixel centres", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.locator("aside .tabs").getByText("Слои").click();
  await pick(page, "Наложить карту", "public/icon.png");
  await page.getByText("По точкам", { exact: true }).click();
  const image = page.locator(".image-content canvas");
  const box = (await image.boundingBox())!;
  for (const [i, [rx, ry]] of [
    [0.1, 0.1],
    [0.8, 0.1],
    [0.1, 0.8],
  ].entries()) {
    await image.click({ position: { x: rx * box.width, y: ry * box.height } });
    const inputs = page.locator("dialog input[type=number]");
    await inputs.nth(i * 2).fill(String(47 + rx));
    await inputs.nth(i * 2 + 1).fill(String(57 - ry));
  }
  const pgw = page.waitForEvent("download");
  await page.getByText("Сохранить привязку", { exact: true }).click();
  const world = await pgw;
  const values = (await fs.readFile(await world.path(), "utf8"))
    .split(/\s+/)
    .map(Number);
  expect(values).toHaveLength(6);
  expect(values[0]).toBeGreaterThan(0);
  expect(values[3]).toBeLessThan(0);
  expect(values[4]).toBeCloseTo(47 + values[0] / 2, 1);
  await page.locator("dialog .primary").click();
  await expect(page.locator(".layer")).toHaveCount(1);
});
test("custom toolbar, quick keyboard mode and polygon selection", async ({
  page,
}) => {
  await page.getByText("Новый проект").click();
  await page.getByRole("button", { name: "Вид", exact: true }).click();
  await page.getByText("Рабочее пространство").click();
  const quick = page
    .locator("dialog .row")
    .filter({ hasText: "Быстрые точки" });
  await quick.getByRole("checkbox").check();
  await quick.locator("select").selectOption({ label: "Q" });
  await page.locator("dialog .primary").click();
  await page.keyboard.press("q");
  await expect(page.locator(".instruction")).toContainText("Быстрые точки");
  await page.mouse.click(660, 320);
  await page.mouse.click(980, 540);
  await page.keyboard.press("Escape");
  await page.getByText("Рисовать", { exact: true }).click();
  await page.getByText("Прямоугольник", { exact: true }).click();
  await page.mouse.click(540, 230);
  await page.mouse.click(820, 440);
  await page.locator("dialog .primary").click();
  await expect(page.locator(".object")).toHaveCount(3);
  await page.locator(".object").last().click({ button: "right" });
  await page.getByText("Выбрать точки внутри").click();
  await expect(page.locator(".object.picked")).toHaveCount(1);
  await expect(page.locator(".object.picked")).toContainText("Точка 1");
});

test("English UI and switching back", async ({ page }) => {
  await page.getByTitle("Настройки").click();
  await page.getByLabel("Язык").selectOption("en");
  await page.locator("dialog .primary").click();
  await expect(page.getByText("Mapping workspace")).toBeVisible();
  await page.getByText("New Project", { exact: true }).click();
  await page.getByTitle("Add Point").click();
  await page.mouse.click(600, 280);
  await page.getByText("Style", { exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Tree", exact: true }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByTitle("Settings").click();
  await page.getByLabel("Language").selectOption("ru");
  await page.locator("dialog .primary").click();
  await expect(page.getByText("Навигатор", { exact: true })).toBeVisible();
});
test("clean header and working contact links", async ({ page }) => {
  await expect(page).toHaveTitle("GeoPoint Mapper 2.0.0");
  await expect(
    page.getByText(/Без имени|Республика Марий Эл|Встроенная карта/i),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "О программе" }).click();
  const link = page.getByRole("link", { name: "@enotis03" });
  await expect(link).toHaveAttribute("href", "https://t.me/enotis03");
  await expect(page.locator('a[href^="mailto:"]')).toBeVisible();
  await link.evaluate((a) =>
    a.addEventListener("click", (ev) => {
      ev.preventDefault();
      a.setAttribute("data-opened", "yes");
    }),
  );
  await link.click();
  await expect(link).toHaveAttribute("data-opened", "yes");
  await page.getByText("Отмена", { exact: true }).click();
  await page.getByText("Новый проект").click();
  await expect(page.locator(".tools")).toBeVisible();
  await expect(page.getByText(/Без имени|Встроенная карта/i)).toHaveCount(0);
  await expect(page).toHaveTitle("GeoPoint Mapper 2.0.0");
});
test("layout renders a Full HD printable map", async ({ page }) => {
  page.on("requestfailed", (r) =>
    console.log("failed", r.url().slice(0, 200), r.failure()),
  );
  page.on("console", (m) => {
    if (m.type() === "error") console.log(m.text().slice(0, 300));
  });
  await pick(page, "Открыть проект", "tests/legacy.gpmap");
  await expect(page.locator(".object")).toHaveCount(49);
  await page.locator(".tools button[title=Экспорт]").click();
  await page
    .getByLabel("Размер изображения")
    .selectOption({ label: "Full HD" });
  await page.getByText("Предпросмотр", { exact: true }).click();
  const image = page.locator(".sheetPreview");
  await expect(image).toBeVisible({ timeout: 15000 });
  await expect
    .poll(() =>
      image.evaluate((img: HTMLImageElement) => [
        img.naturalWidth,
        img.naturalHeight,
      ]),
    )
    .toEqual([1920, 1080]);
  await expect(page.getByText("Печать", { exact: true })).toBeVisible();
});
test("GeoTIFF with rotated grid and alpha", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.locator("aside .tabs").getByText("Слои").click();
  await pick(page, "Наложить карту", "tests/rotated.tif");
  await expect(page.locator(".layer")).toHaveCount(1);
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const project = JSON.parse(await fs.readFile(await (await d).path(), "utf8"));
  expect(project.map.raster_overlays[0].affine).toEqual([
    0.01, 0.002, 47, 0.003, -0.01, 56,
  ]);
  await page.getByTitle("Геопривязка").click();
  const img = page.locator("dialog canvas").first();
  await expect(img).toBeVisible();
  await expect
    .poll(() =>
      img.evaluate((el: HTMLCanvasElement) =>
        [0.2, 0.8].map(
          (x) =>
            el.getContext("2d")!.getImageData(el.width * x, el.height / 2, 1, 1)
              .data[3],
        ),
      ),
    )
    .toEqual([0, 180]);
});
test("alternate header row, group matching and duplicate filter", async ({
  page,
}) => {
  await pick(page, "Импорт данных", "tests/headers.csv");
  await page.getByLabel("Строка заголовков").fill("2");
  await page.getByText("Пропускать дубли координат").click();
  await page.getByText("Проверить строки").click();
  await expect(page.locator(".error")).toContainText("Дубли координат");
  await page.locator("dialog .primary").click();
  await expect(page.locator(".object")).toHaveCount(1);
  await page.locator("aside .tabs").getByText("Группы").click();
  await expect(page.getByText("Лесничество").first()).toBeVisible();
});
test("split DMS, legacy styles and projected CSV", async ({ page }) => {
  await pick(page, "Импорт данных", "tests/dms.csv");
  await page.getByText("Проверить строки").click();
  await page.locator("dialog .primary").click();
  await expect(page.locator(".object")).toHaveCount(1);
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const project = JSON.parse(await fs.readFile(await (await d).path(), "utf8"));
  expect(project.points[0]).toMatchObject({
    longitude: 47.25,
    latitude: 56.5,
    radius_m: 1500,
    stroke_red: 140,
    zone_blue: 211,
  });
  await page.locator(".tools button[title=Экспорт]").click();
  await page.locator("dialog select").first().selectOption("csv");
  await page.locator("dialog summary").click();
  await page.getByText("Выделить всё", { exact: true }).last().click();
  await page.getByPlaceholder("EPSG, WKT, PROJ").fill("EPSG:32638");
  await page.getByLabel("Знаков после запятой · X/Y").fill("2");
  const csv = page.waitForEvent("download");
  await page.locator("dialog .primary").click();
  const [keys, values] = (await fs.readFile(await (await csv).path(), "utf8"))
    .trim()
    .split(/\r?\n/)
    .map((row) => row.split(";"));
  const read = (key: string) => values[keys.indexOf(key)];
  expect(read("crs")).toBe("EPSG:32638");
  expect(+read("x")).toBeCloseTo(638496.59, 2);
  expect(+read("y")).toBeCloseTo(6263998.62, 2);
});
test("named XYZ sources retain credits and never persist the session key", async ({
  page,
}) => {
  await page.getByTitle("Настройки", { exact: true }).click();
  await page.getByText("Карты и кэш", { exact: true }).click();
  await page.getByLabel("Название подложки").fill("Лесной план");
  await page.getByLabel("Авторство").fill("Лесной архив");
  await page
    .getByPlaceholder("https://…/{z}/{x}/{y}.png")
    .fill("https://example.invalid/{z}/{x}/{y}.png?key={api_key}");
  await page
    .getByLabel("Ключ подложки на время сеанса")
    .fill("fake-test-credential");
  await page.getByText("Сохранить подложку", { exact: true }).click();
  await page.getByText("Применить", { exact: true }).click();
  await page.getByText("Новый проект", { exact: true }).click();
  await page.locator("aside .tabs").getByText("Слои").click();
  await page
    .getByLabel("Подложка", { exact: true })
    .selectOption({ label: "Лесной план" });
  await expect(page.locator(".credit")).toHaveText("Лесной архив");
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(
    "fake-test-credential",
  );
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  const file = await fs.readFile(await (await d).path(), "utf8");
  expect(file).not.toContain("fake-test-credential");
  expect(JSON.parse(file).map.provider_id).toMatch(/^custom_/);
});

async function savedProject(page: Page) {
  const d = page.waitForEvent("download");
  await page.keyboard.press("Control+s");
  return JSON.parse(await fs.readFile(await (await d).path(), "utf8"));
}
test("RME 1.x aliases, orphan groups, numeric strings and additional fields", async ({
  page,
}) => {
  const request = page.waitForEvent("filechooser");
  await page.getByText("Открыть проект", { exact: true }).click();
  const old = {
    format: "RME-Mapper Project",
    version: "1",
    map: { map_id: "none", source_type: "online_xyz", provider_id: "none" },
    groups: [
      { id: "g", name: "Группа 1" },
      { id: "g", name: "Группа 2" },
    ],
    points: [
      {
        name: "A",
        latitude: "56.55",
        longitude: 47.9,
        marker_opacity: 70,
        group_id: "gone",
        category: "A",
        extra: "preserved",
      },
      {
        name: "B",
        latitude: 56.59,
        longitude: "47.9",
        symbol: "tree",
        group_id: "g",
        category: "B",
      },
    ],
  };
  await (
    await request
  ).setFiles({
    name: "old.rmeproject",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(old)),
  });
  await expect(page.locator(".object")).toHaveCount(2);
  await page.getByLabel("Фильтр по категории").selectOption("B");
  await expect(page.locator(".object")).toHaveCount(1);
  const p = await savedProject(page);
  expect(p.groups[0].id).not.toEqual(p.groups[1].id);
  expect(p.points[0]).toMatchObject({
    latitude: 56.55,
    opacity: 70,
    extra: "preserved",
    group_id: null,
  });
  expect(p.points[1].group_id).toBe("g");
  expect(p.points[1].id).toBeTruthy();
});
test("paste coordinates without a header and undo the batch", async ({
  page,
}) => {
  await page.getByText("Файл", { exact: true }).click();
  await page.getByText("Координаты из буфера обмена", { exact: true }).click();
  await page
    .locator("dialog textarea")
    .fill("47.89\t56.51\tТочка А\n47.9\t56.52\tТочка Б");
  await page.getByText("Проверить строки", { exact: false }).click();
  await page.locator("dialog .primary").click();
  await expect(page.locator(".object")).toHaveCount(2);
  const p = await savedProject(page);
  expect(p.points[0]).toMatchObject({
    name: "Точка А",
    latitude: 56.51,
    longitude: 47.89,
  });
  await page.keyboard.press("Control+z");
  await expect(page.locator(".object")).toHaveCount(0);
});
test("escape during drag keeps the original point", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.waitForTimeout(500);
  await page.getByTitle("Добавить точку", { exact: true }).first().click();
  await page.mouse.click(690, 345);
  await page.locator("dialog .primary").click();
  await page.waitForTimeout(350);
  const before = await savedProject(page);
  await page.mouse.move(690, 345);
  await page.mouse.down();
  await page.mouse.move(740, 395, { steps: 10 });
  await page.keyboard.press("Escape");
  await page.mouse.up();
  expect((await savedProject(page)).points).toEqual(before.points);
  await page.mouse.dblclick(690, 345);
  await expect(page.getByText("Свойства объекта")).toBeVisible();
});
test("release notes are local, reject previews and order stable releases numerically", async ({
  page,
}) => {
  await page.route("https://api.github.com/**", (r) =>
    r.fulfill({
      json: ["1.5.3", "v2.0.9", "v2.0.10", "v2.0.11"].map((tag_name, i) => ({
        tag_name,
        body: "Изменения " + i,
        prerelease: i === 3,
        draft: false,
      })),
    }),
  );
  await page.getByTitle("Обновления", { exact: true }).click();
  await page.getByText("Что нового в 2.0.0").click();
  await expect(page.locator("dialog details")).toContainText("48 знаков");
  await page.getByText("Проверить обновления", { exact: true }).click();
  await expect(page.locator("dialog h2").last()).toHaveText("v2.0.10");
  await expect(page.locator("dialog")).toContainText("Изменения 2");
  await expect(page.locator("dialog")).not.toContainText(
    /Preview|Предварительная сборка/,
  );
});
test("WMS tile bbox, cached replay and clear", async ({ page }) => {
  const calls: string[] = [];
  await page.route("https://maps.invalid/**", async (r) => {
    calls.push(r.request().url());
    await r.fulfill({
      path: "public/icon.png",
      contentType: "image/png",
      headers: {
        "access-control-allow-origin": "*",
        "cache-control": "max-age=3600",
      },
    });
  });
  await page.evaluate(() =>
    localStorage.setItem(
      "prefs",
      JSON.stringify({
        xyz: "https://maps.invalid/wms?bbox={bbox}",
        offline: false,
        provider: "custom",
      }),
    ),
  );
  await page.reload();
  await page.getByText("Новый проект").click();
  await expect.poll(() => calls.length).toBeGreaterThan(0);
  expect(
    new URL(calls[0]).searchParams
      .get("bbox")!
      .split(",")
      .map(Number)
      .every(Number.isFinite),
  ).toBe(true);
  await expect
    .poll(() =>
      page.evaluate(
        async () =>
          (await (await caches.open("geopoint2-tiles")).keys()).length,
      ),
    )
    .toBeGreaterThan(0);
  await page.evaluate(() => {
    const p = JSON.parse(localStorage.prefs);
    p.offline = true;
    localStorage.prefs = JSON.stringify(p);
  });
  await page.reload();
  const count = calls.length;
  await page.getByText("Новый проект").click();
  await expect
    .poll(() =>
      page
        .locator(".basemap canvas")
        .first()
        .evaluate((el: HTMLCanvasElement) =>
          el
            .getContext("2d")
            ?.getImageData(0, 0, el.width, el.height)
            .data.some((n, i) => i % 4 === 3 && n > 0),
        ),
    )
    .toBe(true);
  expect(calls.length).toBe(count);
  await page.getByTitle("Настройки", { exact: true }).click();
  await page.getByText("Карты и кэш").click();
  await page.getByText("Очистить кэш", { exact: false }).click();
  await expect
    .poll(() =>
      page.evaluate(
        async () =>
          (await (await caches.open("geopoint2-tiles")).keys()).length,
      ),
    )
    .toBe(0);
});

test("right side properties and table with default radius", async ({
  page,
}) => {
  await page.getByTitle("Настройки").click();
  await page.getByText("Показывать свойства при выборе").click();
  await page.getByText("Таблица точек снизу").click();
  await page
    .locator("dialog .tabs")
    .getByText("Точки", { exact: true })
    .click();
  await page.getByText("Зона у новых точек").click();
  await page.getByLabel("Радиус по умолчанию, м").fill("250");
  await page.getByText("Применить", { exact: true }).click();
  await page.getByText("Новый проект", { exact: true }).click();
  await page.waitForTimeout(360);
  await page
    .getByRole("button", { name: "Объекты", exact: true })
    .first()
    .click();
  await page.getByText("Быстрые точки").click();
  await page.mouse.click(615, 358);
  await expect(page.locator(".inspector")).toContainText("250");
  await page.locator(".bar button").first().click();
  await expect(page.locator(".tableRight .sheet")).toBeVisible();
  await expect(page.locator(".sheet")).toContainText("Точка 1");
  const p = await savedProject(page);
  expect(p.points[0]).toMatchObject({ zone_enabled: true, radius_m: 250 });
  await page.screenshot({ path: "qa/panels.png" });
});
for (const [file, count] of [
  ["import_dd.csv", 5],
  ["import_dms.csv", 5],
  ["import_xy_3857.csv", 3],
  ["import_dd.txt", 3],
  ["import_multisheet.xlsx", 3],
] as const) {
  test("1.5.3 example " + file, async ({ page }) => {
    await pick(page, "Импорт данных", "tests/legacy-input/" + file);
    if (file.endsWith(".xlsx")) {
      await page
        .getByLabel("Лист", { exact: true })
        .selectOption({ label: "SurveyPoints" });
      await page.getByLabel("Строка заголовков").fill("3");
    }
    if (file.includes("3857"))
      await page.getByPlaceholder("EPSG, WKT, PROJ").fill("EPSG:3857");
    await page.getByText("Проверить строки", { exact: false }).click();
    await page.locator("dialog .primary").click();
    await expect(page.locator(".object")).toHaveCount(count);
    const saved = await savedProject(page);
    expect(saved.points[0].latitude).toBeCloseTo(56.6328, 5);
    expect(saved.points[0].longitude).toBeCloseTo(47.8844, 5);
    if (file.includes("dms")) {
      expect(saved.points[4]).toMatchObject({
        latitude: -25.5,
        longitude: -45.25,
      });
      expect(saved.points[3]).toMatchObject({ latitude: 0, longitude: 0 });
    }
    if (file.endsWith("xlsx"))
      expect(saved.points[1]).toMatchObject({
        name: "Пункт Триангуляции 2",
        radius_m: 1000,
      });
    if (file === "import_dd.csv") expect(saved.points[0].radius_m).toBe(10000);
  });
}
test("1.5.3 GeoJSON drawing style, captions and vertex table", async ({
  page,
}) => {
  const choose = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Импорт данных" }).first().click();
  const data = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        geometry: {
          type: "LineString",
          coordinates: [
            [47, 56],
            [47.2, 56.15],
          ],
        },
        properties: {
          name: "Линия",
          tool: "arrow",
          folder: "Контуры",
          color: "#123456",
          width: 6,
          metrics: true,
        },
      },
      {
        type: "Feature",
        geometry: { type: "Point", coordinates: [47.15, 56.2] },
        properties: { name: "Надпись", tool: "text", font: 20 },
      },
    ],
  };
  await (
    await choose
  ).setFiles({
    name: "old.geojson",
    mimeType: "application/geo+json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
  await expect(page.locator(".object")).toHaveCount(2);
  const doc = await savedProject(page);
  expect(doc.map.annotations[0]).toMatchObject(data.features[0].properties);
  expect(doc.map.annotations[1]).toMatchObject({ kind: "text", font: 20 });
  await page.locator(".tools button[title=Экспорт]").click();
  await page.locator("dialog select").first().selectOption("vertices");
  const d = page.waitForEvent("download");
  await page.locator("dialog .primary").click();
  const rows = (await fs.readFile(await (await d).path(), "utf8"))
    .trim()
    .split(/\r?\n/);
  expect(rows).toHaveLength(4);
  expect(rows[2]).toContain("Линия;line;2;47.2;56.15;");
});
test("KMZ includes attachment only on request", async ({ page }) => {
  await page.getByText("Новый проект").click();
  await page.waitForTimeout(360);
  await page
    .getByRole("button", { name: "Добавить точку", exact: true })
    .click();
  await page.mouse.click(670, 345);
  await page.getByText("Вложения", { exact: true }).click();
  await pick(page, "Прикрепить файлы", "public/icon.png");
  await expect(page.locator("dialog")).toContainText("icon.png");
  await page.locator("dialog .primary").click();
  const { unzipSync, strFromU8 } = await import("fflate");
  for (const include of [false, true]) {
    await page.locator(".tools button[title=Экспорт]").click();
    await page.locator("dialog select").first().selectOption("kmz");
    if (include) await page.getByText("Включить файлы вложений в KMZ").click();
    const d = page.waitForEvent("download");
    await page.locator("dialog .primary").click();
    const entries = unzipSync(await fs.readFile(await (await d).path()));
    expect(!!entries["files/0/0/icon.png"]).toBe(include);
    expect(strFromU8(entries["doc.kml"]).includes("files/0/0/icon.png")).toBe(
      include,
    );
  }
});
test("windowed GeoTIFF recovers single-pixel detail past the overview resolution", async ({
  page,
}) => {
  await pick(page, "Карта из файла", "tests/window.tif");
  await expect(page.locator(".bar")).toContainText("window.tif");
  await page.waitForTimeout(600);
  for (let i = 0; i < 6; i++) {
    await page.getByTitle("Приблизить", { exact: true }).click();
    await page.waitForTimeout(285);
  }
  await expect
    .poll(() =>
      page.locator(".map .ol-layer canvas").evaluateAll((els) => {
        let best = 0;
        for (const el of els as HTMLCanvasElement[]) {
          const ctx = el.getContext("2d");
          if (!ctx || el.width < 300) continue;
          const pixels = ctx.getImageData(0, el.height / 2, el.width, 1).data;
          let previous = 0,
            n = 0;
          for (let i = 0; i < pixels.length; i += 4) {
            const channel = pixels[i] - pixels[i + 2];
            if (Math.abs(channel) < 50) continue;
            if (previous * channel < 0) n++;
            previous = channel;
          }
          best = Math.max(best, n);
        }
        return best;
      }),
    )
    .toBeGreaterThan(55);
  await page.screenshot({ path: "qa/detail.png" });
});
