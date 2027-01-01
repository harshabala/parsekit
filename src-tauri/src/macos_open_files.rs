//! macOS: queue file paths from Finder Quick Actions / second-instance launches.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::Duration;
use tauri::{AppHandle, Emitter};

#[derive(Debug, Clone, Serialize, Deserialize)]
struct OpenQueueFile {
    paths: Vec<String>,
    /// When true, emit `background-parse` instead of opening the popover.
    #[serde(default)]
    background: bool,
}

fn queue_path() -> Result<PathBuf, String> {
    Ok(crate::app_support_dir()?.join("open-queue.json"))
}

fn ensure_support_dir() -> Result<PathBuf, String> {
    let path = queue_path()?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    Ok(path)
}

/// Append paths for the running instance (called from a duplicate process before exit).
pub fn enqueue_paths(paths: Vec<String>) -> Result<(), String> {
    let supported: Vec<String> = paths
        .into_iter()
        .filter(|p| !p.is_empty() && !p.starts_with('-'))
        .collect();
    if supported.is_empty() {
        return Ok(());
    }

    let path = ensure_support_dir()?;
    let mut existing = std::fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str::<OpenQueueFile>(&s).ok())
        .unwrap_or(OpenQueueFile {
            paths: Vec::new(),
            background: false,
        });
    existing.paths.extend(supported);

    let json = serde_json::to_string_pretty(&existing).map_err(|e| e.to_string())?;
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp = path.with_file_name(format!("open-queue.{}.{}.tmp", std::process::id(), nanos));
    std::fs::write(&tmp, json).map_err(|e| e.to_string())?;
    if let Err(e) = std::fs::rename(&tmp, &path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(e.to_string());
    }
    Ok(())
}

/// Forward CLI args when a second instance would have started (single-instance guard).
pub fn forward_argv_from_duplicate_instance() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() {
        return;
    }
    if let Err(e) = enqueue_paths(args) {
        eprintln!("ParseKit: failed to queue open files: {e}");
        return;
    }
    // Wake the menu-bar app without passing duplicate argv to a new process.
    let _ = std::process::Command::new("open")
        .args(["-ga", "ParseKit"])
        .status();
}

fn drain_queue() -> Option<OpenQueueFile> {
    let path = queue_path().ok()?;
    if !path.exists() {
        return None;
    }
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let claimed = path.with_file_name(format!("open-queue.{}.{}.drain", std::process::id(), nanos));
    // Atomic rename avoids losing entries written between read and remove.
    if std::fs::rename(&path, &claimed).is_err() {
        return None;
    }
    let raw = std::fs::read_to_string(&claimed).ok();
    let _ = std::fs::remove_file(&claimed);
    let raw = raw?;
    if raw.trim().is_empty() {
        return None;
    }
    serde_json::from_str::<OpenQueueFile>(&raw).ok()
}

pub fn emit_opened_urls(app: &AppHandle, urls: Vec<url::Url>) {
    let paths: Vec<String> = urls
        .into_iter()
        .filter_map(|u| u.to_file_path().ok())
        .filter_map(|p| p.into_os_string().into_string().ok())
        .collect();
    if paths.is_empty() {
        return;
    }
    let _ = app.emit("open-files", paths);
}

static DRAIN_LOCK: Mutex<()> = Mutex::new(());

pub fn start_open_queue_watcher(app: AppHandle) {
    std::thread::spawn(move || {
        loop {
            std::thread::sleep(Duration::from_millis(1500));
            let queue = if let Ok(_guard) = DRAIN_LOCK.lock() {
                drain_queue()
            } else {
                continue;
            };
            let Some(queue) = queue else {
                continue;
            };
            if queue.paths.is_empty() {
                continue;
            }
            if queue.background {
                let _ = app.emit("background-parse", queue.paths);
            } else {
                let _ = app.emit("open-files", queue.paths);
            }
        }
    });
}