fn main() {
    // GCC 16 also injects a generic manifest. Keep Tauri's common-controls
    // manifest and override only the application link, leaving the SDK intact.
    if std::env::var("TARGET").unwrap().ends_with("windows-gnu") {
        if let Ok(out) = std::process::Command::new("gcc").arg("-dumpspecs").output() {
            let text = String::from_utf8_lossy(&out.stdout).replace("\r\n", "\n");
            let rule = "%{!shared:%:if-exists(default-manifest.o%s)}";
            if let Some(line) = text
                .split("*endfile:\n")
                .nth(1)
                .and_then(|s| s.lines().next())
                .filter(|s| s.contains(rule))
            {
                let file = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap())
                    .join("tauri.specs");
                std::fs::write(&file, format!("*endfile:\n{}\n\n", line.replace(rule, "")))
                    .unwrap();
                println!("cargo:rustc-link-arg=-specs={}", file.display());
            }
        }
    }
    tauri_build::build()
}
