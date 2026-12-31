//! Optional import from the 1.5 Windows QSettings store. No write handles or credentials.
use std::collections::BTreeMap;

#[cfg(windows)]
fn value(section: &str, key: &str) -> Option<String> {
    use windows_sys::Win32::System::Registry::*;
    let wide = |s: &str| s.encode_utf16().chain(Some(0)).collect::<Vec<_>>();
    let path = wide(&format!(
        r"Software\GeoPointMapper\GeoPointMapper\{section}"
    ));
    let name = wide(key);
    let mut kind = 0;
    let mut size = 0;
    let flags = RRF_RT_REG_SZ | RRF_RT_REG_DWORD;
    // RegGetValueW measures in bytes. Use aligned storage for both DWORD and UTF-16.
    let read = |dst, kind: &mut u32, size: &mut u32| unsafe {
        RegGetValueW(
            HKEY_CURRENT_USER,
            path.as_ptr(),
            name.as_ptr(),
            flags,
            kind,
            dst,
            size,
        )
    };
    if read(std::ptr::null_mut(), &mut kind, &mut size) != 0 || size == 0 || size > 1024 * 1024 {
        return None;
    }
    let mut buf = vec![0u32; (size as usize).div_ceil(4)];
    if read(buf.as_mut_ptr().cast(), &mut kind, &mut size) != 0 {
        return None;
    }
    match kind {
        REG_DWORD => Some(buf[0].to_string()),
        REG_SZ => {
            let words = buf
                .into_iter()
                .flat_map(|v| [v as u16, (v >> 16) as u16])
                .take_while(|n| *n != 0)
                .collect::<Vec<_>>();
            String::from_utf16(&words).ok()
        }
        _ => None,
    }
}
#[tauri::command]
pub fn read_legacy() -> BTreeMap<String, String> {
    #[cfg(windows)]
    {
        [
            ("ui", "language"),
            ("ui", "left_panel_visible"),
            ("ui", "right_panel_visible"),
            ("ui", "toolbar_visible"),
            ("ui", "statusbar_visible"),
            ("ui", "points_bottom"),
            ("ui", "auto_properties"),
            ("points", "defaults"),
            ("general", "startup_behavior"),
            ("network", "timeout_sec"),
            ("ui", "show_points_visible"),
            ("ui", "show_zones_visible"),
            ("ui", "show_scale_indicator"),
            ("ui", "show_coordinate_grid"),
            ("ui", "point_labels_mode"),
            ("ui", "point_label_content"),
            ("online_maps", "cache_max_mb"),
            ("online_maps", "custom_providers"),
            ("coordinates", "distance_unit"),
            ("import", "mapping_presets"),
        ]
        .into_iter()
        .filter_map(|(s, k)| value(s, k).map(|v| (k.to_owned(), v)))
        .collect()
    }
    #[cfg(not(windows))]
    BTreeMap::new()
}
