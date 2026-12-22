//! Desktop shell for Penguin Link. The UI is the Svelte app; Penguin Core
//! (Python, bundled as a sidecar program) runs on this laptop for the
//! practice drone and for a flight controller on USB. For a Penguin on
//! Wi-Fi, the app talks to the Core running on the drone's own Pi instead.

mod wifi;

use std::sync::Mutex;
use tauri::{Manager, RunEvent, State};
use tauri_plugin_shell::{process::CommandChild, ShellExt};

#[derive(Default)]
struct LocalCore(Mutex<Option<CommandChild>>);

fn kill(core: &LocalCore) {
    if let Some(child) = core.0.lock().unwrap().take() {
        let _ = child.kill();
    }
}

/// Is this a serial port name we accept (COM3, /dev/ttyACM0)?
fn valid_port(p: &str) -> bool {
    let com = p.len() > 3
        && p[..3].eq_ignore_ascii_case("com")
        && p[3..].chars().all(|c| c.is_ascii_digit());
    let dev = p.starts_with("/dev/tty") && p[8..].chars().all(|c| c.is_ascii_alphanumeric());
    com || dev
}

/// Start Penguin Core on this laptop.
/// `target` is "none" (Core waits for the app to pick a drone: the usual
/// way since F2, and a running Core is kept), "auto", "practice" or a USB
/// serial port such as "COM5" (these two restart Core).
#[tauri::command]
fn start_core(app: tauri::AppHandle, core: State<'_, LocalCore>, target: String) -> Result<(), String> {
    let keep = target == "none" || target == "auto";
    if keep && core.0.lock().unwrap().is_some() {
        return Ok(());
    }
    let args: Vec<String> = if keep {
        vec!["--connect".into(), target.clone()]
    } else if target == "practice" {
        vec!["--connect".into(), "practice".into()]
    } else if valid_port(&target) {
        vec!["--connect".into(), target.clone(), "--baud".into(), "115200".into()]
    } else {
        return Err(format!("'{target}' is not a USB port name like COM3"));
    };
    kill(&core);
    let (mut events, child) = app
        .shell()
        .sidecar("penguin-core")
        .map_err(|e| e.to_string())?
        .args(args)
        .spawn()
        .map_err(|e| e.to_string())?;
    // Drain Core's output so its pipe never fills up.
    tauri::async_runtime::spawn(async move { while events.recv().await.is_some() {} });
    *core.0.lock().unwrap() = Some(child);
    Ok(())
}

#[tauri::command]
fn stop_core(core: State<'_, LocalCore>) {
    kill(&core);
}

fn network_json(n: &wifi::Network) -> serde_json::Value {
    serde_json::json!({ "ssid": n.ssid, "signal": n.signal, "secure": n.secure })
}

/// The Wi-Fi this laptop is on, and the networks it can see.
#[tauri::command]
async fn wifi_scan() -> Result<serde_json::Value, String> {
    let (current, list) = tauri::async_runtime::spawn_blocking(wifi::scan).await.map_err(|e| e.to_string())??;
    Ok(serde_json::json!({ "current": current, "networks": list.iter().map(network_json).collect::<Vec<_>>() }))
}

/// Join a Wi-Fi network (the drone's hotspot, or back to the school's).
#[tauri::command]
async fn wifi_join(ssid: String, password: String) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || wifi::join(&ssid, &password)).await.map_err(|e| e.to_string())?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(LocalCore::default())
        .invoke_handler(tauri::generate_handler![start_core, stop_core, wifi_scan, wifi_join])
        .build(tauri::generate_context!())
        .expect("error while building Penguin Link");
    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            kill(&handle.state::<LocalCore>());
        }
    });
}

#[cfg(test)]
mod tests {
    use super::valid_port;
    #[test]
    fn ports() {
        assert!(valid_port("COM3"));
        assert!(valid_port("com12"));
        assert!(valid_port("/dev/ttyACM0"));
        assert!(!valid_port("COM"));
        assert!(!valid_port("COM3 --host 0.0.0.0"));
        assert!(!valid_port("practice2"));
    }
}
