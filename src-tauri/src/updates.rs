//! Stable 2.x releases only. The WebView never supplies a URL or an executable path.
use reqwest::Client;
use serde::Serialize;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{fs, path::PathBuf, time::Duration};
use tauri::{AppHandle, Manager};
const API: &str = "https://api.github.com/repos/gutentag6574/RME-Mapper/releases?per_page=50";
const FILES: &str = "https://github.com/gutentag6574/RME-Mapper/releases/download";
const MAX: usize = 256 * 1024 * 1024;
type Result<T> = std::result::Result<T, String>;
#[derive(Serialize, Debug)]
pub struct Release {
    tag_name: String,
    body: String,
    portable: bool,
    asset: Option<String>,
}
fn version(tag: &str) -> Option<[u32; 3]> {
    let raw = tag.strip_prefix('v').unwrap_or(tag);
    let nums: [u32; 3] = raw
        .split('.')
        .map(|s| s.parse::<u32>())
        .collect::<std::result::Result<Vec<_>, _>>()
        .ok()?
        .try_into()
        .ok()?;
    (nums[0] == 2 && raw == format!("{}.{}.{}", nums[0], nums[1], nums[2])).then_some(nums)
}
fn allowed_names(tag: &str, portable: bool) -> Vec<String> {
    let v = tag.trim_start_matches('v');
    let targets: &[&str] = if portable {
        &["portable.zip", "Portable-x64.zip"]
    } else {
        &["Setup-x64.exe"]
    };
    targets
        .iter()
        .map(|s| format!("GeoPointMapper-{v}-{s}"))
        .collect()
}
fn latest(data: &Value, portable: bool) -> Option<Release> {
    let current = version(env!("CARGO_PKG_VERSION"))?;
    data.as_array()?
        .iter()
        .filter_map(|row| {
            if row["draft"] != false || row["prerelease"] != false {
                return None;
            }
            let tag = row["tag_name"].as_str()?;
            let v = version(tag)?;
            if v <= current {
                return None;
            }
            let assets = row["assets"].as_array()?;
            let has = |s: &str| assets.iter().any(|a| a["name"] == s);
            let asset = allowed_names(tag, portable)
                .into_iter()
                .find(|f| has(f) && has("release_manifest.json"));
            Some((
                v,
                Release {
                    tag_name: tag.into(),
                    body: row["body"].as_str().unwrap_or("").into(),
                    portable,
                    asset,
                },
            ))
        })
        .max_by_key(|r| r.0)
        .map(|r| r.1)
}
pub(super) fn client() -> Result<Client> {
    Client::builder()
        .user_agent(concat!("GeoPointMapper/", env!("CARGO_PKG_VERSION")))
        .https_only(true)
        .connect_timeout(Duration::from_secs(8))
        .timeout(Duration::from_secs(150))
        .build()
        .map_err(super::err)
}
pub(super) async fn bytes(c: &Client, url: &str, max: usize) -> Result<Vec<u8>> {
    let mut response = c
        .get(url)
        .timeout(Duration::from_secs(if max <= 6_000_000 { 16 } else { 150 }))
        .send()
        .await
        .map_err(|_| "Не удалось связаться с GitHub")?
        .error_for_status()
        .map_err(|e| format!("GitHub · HTTP {}", e.status().unwrap_or_default()))?;
    let mut data = Vec::new();
    while let Some(part) = response.chunk().await.map_err(|_| "Соединение прервано")?
    {
        if data.len() + part.len() > max {
            return Err("Превышен размер файла обновления".into());
        }
        data.extend_from_slice(&part);
    }
    Ok(data)
}
fn portable() -> bool {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| !d.join("unins000.exe").is_file()))
        .unwrap_or(true)
}
// The fallback is hosted on the same repository. Only an explicitly marked
// stable 2.x manifest may supply an asset, and its URL is derived locally.
const FALLBACK: &str =
    "https://github.com/gutentag6574/RME-Mapper/releases/latest/download/release_manifest.json";
fn fallback(data: &Value, portable: bool) -> Result<Option<Release>> {
    if data["product"] != "GeoPoint Mapper" || data["build_type"] != "release" {
        return Err("Нет данных о стабильном выпуске".into());
    }
    let v = data["version"].as_str().ok_or("Отсутствует версия")?;
    if v.starts_with("1.")
        && v.split('.').count() == 3
        && v.split('.').all(|n| n.parse::<u32>().is_ok())
    {
        return Ok(None);
    }
    let ver = version(v).ok_or("Некорректная версия")?;
    if ver <= version(env!("CARGO_PKG_VERSION")).unwrap() {
        return Ok(None);
    }
    let tag = data["tag"].as_str().unwrap_or(v);
    if version(tag) != Some(ver) {
        return Err("Версия тега не совпадает".into());
    }
    let mut release = Release {
        tag_name: tag.into(),
        body: data["release_notes"]["ru"]
            .as_str()
            .unwrap_or_default()
            .into(),
        portable,
        asset: None,
    };
    for name in allowed_names(tag, portable) {
        release.asset = Some(name);
        if expected(data, &release).is_ok() {
            return Ok(Some(release));
        }
    }
    Err("Не удалось проверить пакет обновления".into())
}
async fn from_api(c: &Client) -> Result<Option<Release>> {
    let data: Value =
        serde_json::from_slice(&bytes(c, API, 6_000_000).await?).map_err(super::err)?;
    if !data.is_array() {
        return Err("Недоступен список версий".into());
    }
    Ok(latest(&data, portable()))
}
async fn from_manifest(c: &Client) -> Result<Option<Release>> {
    let data: Value =
        serde_json::from_slice(&bytes(c, FALLBACK, 1024 * 1024).await?).map_err(super::err)?;
    fallback(&data, portable())
}
#[tauri::command]
pub async fn check_updates() -> Result<Option<Release>> {
    let c = client()?;
    match from_api(&c).await {
        Ok(r) => Ok(r),
        Err(_) => from_manifest(&c).await,
    }
}
#[tauri::command]
pub fn network_test() -> bool {
    std::env::args_os().any(|a| a == "--self-test")
        && std::env::args_os().any(|a| a == "--network-test")
}
fn expected(info: &Value, r: &Release) -> Result<(usize, String)> {
    let name = r
        .asset
        .as_ref()
        .ok_or("Нет пакета для текущей версии Windows")?;
    if info["version"].as_str().and_then(version) != version(&r.tag_name)
        || !matches!(info["architecture"].as_str(), Some("x64" | "amd64"))
    {
        return Err("Версия или архитектура не совпадают".into());
    }
    let a = info["artifacts"]
        .as_array()
        .and_then(|list| list.iter().find(|v| v["name"] == name.as_str()))
        .ok_or("В манифесте нет пакета")?;
    let size = a["size_bytes"].as_u64().unwrap_or_default() as usize;
    let hash = a["sha256"]
        .as_str()
        .unwrap_or_default()
        .to_ascii_lowercase();
    if size == 0 || size > MAX || hash.len() != 64 || !hash.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("Некорректный манифест".into());
    }
    Ok((size, hash))
}
fn digest(data: &[u8]) -> String {
    Sha256::digest(data)
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}
#[derive(Default)]
pub struct Pending(std::sync::Mutex<Option<(PathBuf, usize, String)>>);
#[tauri::command]
pub fn install_update(state: tauri::State<Pending>) -> Result<()> {
    let (exe, size, hash) = state
        .0
        .lock()
        .unwrap()
        .take()
        .ok_or("Сначала загрузите обновление")?;
    if portable() {
        return Err("Установка доступна только в установленной версии".into());
    }
    verify(&fs::read(&exe).map_err(super::err)?, size, &hash, false)?;
    std::process::Command::new(&exe)
        .current_dir(exe.parent().unwrap())
        .spawn()
        .map_err(super::err)?;
    Ok(())
}
fn verify(data: &[u8], size: usize, hash: &str, portable: bool) -> Result<()> {
    if data.len() != size
        || !data.starts_with(if portable { b"PK" } else { b"MZ" })
        || digest(data) != hash
    {
        return Err("Размер, тип или SHA-256 не совпадает. Запуск отменён.".into());
    }
    Ok(())
}
#[tauri::command]
pub async fn fetch_update(app: AppHandle, tag: String) -> Result<Option<PathBuf>> {
    let r = check_updates()
        .await?
        .filter(|r| r.tag_name == tag)
        .ok_or("Список обновлений изменился. Повторите проверку.")?;
    let name = r
        .asset
        .as_ref()
        .ok_or("Для этой сборки нет проверяемого пакета")?;
    let c = client()?;
    let url = format!("{FILES}/{tag}");
    let manifest: Value = serde_json::from_slice(
        &bytes(&c, &format!("{url}/release_manifest.json"), 1024 * 1024).await?,
    )
    .map_err(super::err)?;
    let (size, hash) = expected(&manifest, &r)?;
    let data = bytes(&c, &format!("{url}/{name}"), size).await?;
    verify(&data, size, &hash, r.portable)?;
    if r.portable {
        let Some(f) = rfd::AsyncFileDialog::new()
            .set_file_name(name)
            .add_filter("ZIP", &["zip"])
            .save_file()
            .await
        else {
            return Ok(None);
        };
        if super::ext(f.path()) != "zip" {
            return Err("Выберите архив ZIP".into());
        }
        super::project::save(f.path(), &data, false)?;
        return Ok(Some(f.path().to_owned()));
    }
    let dir = app
        .path()
        .app_local_data_dir()
        .map_err(super::err)?
        .join("updates");
    fs::create_dir_all(&dir).map_err(super::err)?;
    let exe = dir.join(name);
    super::project::save(&exe, &data, false)?;
    verify(&fs::read(&exe).map_err(super::err)?, size, &hash, false)?;
    *app.state::<Pending>().0.lock().unwrap() = Some((exe.clone(), size, hash));
    Ok(Some(exe))
}
#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn fallback_requires_release_and_matching_tag() {
        let mut m = json!({"product":"GeoPoint Mapper","build_type":"release","version":"2.0.1","architecture":"x64","tag":"v2.0.1","release_notes":{"ru":"Правки"},"artifacts":[{"name":"GeoPointMapper-2.0.1-portable.zip","size_bytes":10,"sha256":"a".repeat(64)}]});
        assert_eq!(fallback(&m, true).unwrap().unwrap().body, "Правки");
        assert!(fallback(&m, false).is_err());
        m["tag"] = json!("v2.0.2");
        assert!(fallback(&m, true).is_err());
        m["version"] = json!("1.5.3");
        assert!(fallback(&m, true).unwrap().is_none());
    }
    #[test]
    fn stable_and_newer_only() {
        let mut rows = vec![];
        for tag in [
            "v2.0.0",
            "v1.9.9",
            "v2.0.2",
            "v2.0.10",
            "3.0.0",
            "2.1.0-beta",
            "v2.2.3/../",
        ] {
            rows.push(json!({"tag_name":tag,"draft":false,"prerelease":false,"assets":[]}))
        }
        rows.push(json!({"tag_name":"v2.5.0","draft":true,"prerelease":false,"assets":[]}));
        assert_eq!(latest(&json!(rows), false).unwrap().tag_name, "v2.0.10");
    }
    #[test]
    #[ignore = "Runs from build.ps1 after both release artifacts have been written"]
    fn check_packaged_updates() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../output");
        let m: Value =
            serde_json::from_slice(&fs::read(dir.join("release_manifest.json")).unwrap()).unwrap();
        assert_eq!(m["product"], "GeoPoint Mapper");
        assert_eq!(m["version"], env!("CARGO_PKG_VERSION"));
        assert_eq!(m["artifacts"].as_array().unwrap().len(), 2);
        for portable in [true, false] {
            let tag = m["version"].as_str().unwrap();
            let name = allowed_names(tag, portable).into_iter().next().unwrap();
            let r = Release {
                tag_name: tag.into(),
                portable,
                asset: Some(name.clone()),
                body: String::new(),
            };
            let (size, hash) = expected(&m, &r).unwrap();
            let data = fs::read(dir.join(name)).unwrap();
            verify(&data, size, &hash, portable).unwrap();
            assert!(verify(&data[..data.len() - 1], size, &hash, portable).is_err());
        }
    }
    #[test]
    fn reject_changed_bytes_and_wrong_target() {
        let name = "GeoPointMapper-2.0.1-Setup-x64.exe";
        let release=latest(&json!([{"tag_name":"v2.0.1","draft":false,"prerelease":false,"assets":[{"name":name},{"name":"release_manifest.json"}]}]),false).unwrap();
        let data = b"MZtest";
        let mut info = json!({"version":"2.0.1","architecture":"x64","artifacts":[{"name":name,"size_bytes":data.len(),"sha256":digest(data)}]});
        let (size, digest) = expected(&info, &release).unwrap();
        assert!(verify(data, size, &digest, false).is_ok());
        assert!(verify(b"MZedit", size, &digest, false).is_err());
        assert!(verify(data, size, &digest, true).is_err());
        info["architecture"] = json!("arm64");
        assert!(expected(&info, &release).is_err());
    }
}
