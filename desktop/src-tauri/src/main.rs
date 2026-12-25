// Piko escritorio: ventana flotante estilo Clippy + servidor Python hijo.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::Write;
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
    Manager, PhysicalPosition, PhysicalSize,
};

struct Server(Mutex<Option<Child>>);

fn server_alive() -> bool {
    TcpStream::connect_timeout(
        &"127.0.0.1:18765".parse().unwrap(),
        Duration::from_millis(300),
    )
    .is_ok()
}

fn project_candidates() -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(home) = std::env::var("PIKO_HOME") {
        out.push(PathBuf::from(home));
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            out.push(dir.join("tamagochi"));
            out.push(dir.to_path_buf());
        }
    }
    if let Ok(profile) = std::env::var("USERPROFILE") {
        let base = PathBuf::from(profile);
        out.push(base.join("Downloads\\Tamagochi PIKO\\tamagochi-asistente"));
        out.push(base.join("Documents\\tamagochi-asistente"));
        out.push(base.join("tamagochi-asistente"));
    }
    out
}

fn start_python_server() -> Option<Child> {
    if server_alive() {
        return None; // ya corre (p. ej. desde run.bat)
    }
    for dir in project_candidates() {
        let python = dir.join(".venv\\Scripts\\python.exe");
        if !python.exists() {
            continue;
        }
        let mut cmd = Command::new(&python);
        cmd.args([
            "-m", "uvicorn", "app.server:app",
            "--host", "127.0.0.1", "--port", "18765",
        ])
        .current_dir(&dir);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        if let Ok(child) = cmd.spawn() {
            return Some(child);
        }
    }
    None
}

fn pos_file(app: &tauri::AppHandle) -> Option<PathBuf> {
    let dir = app.path().app_config_dir().ok()?;
    let _ = std::fs::create_dir_all(&dir);
    Some(dir.join("window-pos.txt"))
}

fn save_geometry(app: &tauri::AppHandle, pos: PhysicalPosition<i32>,
                 size: PhysicalSize<u32>) {
    if let Some(file) = pos_file(app) {
        let _ = std::fs::write(
            file,
            format!("{} {} {} {}", pos.x, pos.y, size.width, size.height),
        );
    }
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let server = start_python_server();
            app.manage(Server(Mutex::new(server)));

            if let Some(window) = app.get_webview_window("main") {
                // Restaurar posición y tamaño guardados.
                if let Some(file) = pos_file(app.handle()) {
                    if let Ok(text) = std::fs::read_to_string(file) {
                        let n: Vec<i64> = text
                            .split_whitespace()
                            .filter_map(|v| v.parse().ok())
                            .collect();
                        if n.len() == 4 {
                            let _ = window.set_position(PhysicalPosition::new(
                                n[0] as i32, n[1] as i32,
                            ));
                            let _ = window.set_size(PhysicalSize::new(
                                n[2] as u32, n[3] as u32,
                            ));
                        }
                    }
                }
                // Mostrar cuando el servidor responda (máx. ~15 s).
                let handle = app.handle().clone();
                std::thread::spawn(move || {
                    for _ in 0..50 {
                        if server_alive() {
                            break;
                        }
                        std::thread::sleep(Duration::from_millis(300));
                    }
                    if let Some(w) = handle.get_webview_window("main") {
                        let _ = w.eval("location.reload()");
                        let _ = w.show();
                        let _ = w.set_focus();
                    }
                });
            }

            let show = MenuItem::with_id(app, "show", "Mostrar Piko", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Salir", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show, &quit])?;
            TrayIconBuilder::new()
                .menu(&menu)
                .tooltip("Piko")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(w) = app.get_webview_window("main") {
                            let _ = w.show();
                            let _ = w.set_focus();
                        }
                    }
                    "quit" => {
                        if let Some(state) = app.try_state::<Server>() {
                            if let Ok(mut guard) = state.0.lock() {
                                if let Some(mut child) = guard.take() {
                                    let _ = child.kill();
                                }
                            }
                        }
                        app.exit(0);
                    }
                    _ => {}
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            match event {
                tauri::WindowEvent::CloseRequested { api, .. } => {
                    // Cerrar = esconder en bandeja, como Clippy.
                    api.prevent_close();
                    let _ = window.hide();
                }
                tauri::WindowEvent::Moved(pos) => {
                    if let Ok(size) = window.inner_size() {
                        save_geometry(window.app_handle(), *pos, size);
                    }
                }
                tauri::WindowEvent::Resized(size) => {
                    if let Ok(pos) = window.outer_position() {
                        save_geometry(window.app_handle(), pos, *size);
                    }
                }
                _ => {}
            }
        })
        .run(tauri::generate_context!())
        .expect("error al arrancar Piko");
}
