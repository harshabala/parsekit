//! ParseKit sidecar: JSON-lines stdin/stdout protocol for batch document parsing.
//! Uses LiteParse v2 (Rust core) — same contract as the legacy Node sidecar.

use liteparse::LiteParse;
use parsekit_lib::sidecar_helpers::{
    build_liteparse_config, compute_token_savings, format_output, output_paths,
    token_savings_event, validate_output_format,
};
use serde::Deserialize;
use serde_json::json;
use std::collections::HashSet;
use std::io::{self, BufRead, Write};
use std::path::PathBuf;
use std::time::Duration;

/// Per-file ceiling so a hung OCR/PDF cannot block the whole batch indefinitely.
const FILE_PARSE_TIMEOUT: Duration = Duration::from_secs(300);

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct SidecarConfig {
    files: Vec<String>,
    output_dir: String,
    format: String,
    #[serde(default = "default_ocr_enabled")]
    ocr_enabled: bool,
    #[serde(default = "default_ocr_language")]
    ocr_language: String,
    #[serde(default = "default_workers")]
    workers: usize,
}

fn default_ocr_enabled() -> bool {
    true
}

fn default_ocr_language() -> String {
    "eng".to_string()
}

fn default_workers() -> usize {
    4
}

fn emit(value: serde_json::Value) {
    let mut stdout = io::stdout().lock();
    let _ = writeln!(stdout, "{}", value);
    // Pipe stdout is block-buffered; flush so the UI receives each line before exit.
    let _ = stdout.flush();
}

fn disambiguate_output_path(path: PathBuf, used: &mut HashSet<PathBuf>) -> PathBuf {
    if used.insert(path.clone()) {
        return path;
    }
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("output")
        .to_string();
    let ext = path
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| format!(".{s}"))
        .unwrap_or_default();
    let parent = path.parent().map(PathBuf::from).unwrap_or_default();
    for idx in 2..=10_000 {
        let candidate = parent.join(format!("{stem}-{idx}{ext}"));
        if used.insert(candidate.clone()) {
            return candidate;
        }
    }
    path
}

async fn process_file(
    file_path: String,
    out_path: PathBuf,
    base_name: String,
    is_spreadsheet: bool,
    format: String,
    lp_config: liteparse::LiteParseConfig,
) -> &'static str {
    let path = PathBuf::from(&file_path);
    let file_name = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or(&file_path)
        .to_string();

    if let Ok(sym_meta) = tokio::fs::symlink_metadata(&out_path).await {
        if sym_meta.file_type().is_symlink() {
            emit(json!({
                "type": "progress",
                "file": file_name,
                "sourcePath": file_path,
                "status": "error",
                "error": "Refusing to write through an existing symlink",
            }));
            return "error";
        }
        if sym_meta.len() > 0 {
            emit(json!({
                "type": "progress",
                "file": file_name,
                "sourcePath": file_path,
                "status": "skipped",
                "path": out_path.to_string_lossy(),
            }));
            return "skipped";
        }
    }

    emit(json!({
        "type": "progress",
        "file": file_name,
        "sourcePath": file_path,
        "status": "parsing",
    }));

    let parser = LiteParse::new(lp_config);
    let parse_fut = parser.parse(&file_path);
    match tokio::time::timeout(FILE_PARSE_TIMEOUT, parse_fut).await {
        Ok(Ok(result)) => {
            let path_for_work = path.clone();
            let format_for_work = format.clone();
            let base_for_work = base_name.clone();
            let work = tokio::task::spawn_blocking(move || {
                let content =
                    format_output(&result, &base_for_work, &format_for_work, is_spreadsheet);
                let savings = compute_token_savings(&path_for_work, &content, &result);
                (content, savings)
            })
            .await;
            let (content, savings) = match work {
                Ok(pair) => pair,
                Err(e) => {
                    emit(json!({
                        "type": "progress",
                        "file": file_name,
                        "sourcePath": file_path,
                        "status": "error",
                        "error": format!("Post-process failed: {e}"),
                    }));
                    return "error";
                }
            };
            if let Err(e) = tokio::fs::write(&out_path, &content).await {
                emit(json!({
                    "type": "progress",
                    "file": file_name,
                    "sourcePath": file_path,
                    "status": "error",
                    "error": e.to_string(),
                }));
                return "error";
            }
            emit(json!({
                "type": "progress",
                "file": file_name,
                "sourcePath": file_path,
                "status": "completed",
                "path": out_path.to_string_lossy(),
            }));
            emit(token_savings_event(&file_name, &savings));
            "completed"
        }
        Ok(Err(e)) => {
            emit(json!({
                "type": "progress",
                "file": file_name,
                "sourcePath": file_path,
                "status": "error",
                "error": e.to_string(),
            }));
            "error"
        }
        Err(_) => {
            emit(json!({
                "type": "progress",
                "file": file_name,
                "sourcePath": file_path,
                "status": "error",
                "error": format!(
                    "Timed out after {} seconds",
                    FILE_PARSE_TIMEOUT.as_secs()
                ),
            }));
            "error"
        }
    }
}

async fn run(config: SidecarConfig) -> Result<(), String> {
    validate_output_format(&config.format)?;

    let out_dir = PathBuf::from(&config.output_dir);
    tokio::fs::create_dir_all(&out_dir)
        .await
        .map_err(|e| e.to_string())?;

    // The native parse engine (pdfium + OCR) is NOT safe to run as multiple
    // concurrent `LiteParse` instances in one process: parallel `.parse()`
    // calls race and crash the whole sidecar (SIGSEGV/SIGABRT) before any file
    // finishes. Parse files strictly one at a time; `config.workers` controls
    // intra-file page parallelism only (see `build_liteparse_config`).
    let intra_file_workers = config.workers.max(1);
    let format = config.format.clone();
    let ocr_enabled = config.ocr_enabled;
    let ocr_language = config.ocr_language.clone();

    emit(json!({
        "type": "start",
        "total": config.files.len(),
    }));

    let mut parsed = 0usize;
    let mut skipped = 0usize;
    let mut errors = 0usize;
    let mut used_outputs: HashSet<PathBuf> = HashSet::new();

    for file_path in config.files {
        let lp_config =
            build_liteparse_config(ocr_enabled, ocr_language.clone(), intra_file_workers);
        let (raw_out_path, base_name, is_spreadsheet) =
            output_paths(&PathBuf::from(&file_path), &out_dir, &format);
        let out_path = disambiguate_output_path(raw_out_path, &mut used_outputs);
        match process_file(
            file_path,
            out_path,
            base_name,
            is_spreadsheet,
            format.clone(),
            lp_config,
        )
        .await
        {
            "skipped" => skipped += 1,
            "completed" => parsed += 1,
            _ => errors += 1,
        }
    }

    emit(json!({
        "type": "done",
        "parsed": parsed,
        "skipped": skipped,
        "errors": errors,
    }));
    Ok(())
}

/// LiteParse loads pdfium at runtime via `libpdfium.dylib`. Release builds bake the
/// compile-machine cache path into the binary, so we point `PDFIUM_LIB_PATH` at the
/// directory that contains the bundled dylib (next to this executable).
fn ensure_pdfium_lib_path() {
    if std::env::var_os("PDFIUM_LIB_PATH").is_some() {
        return;
    }
    let Ok(exe) = std::env::current_exe() else {
        return;
    };
    let Some(dir) = exe.parent() else {
        return;
    };
    if dir.join("libpdfium.dylib").is_file() {
        // SAFETY: called before any threads spawn; only sets process env for dlopen.
        unsafe { std::env::set_var("PDFIUM_LIB_PATH", dir) };
    }
}

fn main() {
    // Must execute before Tokio spawns worker threads so set_var is race-free.
    ensure_pdfium_lib_path();

    let runtime = match tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
    {
        Ok(rt) => rt,
        Err(e) => {
            emit(json!({ "type": "error", "message": format!("Runtime init failed: {e}") }));
            std::process::exit(1);
        }
    };

    runtime.block_on(async_main());
}

async fn async_main() {

    let stdin = io::stdin();
    let mut lines = stdin.lock().lines();
    let line = match lines.next() {
        Some(Ok(l)) => l,
        Some(Err(e)) => {
            emit(json!({ "type": "error", "message": e.to_string() }));
            std::process::exit(1);
        }
        None => {
            emit(json!({ "type": "error", "message": "No input on stdin" }));
            std::process::exit(1);
        }
    };

    let config: SidecarConfig = match serde_json::from_str(&line) {
        Ok(c) => c,
        Err(e) => {
            emit(json!({ "type": "error", "message": format!("Invalid JSON input: {e}") }));
            std::process::exit(1);
        }
    };

    if let Err(e) = run(config).await {
        emit(json!({ "type": "error", "message": e }));
        std::process::exit(1);
    }
}