use serde_json::Value;
use std::{collections::HashSet, fs, io::Write, path::Path};
use tempfile::NamedTempFile;

pub const MAX_POINTS: usize = 100_000;
pub fn validate(data: &[u8]) -> Result<Value, String> {
    let project: Value =
        serde_json::from_slice(data.strip_prefix(&[239, 187, 191]).unwrap_or(data))
            .map_err(|e| format!("Ошибка чтения проекта: {e}"))?;
    if !matches!(
        project["format"].as_str(),
        Some("GeoPoint Mapper Project" | "RME-Mapper Project")
    ) || !(project["version"] == 1 || project["version"] == "1")
    {
        return Err("Неизвестный формат или версия проекта".into());
    }
    let points = project["points"]
        .as_array()
        .ok_or("В проекте отсутствует список точек")?;
    if points.len() > MAX_POINTS {
        return Err("Превышено ограничение в 100 000 точек".into());
    }
    let mut ids = HashSet::new();
    for (i, p) in points.iter().enumerate() {
        let id = p["id"].as_str().unwrap_or_default();
        let lat = p["latitude"].as_f64().unwrap_or(f64::NAN);
        let lon = p["longitude"].as_f64().unwrap_or(f64::NAN);
        if id.is_empty()
            || !ids.insert(id)
            || !(-90.0..=90.0).contains(&lat)
            || !(-180.0..=180.0).contains(&lon)
        {
            return Err(format!(
                "Точка №{} — проверьте координаты и идентификатор. Исходный файл сохранён.",
                i + 1
            ));
        }
    }
    if let Some(shapes) = project["map"]["annotations"].as_array() {
        for s in shapes {
            if let Some(nodes) = s["coordinates"].as_array() {
                if nodes.iter().any(|pt| {
                    !pt[0].as_f64().is_some_and(|x| x.abs() <= 180.)
                        || !pt[1].as_f64().is_some_and(|y| y.abs() <= 90.)
                }) {
                    return Err("Некорректные координаты объекта".into());
                }
            }
        }
    }
    Ok(project)
}

fn commit(path: &Path, bytes: &[u8]) -> Result<(), String> {
    let mut temp = NamedTempFile::new_in(path.parent().ok_or("Не указан каталог")?)
        .map_err(|e| e.to_string())?;
    temp.write_all(bytes)
        .and_then(|_| temp.as_file().sync_all())
        .map_err(|e| e.to_string())?;
    temp.persist(path).map_err(|e| e.to_string())?;
    Ok(())
}
pub fn save(path: &Path, bytes: &[u8], project: bool) -> Result<(), String> {
    if project {
        validate(bytes)?;
        if path.exists() {
            let old = fs::read(path).map_err(|e| e.to_string())?;
            if old == bytes {
                return Ok(());
            }
            let mut name = path.as_os_str().to_os_string();
            name.push(".bak");
            commit(Path::new(&name), &old)?;
        }
    }
    commit(path, bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn roundtrip() {
        let data = include_bytes!("../../tests/legacy.gpmap");
        let mut p = validate(data).unwrap();
        assert_eq!(p["points"].as_array().unwrap().len(), 48);
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("Лес.gpmap");
        save(&path, data, true).unwrap();
        p["format"] = "RME-Mapper Project".into();
        p["map"]["extension"] = serde_json::json!({"values":[1,2,3]});
        let bytes = serde_json::to_vec(&p).unwrap();
        save(&path, &bytes, true).unwrap();
        assert_eq!(fs::read(dir.path().join("Лес.gpmap.bak")).unwrap(), data);
        assert!(save(&path, b"{}", true).is_err());
        assert_eq!(validate(&fs::read(path).unwrap()).unwrap(), p);
    }
    #[test]
    fn no_skipped_points() {
        let mut p = validate(include_bytes!("../../tests/legacy.gpmap")).unwrap();
        p["points"][1]["id"] = p["points"][0]["id"].clone();
        assert!(validate(&serde_json::to_vec(&p).unwrap()).is_err());
        p["points"][1]["id"] = "new".into();
        p["points"][1]["latitude"] = 95.into();
        assert!(validate(&serde_json::to_vec(&p).unwrap()).is_err());
    }
}

pub fn relocate(data: &[u8], origin: Option<&Path>, save_to: &Path) -> Result<Vec<u8>, String> {
    let mut value = validate(data)?;
    let Some(dest) = save_to.parent() else {
        return Err("Не задана папка проекта".into());
    };
    fn update(v: &mut Value, origin: Option<&Path>, dest: &Path) {
        let Some(name) = v.as_str().filter(|s| !s.is_empty()) else {
            return;
        };
        let original = Path::new(name);
        if original.is_relative() && origin.is_none() {
            return;
        }
        let absolute = if original.is_absolute() {
            original.to_owned()
        } else {
            origin.unwrap().join(original)
        };
        let new = absolute.strip_prefix(dest).unwrap_or(&absolute);
        *v = Value::String(new.to_string_lossy().replace('\\', "/"));
    }
    let origin = origin.and_then(Path::parent);
    if value["map"]["map_id"] != "mari_el" {
        if let Some(item) = value
            .get_mut("map")
            .and_then(|v| v.get_mut("relative_path"))
        {
            update(item, origin, dest)
        }
    }
    if let Some(layers) = value
        .pointer_mut("/map/raster_overlays")
        .and_then(Value::as_array_mut)
    {
        for l in layers {
            if let Some(path) = l.get_mut("path") {
                update(path, origin, dest)
            }
        }
    }
    for key in ["/points", "/map/annotations"] {
        if let Some(items) = value.pointer_mut(key).and_then(|v| v.as_array_mut()) {
            for item in items {
                if let Some(files) = item.get_mut("attachments").and_then(Value::as_array_mut) {
                    for path in files {
                        update(path, origin, dest)
                    }
                }
            }
        }
    }
    serde_json::to_vec_pretty(&value).map_err(|e| e.to_string())
}

#[test]
fn moving_copy_preserves_references() {
    let data = include_bytes!("../../tests/legacy.gpmap");
    let mut old = validate(data).unwrap();
    old["points"][0]["attachments"] = serde_json::json!(["photo.jpg"]);
    old["map"]["raster_overlays"] = serde_json::json!([{"path":"layers/map.png","custom":3}]);
    let bytes = serde_json::to_vec(&old).unwrap();
    let moved = relocate(
        &bytes,
        Some(Path::new("one/old.gpmap")),
        Path::new("two/new.gpmap"),
    )
    .unwrap();
    let copy = validate(&moved).unwrap();
    assert_eq!(copy["map"]["relative_path"], old["map"]["relative_path"]);
    assert_eq!(copy["points"][0]["attachments"][0], "one/photo.jpg");
    assert_eq!(
        copy["map"]["raster_overlays"][0]["path"],
        "one/layers/map.png"
    );
    assert_eq!(copy["map"]["raster_overlays"][0]["custom"], 3);
    assert_eq!(copy["points"][1], old["points"][1]);
}
