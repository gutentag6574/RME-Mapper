#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod geo;
mod legacy;
mod project;
mod updates;
use base64::{engine::general_purpose::STANDARD, Engine};
use std::{
    collections::HashSet,
    fs,
    path::{Path, PathBuf},
    sync::Mutex,
};
use tauri::{AppHandle, Emitter, Manager, State};

#[tauri::command]
async fn osm_tile(x: u32, y: u32, z: u32, timeout: u64) -> Result<tauri::ipc::Response, String> {
    if z > 19 || x >= 1 << z || y >= 1 << z {
        return Err("Координаты тайла вне карты".into());
    }
    static CLIENT: std::sync::OnceLock<reqwest::Client> = std::sync::OnceLock::new();
    if CLIENT.get().is_none() {
        let _ = CLIENT.set(updates::client()?);
    }
    let res = CLIENT
        .get()
        .unwrap()
        .get(format!("https://tile.openstreetmap.org/{z}/{x}/{y}.png"))
        .header(
            "User-Agent",
            "GeoPointMapper/2.0.0 (+https://github.com/gutentag6574/RME-Mapper)",
        )
        .timeout(std::time::Duration::from_secs(timeout.clamp(5, 120)))
        .send()
        .await
        .map_err(|_| "OpenStreetMap недоступна")?;
    if !res.status().is_success() {
        return Err(format!("OpenStreetMap · HTTP {}", res.status().as_u16()));
    }
    let bytes = res.bytes().await.map_err(err)?;
    if bytes.len() > 4 * 1024 * 1024 || !bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err("Неверный формат тайла".into());
    }
    Ok(tauri::ipc::Response::new(bytes.to_vec()))
}

#[derive(Default)]
struct Files {
    read: Mutex<HashSet<PathBuf>>,
    written: Mutex<HashSet<PathBuf>>,
    recent: Mutex<Vec<PathBuf>>,
    maps: Mutex<Vec<PathBuf>>,
}
fn err<T: std::fmt::Display>(e: T) -> String {
    e.to_string()
}
fn ext(p: &Path) -> String {
    p.extension()
        .unwrap_or_default()
        .to_string_lossy()
        .to_ascii_lowercase()
}
fn is_project(p: &Path) -> bool {
    matches!(ext(p).as_str(), "gpmap" | "rmeproject")
}
fn grant(files: &Files, paths: Vec<PathBuf>) -> Vec<PathBuf> {
    let mut guard = files.read.lock().unwrap();
    paths
        .into_iter()
        .filter_map(|path| {
            let p = path.canonicalize().ok()?;
            if !p.is_file() {
                return None;
            }
            guard.insert(p);
            Some(path)
        })
        .collect()
}
#[tauri::command]
async fn choose(
    state: State<'_, Files>,
    extensions: Vec<String>,
    multiple: bool,
) -> Result<Vec<PathBuf>, String> {
    let mut picker = rfd::AsyncFileDialog::new();
    if !extensions.is_empty() {
        picker = picker.add_filter("GeoPoint Mapper", &extensions)
    }
    let items = if multiple {
        picker.pick_files().await.unwrap_or_default()
    } else {
        picker.pick_file().await.into_iter().collect()
    };
    Ok(grant(
        &state,
        items.iter().map(|f| f.path().to_owned()).collect(),
    ))
}
#[tauri::command]
fn sibling_image(
    state: State<Files>,
    path: PathBuf,
    extensions: Vec<String>,
) -> Result<Vec<PathBuf>, String> {
    let actual = path.canonicalize().map_err(err)?;
    if !state.read.lock().unwrap().contains(&actual)
        || !matches!(
            ext(&path).as_str(),
            "pgw" | "jgw" | "tfw" | "wld" | "jpgw" | "jpegw" | "pngw" | "tifw" | "tiffw" | "prj"
        )
    {
        return Err("Выберите файл привязки".into());
    }
    let images = extensions
        .into_iter()
        .filter(|s| matches!(s.as_str(), "png" | "jpeg" | "jpg" | "tif" | "tiff" | "webp"))
        .map(|e| path.with_extension(e))
        .filter(|candidate| {
            candidate
                .canonicalize()
                .is_ok_and(|image| image.parent() == actual.parent())
        })
        .collect();
    Ok(grant(&state, images))
}
fn links(
    app: &AppHandle,
    path: &Path,
    data: &[u8],
    access: &HashSet<PathBuf>,
) -> Result<(), String> {
    let dir = app.path().app_local_data_dir().map_err(err)?;
    fs::create_dir_all(&dir).map_err(err)?;
    let file = dir.join("linked-files.json");
    let mut list: std::collections::BTreeMap<PathBuf, Vec<PathBuf>> = fs::read(&file)
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_default();
    let p = project::validate(data)?;
    let mut approved = HashSet::new();
    let mut allow = |name: &serde_json::Value| {
        if let Some(raw) = name.as_str().filter(|s| !s.is_empty()) {
            if let Some(folder) = path.parent() {
                let candidate = folder.join(raw);
                if let Ok(actual) = candidate.canonicalize() {
                    if access.contains(&actual) && !is_project(&actual) {
                        approved.insert(actual);
                    }
                }
            }
        }
    };
    allow(&p["map"]["relative_path"]);
    if let Some(items) = p["map"]["raster_overlays"].as_array() {
        for l in items {
            allow(&l["path"]);
        }
    }
    for key in ["/points", "/map/annotations"] {
        if let Some(items) = p.pointer(key).and_then(|v| v.as_array()) {
            for item in items {
                if let Some(files) = item["attachments"].as_array() {
                    for f in files {
                        allow(f);
                    }
                }
            }
        }
    }
    list.insert(
        path.canonicalize().map_err(err)?,
        approved.into_iter().collect(),
    );
    project::save(&file, &serde_json::to_vec(&list).map_err(err)?, false)
}
#[tauri::command]
async fn read_file(
    app: AppHandle,
    state: State<'_, Files>,
    path: PathBuf,
    relative_to: Option<PathBuf>,
) -> Result<tauri::ipc::Response, String> {
    let mut actual = path;
    if let Some(base) = relative_to {
        let origin = base.canonicalize().map_err(err)?;
        if !state.read.lock().unwrap().contains(&origin) {
            return Err("Выберите исходный файл".into());
        }
        let folder = origin.parent().ok_or("Не указан каталог")?;
        let candidate = folder.join(&actual).canonicalize().map_err(err)?;
        if !state.read.lock().unwrap().contains(&candidate)
            && (!candidate.starts_with(folder)
                || !matches!(
                    ext(&candidate).as_str(),
                    "gpkg"
                        | "tif"
                        | "tiff"
                        | "png"
                        | "jpg"
                        | "jpeg"
                        | "jgw"
                        | "pgw"
                        | "tfw"
                        | "wld"
                        | "pngw"
                        | "jpegw"
                        | "jpgw"
                        | "tiffw"
                        | "tifw"
                        | "prj"
                        | "geojson"
                        | "json"
                        | "mbtiles"
                        | "webp"
                        | "pdf"
                        | "csv"
                        | "txt"
                        | "xlsx"
                        | "gpx"
                        | "kml"
                        | "kmz"
                ))
        {
            return Err("Подключите внешний слой через выбор файла".into());
        }
        actual = candidate;
    } else if !state
        .read
        .lock()
        .unwrap()
        .contains(&actual.canonicalize().map_err(err)?)
    {
        return Err("Сначала выберите файл".into());
    }
    if is_project(&actual) {
        let file = app
            .path()
            .app_local_data_dir()
            .map_err(err)?
            .join("linked-files.json");
        if let Ok(bytes) = fs::read(file) {
            if let Ok(list) =
                serde_json::from_slice::<std::collections::BTreeMap<PathBuf, Vec<PathBuf>>>(&bytes)
            {
                if let Some(allowed) = list.get(&actual.canonicalize().map_err(err)?) {
                    let mut read = state.read.lock().unwrap();
                    for p in allowed {
                        if p.is_absolute() && p.canonicalize().ok().as_ref() == Some(p) {
                            read.insert(p.clone());
                        }
                    }
                }
            }
        }
    }
    tauri::async_runtime::spawn_blocking(move || {
        if !actual.is_file() || actual.metadata().map_err(err)?.len() > 512 * 1024 * 1024 {
            return Err("Файл недоступен или больше 512 МБ".to_string());
        }
        let data = fs::read(&actual).map_err(err)?;
        // parseProject normalizes 1.x aliases and missing IDs before validation.
        // On writes project::save still validates the complete normalized document.
        Ok(tauri::ipc::Response::new(data))
    })
    .await
    .map_err(err)?
}
#[tauri::command]
async fn save_file(
    app: AppHandle,
    state: State<'_, Files>,
    name: String,
    body: String,
    binary: bool,
    current: Option<PathBuf>,
    origin: Option<PathBuf>,
) -> Result<Option<PathBuf>, String> {
    let suffix = ext(Path::new(&name));
    if !matches!(
        suffix.as_str(),
        "rmeproject"
            | "gpmap"
            | "csv"
            | "xlsx"
            | "txt"
            | "kml"
            | "kmz"
            | "gpx"
            | "json"
            | "geojson"
            | "zip"
            | "png"
            | "jpg"
            | "jpeg"
            | "pdf"
            | "pgw"
            | "wld"
            | "prj"
            | "jgw"
            | "tfw"
            | "gpkg"
    ) {
        return Err("Неизвестный тип файла".into());
    }
    let path = if let Some(current) = current {
        if !state.written.lock().unwrap().contains(&current) || !is_project(&current) {
            return Err("Используйте «Сохранить как»".into());
        }
        current
    } else {
        let selected = rfd::AsyncFileDialog::new()
            .set_file_name(&name)
            .add_filter(&suffix, [suffix.as_str()].as_slice())
            .save_file()
            .await;
        let Some(file) = selected else {
            return Ok(None);
        };
        let mut dest = file.path().to_path_buf();
        if dest.extension().is_none() {
            dest.set_extension(&suffix);
        }
        if ext(&dest) != suffix {
            return Err(format!("Выберите файл .{suffix}"));
        }
        if is_project(&dest) && dest.exists() && !state.written.lock().unwrap().contains(&dest) {
            return Err("Для сохранности исходного проекта выберите новое имя".into());
        }
        dest
    };
    let target = path.clone();
    let access = state.read.lock().unwrap().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let bytes = if binary {
            STANDARD.decode(body).map_err(err)?
        } else {
            body.into_bytes()
        };
        let bytes = if is_project(&target) {
            project::relocate(&bytes, origin.as_deref(), &target)?
        } else {
            bytes
        };
        project::save(&target, &bytes, is_project(&target))?;
        if is_project(&target) {
            let _ = links(&app, &target, &bytes, &access);
        }
        Ok::<(), String>(())
    })
    .await
    .map_err(err)??;
    state.written.lock().unwrap().insert(path.clone());
    grant(&state, vec![path.clone()]);
    Ok(Some(path))
}
#[tauri::command]
fn startup(state: State<Files>) -> Vec<PathBuf> {
    grant(
        &state,
        std::env::args_os()
            .skip(1)
            .map(PathBuf::from)
            .filter(|p| is_project(p))
            .collect(),
    )
}
#[tauri::command]
async fn recovery(
    app: AppHandle,
    op: String,
    data: Option<String>,
) -> Result<Option<String>, String> {
    let dir = app.path().app_local_data_dir().map_err(err)?;
    fs::create_dir_all(&dir).map_err(err)?;
    let file = dir.join("session.gpmap");
    match op.as_str() {
        "read" if file.exists() => return fs::read_to_string(file).map(Some).map_err(err),
        "write" => {
            let data = data.ok_or("Нет данных")?;
            project::validate(data.as_bytes())?;
            project::save(&file, data.as_bytes(), false)?;
        }
        "clear" if file.exists() => fs::remove_file(file).map_err(err)?,
        _ => {}
    }
    Ok(None)
}
#[tauri::command]
fn self_test(app: AppHandle, result: Option<i32>) -> bool {
    if !std::env::args_os().any(|a| a == "--self-test") {
        return false;
    }
    if let Some(code) = result {
        app.exit(code)
    }
    true
}
fn is_map(p: &Path) -> bool {
    matches!(
        ext(p).as_str(),
        "png" | "jpg" | "jpeg" | "webp" | "tif" | "tiff" | "gpkg" | "mbtiles"
    )
}
#[tauri::command]
fn recent(
    app: AppHandle,
    state: State<Files>,
    path: Option<PathBuf>,
    clear: bool,
    maps: bool,
) -> Result<Vec<PathBuf>, String> {
    let mut items = (if maps { &state.maps } else { &state.recent })
        .lock()
        .unwrap();
    let dir = app.path().app_local_data_dir().map_err(err)?;
    let file = dir.join(if maps { "maps.json" } else { "recent.json" });
    if path.is_none() && !clear {
        return Ok(items.clone());
    }
    if clear {
        items.clear()
    }
    if let Some(p) = path {
        if !(if maps { is_map(&p) } else { is_project(&p) })
            || !state
                .read
                .lock()
                .unwrap()
                .contains(&p.canonicalize().map_err(err)?)
        {
            return Err("Сначала выберите проект".into());
        }
        items.retain(|v| v != &p);
        items.insert(0, p);
        items.truncate(10);
    }
    fs::create_dir_all(dir).map_err(err)?;
    project::save(&file, &serde_json::to_vec(&*items).map_err(err)?, false)?;
    Ok(items.clone())
}
#[tauri::command]
fn accessible(state: State<Files>, paths: Vec<PathBuf>, origin: Option<PathBuf>) -> Vec<bool> {
    let guard = state.read.lock().unwrap();
    let base = origin
        .and_then(|p| p.canonicalize().ok())
        .filter(|p| guard.contains(p))
        .and_then(|p| p.parent().map(Path::to_owned));
    paths
        .into_iter()
        .map(|name| {
            let full = if name.is_absolute() {
                name
            } else if let Some(dir) = &base {
                dir.join(name)
            } else {
                return false;
            };
            full.canonicalize().is_ok_and(|p| {
                (guard.contains(&p) || base.as_ref().is_some_and(|dir| p.starts_with(dir)))
                    && p.is_file()
            })
        })
        .collect()
}
fn launch_default(target: &std::ffi::OsStr) -> Result<(), String> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL};
    let s = target.encode_wide().chain([0]).collect::<Vec<_>>();
    let null = std::ptr::null();
    // All arguments outlive ShellExecuteW. No command shell or command line is involved.
    let ret = unsafe {
        ShellExecuteW(
            std::ptr::null_mut(),
            null,
            s.as_ptr(),
            null,
            null,
            SW_SHOWNORMAL,
        )
    };
    if ret as isize <= 32 {
        return Err("Не удалось открыть приложение Windows".into());
    }
    Ok(())
}
#[tauri::command]
fn open_releases() -> Result<(), String> {
    launch_default("https://github.com/gutentag6574/RME-Mapper/releases".as_ref())
}
#[tauri::command]
fn open_contact(target: String) -> Result<(), String> {
    let url = match target.as_str() {
        "telegram" => "https://t.me/enotis03",
        "mail" => "mailto:zingeevruslan@gmail.com",
        _ => return Err("Неизвестный контакт".into()),
    };
    launch_default(url.as_ref())
}
#[tauri::command]
fn open_attachment(
    state: State<Files>,
    path: PathBuf,
    origin: Option<PathBuf>,
) -> Result<(), String> {
    let guard = state.read.lock().unwrap();
    let dir = origin
        .and_then(|p| p.canonicalize().ok())
        .filter(|p| guard.contains(p) && is_project(p))
        .and_then(|p| p.parent().map(Path::to_owned));
    let absolute = if path.is_absolute() {
        path
    } else {
        dir.as_ref().ok_or("Выберите вложение")?.join(path)
    };
    let actual = absolute.canonicalize().map_err(err)?;
    if !actual.is_file()
        || !(guard.contains(&actual) || dir.as_ref().is_some_and(|p| actual.starts_with(p)))
    {
        return Err("Выберите вложение повторно".into());
    }
    if !matches!(
        ext(&actual).as_str(),
        "png"
            | "jpeg"
            | "jpg"
            | "webp"
            | "bmp"
            | "gif"
            | "tif"
            | "tiff"
            | "pdf"
            | "docx"
            | "xlsx"
            | "pptx"
            | "txt"
            | "csv"
            | "odt"
            | "ods"
            | "mp4"
            | "mp3"
            | "wav"
            | "avi"
            | "gpx"
            | "kml"
            | "geojson"
    ) {
        return Err("Для этого типа вложения скопируйте путь и откройте файл вручную".into());
    }
    drop(guard);
    launch_default(actual.as_os_str())
}
fn main() {
    let mut builder = tauri::Builder::default()
        .manage(Files::default())
        .manage(updates::Pending::default());
    if !std::env::args_os().any(|a| a == "--self-test") {
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, args, cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.show();
                let _ = w.set_focus();
            }
            let paths = grant(
                &app.state::<Files>(),
                args.into_iter()
                    .skip(1)
                    .map(|p| Path::new(&cwd).join(p))
                    .filter(|p| is_project(p))
                    .collect(),
            );
            if !paths.is_empty() {
                let _ = app.emit("open-files", paths);
            }
        }));
    }
    builder
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::DragDrop(tauri::DragDropEvent::Drop { paths, .. }) = event {
                let list = grant(&window.state::<Files>(), paths.clone());
                let _ = window.emit("open-files", list);
            }
        })
        .setup(|app| {
            if std::env::args_os().any(|a| a == "--self-test") {
                let handle = app.handle().clone();
                std::thread::spawn(move || {
                    std::thread::sleep(std::time::Duration::from_secs(75));
                    handle.exit(99);
                });
            } else if let Some(w) = app.get_webview_window("main") {
                for maps in [false, true] {
                    let history = app.path().app_local_data_dir()?.join(if maps {
                        "maps.json"
                    } else {
                        "recent.json"
                    });
                    if let Ok(bytes) = fs::read(history) {
                        if let Ok(items) = serde_json::from_slice::<Vec<PathBuf>>(&bytes) {
                            let state = app.state::<Files>();
                            *(if maps { &state.maps } else { &state.recent })
                                .lock()
                                .unwrap() = grant(
                                &state,
                                items
                                    .into_iter()
                                    .filter(|p| {
                                        p.is_absolute()
                                            && if maps { is_map(p) } else { is_project(p) }
                                    })
                                    .take(10)
                                    .collect(),
                            );
                        }
                    }
                }
                w.show()?;
                w.set_focus()?;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            updates::check_updates,
            updates::network_test,
            osm_tile,
            updates::fetch_update,
            updates::install_update,
            sibling_image,
            open_contact,
            open_attachment,
            open_releases,
            recent,
            accessible,
            self_test,
            choose,
            read_file,
            save_file,
            startup,
            legacy::read_legacy,
            recovery,
            geo::survey,
            geo::nearby
        ])
        .run(tauri::generate_context!())
        .expect("Не удалось запустить GeoPoint Mapper");
}
