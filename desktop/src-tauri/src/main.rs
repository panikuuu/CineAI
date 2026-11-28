#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod bridge;
use bridge::Bridge;
use serde_json::Value;
use tauri::{Manager, State};

#[tauri::command]
async fn rpc(method: String, params: Value, state: State<'_, Bridge>) -> Result<Value, String> {
    state.call(method, params).await
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            app.manage(Bridge::new(app.path().resource_dir()?));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![rpc])
        .run(tauri::generate_context!())
        .expect("Unable to start CineAI");
}
