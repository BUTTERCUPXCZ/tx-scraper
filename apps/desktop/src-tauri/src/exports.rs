//! Copies a finished export out of the app's data directory to a folder the user picks (docs/10). The webview passes
//! only an export ID; the source path is built here and the destination comes from the native dialog.
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use tauri::{AppHandle, Manager};
use tauri_plugin_dialog::DialogExt;

pub fn valid_export_id(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// Copies `source` into a new `<parent>/tx-dataset-export-<id>`; never overwrites and refuses links.
pub fn copy_export(source: &Path, parent: &Path, export_id: &str) -> io::Result<PathBuf> {
    let destination = parent.join(format!("tx-dataset-export-{export_id}"));
    if destination.symlink_metadata().is_ok() {
        return Err(io::Error::new(io::ErrorKind::AlreadyExists, format!("{} already exists", destination.display())));
    }
    copy_tree(source, &destination)?;
    Ok(destination)
}

fn copy_tree(source: &Path, destination: &Path) -> io::Result<()> {
    fs::create_dir(destination)?;
    for entry in fs::read_dir(source)? {
        let entry = entry?;
        let kind = entry.file_type()?; // does not follow links
        let target = destination.join(entry.file_name());
        if kind.is_dir() {
            copy_tree(&entry.path(), &target)?;
        } else if kind.is_file() {
            fs::copy(entry.path(), &target)?;
        } else {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "export contains a link or special file"));
        }
    }
    Ok(())
}

/// Returns the folder written, or None when the user cancels the dialog.
#[tauri::command]
pub async fn save_export(app: AppHandle, export_id: String) -> Result<Option<String>, String> {
    if !valid_export_id(&export_id) {
        return Err("invalid export id".into());
    }
    let source = app.path().app_data_dir().map_err(|e| e.to_string())?.join("exports").join(&export_id);
    match source.symlink_metadata() {
        Ok(meta) if meta.is_dir() => {}
        _ => return Err("this export is not finished or no longer exists".into()),
    }
    let Some(picked) = app.dialog().file().set_title("Save export to folder").blocking_pick_folder() else {
        return Ok(None);
    };
    let parent = picked.into_path().map_err(|e| e.to_string())?;
    copy_export(&source, &parent, &export_id).map(|p| Some(p.display().to_string())).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("txds-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn export_ids_are_32_lowercase_hex() {
        assert!(valid_export_id(&"a1".repeat(16)));
        for bad in ["", "../../etc/passwd", &"A".repeat(32), &"a".repeat(31), &format!("{}/", "a".repeat(31))] {
            assert!(!valid_export_id(bad), "{bad}");
        }
    }

    #[test]
    fn copies_the_tree_and_never_overwrites() {
        let root = temp("copy");
        let source = root.join("src");
        fs::create_dir_all(source.join("markdown")).unwrap();
        fs::write(source.join("manifest.json"), b"{}").unwrap();
        fs::write(source.join("markdown/ra-1-v1.md"), b"# RA 1").unwrap();
        let out = root.join("out");
        fs::create_dir(&out).unwrap();
        let written = copy_export(&source, &out, "abc").unwrap();
        assert_eq!(written, out.join("tx-dataset-export-abc"));
        assert_eq!(fs::read(written.join("markdown/ra-1-v1.md")).unwrap(), b"# RA 1");
        let again = copy_export(&source, &out, "abc").unwrap_err();
        assert_eq!(again.kind(), io::ErrorKind::AlreadyExists);
        fs::remove_dir_all(root).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn refuses_links_inside_an_export() {
        let root = temp("link");
        let source = root.join("src");
        fs::create_dir_all(&source).unwrap();
        std::os::unix::fs::symlink("/etc/hostname", source.join("records.json")).unwrap();
        let out = root.join("out");
        fs::create_dir(&out).unwrap();
        assert_eq!(copy_export(&source, &out, "abc").unwrap_err().kind(), io::ErrorKind::InvalidData);
        fs::remove_dir_all(root).unwrap();
    }
}
