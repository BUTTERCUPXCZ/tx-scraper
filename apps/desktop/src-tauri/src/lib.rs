mod backend;
mod exports;
mod source_link;

use backend::{Backend, Status};
use tauri::{Manager, RunEvent, State};

/// The UI asks for this at startup; the token lives only in this process and the webview's memory.
#[tauri::command]
fn backend_status(backend: State<'_, Backend>) -> Status {
    backend.status()
}

/// On Linux the folder moves when XDG_DATA_HOME is set (as the offline demo does); compare with ~/.local/share.
fn is_default_data_dir(app: &tauri::App, data_dir: &std::path::Path) -> bool {
    if !cfg!(target_os = "linux") {
        return true;
    }
    let identifier = &app.config().identifier;
    app.path().home_dir().map(|home| home.join(".local/share").join(identifier) == data_dir).unwrap_or(false)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // Used from Rust only (save_export); the webview gets no dialog permission.
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let data_dir = app.path().app_data_dir()?;
            app.manage(Backend::start(&data_dir, is_default_data_dir(app, &data_dir)));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![backend_status, exports::save_export, source_link::open_source])
        .build(tauri::generate_context!())
        .expect("error while building the application")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Backend>().stop();
            }
        });
}
