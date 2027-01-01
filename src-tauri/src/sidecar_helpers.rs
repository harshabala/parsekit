//! Shared sidecar logic for ParseKit (used by the parsekit-sidecar binary).

use crate::token_count::{self, TokenSavings};
use liteparse::{LiteParseConfig, OutputFormat, ParseResult, ParsedPage, TextItem};
use serde::Serialize;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;

/// Extensions that always export as JSON (spreadsheets / tabular).
pub const SPREADSHEET_EXTENSIONS: &[&str] = &["xls", "xlsx", "xlsm", "ods", "csv", "tsv"];

pub fn is_spreadsheet_ext(ext: &str) -> bool {
    SPREADSHEET_EXTENSIONS
        .iter()
        .any(|candidate| candidate.eq_ignore_ascii_case(ext))
}

pub fn validate_output_format(format: &str) -> Result<(), String> {
    match format {
        "md" | "json" | "txt" => Ok(()),
        _ => Err(format!(
            "Invalid format \"{format}\". Expected md, json, or txt."
        )),
    }
}

pub fn build_liteparse_config(
    ocr_enabled: bool,
    ocr_language: String,
    num_workers: usize,
) -> LiteParseConfig {
    let mut config = LiteParseConfig::default();
    config.ocr_enabled = ocr_enabled;
    config.ocr_language = ocr_language;
    config.quiet = true;
    // Page-level parallelism WITHIN a single file. Files themselves are parsed
    // one at a time by the sidecar (the engine is not safe to run as multiple
    // concurrent instances), so this is the only place worker count applies.
    config.num_workers = num_workers.max(1);
    config.output_format = OutputFormat::Json;
    config
}

pub fn output_paths(file_path: &Path, out_dir: &Path, format: &str) -> (PathBuf, String, bool) {
    let ext = file_path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("");
    let base_name = file_path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("document")
        .to_string();
    let is_spreadsheet = is_spreadsheet_ext(ext);
    let out_ext = if is_spreadsheet || format == "json" {
        "json"
    } else if format == "txt" {
        "txt"
    } else {
        "md"
    };
    let out_path = out_dir.join(format!("{base_name}.{out_ext}"));
    (out_path, base_name, is_spreadsheet)
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsonTextItem {
    text: String,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    #[serde(skip_serializing_if = "Option::is_none")]
    font_name: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    font_size: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    confidence: Option<f32>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsonParsedPage {
    page_num: usize,
    width: f32,
    height: f32,
    text: String,
    text_items: Vec<JsonTextItem>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsonParseResult {
    pages: Vec<JsonParsedPage>,
    text: String,
}

fn to_json_result(result: &ParseResult) -> JsonParseResult {
    fn map_item(item: &TextItem) -> JsonTextItem {
        JsonTextItem {
            text: item.text.clone(),
            x: item.x,
            y: item.y,
            width: item.width,
            height: item.height,
            font_name: item.font_name.clone(),
            font_size: item.font_size,
            confidence: item.confidence,
        }
    }
    fn map_page(page: &ParsedPage) -> JsonParsedPage {
        JsonParsedPage {
            page_num: page.page_number,
            width: page.page_width,
            height: page.page_height,
            text: page.text.clone(),
            text_items: page.text_items.iter().map(map_item).collect(),
        }
    }
    JsonParseResult {
        pages: result.pages.iter().map(map_page).collect(),
        text: result.text.clone(),
    }
}

/// Fast naive PDF baseline: `pdftotext` text layer only (no OCR, no layout engine).
pub fn extract_pdf_baseline_text(path: &Path) -> String {
    try_pdftotext(path).unwrap_or_default()
}

fn try_pdftotext(path: &Path) -> Option<String> {
    let path_str = path.to_string_lossy();
    let output = Command::new("pdftotext")
        .args(["-layout", "--", path_str.as_ref(), "-"])
        .output()
        .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8(output.stdout).ok()
}

/// Compute per-file token savings from parse output and emit-ready JSON fields.
pub fn compute_token_savings(
    source_path: &Path,
    output_content: &str,
    parse_result: &ParseResult,
) -> TokenSavings {
    let baseline_text = if token_count::file_type_from_path(source_path) == "pdf" {
        extract_pdf_baseline_text(source_path)
    } else {
        String::new()
    };
    token_count::compute_token_savings(source_path, output_content, parse_result, &baseline_text)
}

pub fn token_savings_event(file_name: &str, savings: &TokenSavings) -> Value {
    json!({
        "type": "token_savings",
        "file": file_name,
        "tokens_saved": savings.tokens_saved,
        "baseline_tokens": savings.baseline_tokens,
        "output_tokens": savings.output_tokens,
        "pages_unlocked": savings.pages_unlocked,
        "documents_unlocked": savings.documents_unlocked,
        "file_type": savings.file_type,
    })
}

pub fn host_triple() -> String {
    match std::env::consts::OS {
        "macos" => format!("{}-apple-darwin", std::env::consts::ARCH),
        "linux" => format!("{}-unknown-linux-gnu", std::env::consts::ARCH),
        "windows" => format!("{}-pc-windows-msvc", std::env::consts::ARCH),
        other => format!("{}-{other}", std::env::consts::ARCH),
    }
}

/// Locate the `parsekit-sidecar` binary (env override, sibling of the exe, then repo binaries).
pub fn resolve_sidecar() -> Result<PathBuf, String> {
    if let Ok(path) = std::env::var("PARSEKIT_SIDECAR") {
        let candidate = PathBuf::from(&path);
        if candidate.is_file() {
            return Ok(candidate);
        }
        return Err(format!("PARSEKIT_SIDECAR not found: {path}"));
    }

    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let sibling = dir.join("parsekit-sidecar");
            if sibling.is_file() {
                return Ok(sibling);
            }
        }
    }

    if let Ok(exe) = std::env::current_exe() {
        let mut dir = exe.parent().map(Path::to_path_buf);
        let triple = host_triple();
        for _ in 0..8 {
            let Some(current) = dir else { break };
            let bundled = current
                .join("src-tauri/binaries")
                .join(format!("parsekit-sidecar-{triple}"));
            if bundled.is_file() {
                return Ok(bundled);
            }
            let plain = current.join("src-tauri/binaries/parsekit-sidecar");
            if plain.is_file() {
                return Ok(plain);
            }
            dir = current.parent().map(Path::to_path_buf);
        }
    }

    Err(
        "parsekit-sidecar not found. Build with: npm run build:sidecar (or set PARSEKIT_SIDECAR)"
            .to_string(),
    )
}

/// Decode common HTML entities that some PDF engines leak into extracted text.
pub fn decode_html_entities(input: &str) -> String {
    if !input.contains('&') {
        return input.to_string();
    }
    input
        .replace("&apos;", "'")
        .replace("&#39;", "'")
        .replace("&#x27;", "'")
        .replace("&#X27;", "'")
        .replace("&quot;", "\"")
        .replace("&#34;", "\"")
        .replace("&lt;", "<")
        .replace("&#60;", "<")
        .replace("&gt;", ">")
        .replace("&#62;", ">")
        .replace("&nbsp;", " ")
        .replace("&#160;", " ")
        .replace("&ndash;", "–")
        .replace("&mdash;", "—")
        .replace("&hellip;", "…")
        .replace("&#38;", "&")
        .replace("&amp;", "&")
        .replace("&AMP;", "&")
}

fn is_fence_delimiter(line: &str) -> bool {
    let t = line.trim_start();
    t.starts_with("```") || t.starts_with("~~~")
}

fn is_list_item(line: &str) -> bool {
    let t = line.trim_start();
    if t.starts_with("- ") || t.starts_with("* ") || t.starts_with("+ ") {
        return true;
    }
    let digits = t.bytes().take_while(|b| b.is_ascii_digit()).count();
    if digits > 0 {
        let rest = &t[digits..];
        return rest.starts_with(". ") || rest.starts_with(") ");
    }
    false
}

/// Remove accidental common leading indentation (e.g. 4 spaces on normal prose)
/// so Markdown renderers don't treat body text and headings as code blocks,
/// while preserving fenced code blocks and nested list indentation.
pub fn dedent_markdown_page(input: &str) -> String {
    let min_indent = input
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(|line| line.bytes().take_while(|b| *b == b' ').count())
        .min()
        .unwrap_or(0);

    let mut in_fence = false;
    let out: Vec<String> = input
        .lines()
        .map(|line| {
            let trimmed = line.trim_end();
            if trimmed.is_empty() {
                return String::new();
            }
            let stripped = if min_indent > 0 && trimmed.len() >= min_indent {
                &trimmed[min_indent..]
            } else {
                trimmed
            };
            if is_fence_delimiter(stripped) {
                in_fence = !in_fence;
                return stripped.to_string();
            }
            if in_fence {
                return stripped.to_string();
            }
            // Collapse stray 4+ leading spaces on non-list lines that would
            // render as indented <pre><code> blocks in CommonMark.
            let leading = stripped.bytes().take_while(|b| *b == b' ').count();
            if leading >= 4 && !is_list_item(stripped) {
                stripped.trim_start().to_string()
            } else {
                stripped.to_string()
            }
        })
        .collect();

    out.join("\n").trim().to_string()
}

/// Normalize page numbers inside running headers/footers so lines like
/// `Report · Page 1 of 5` and `Report · Page 2 of 5` match for deduplication.
fn normalize_running_line(line: &str) -> String {
    let trimmed = line.trim();
    let mut out = String::with_capacity(trimmed.len());
    let mut in_digits = false;
    for ch in trimmed.chars() {
        if ch.is_ascii_digit() {
            if !in_digits {
                out.push('#');
                in_digits = true;
            }
        } else {
            in_digits = false;
            out.push(ch);
        }
    }
    out
}

fn is_candidate_running_line(norm: &str) -> bool {
    norm.chars().filter(|c| c.is_alphanumeric()).count() >= 3
}

/// Drop running headers/footers that repeat verbatim (after digit normalization)
/// on the first or last non-empty line of at least 3 pages.
/// Header and footer counts are tracked separately, and at most 1 line is
/// stripped per edge per page so structural separators (`----`) stay intact.
pub fn strip_repeated_headers_footers(pages: Vec<String>) -> Vec<String> {
    if pages.len() < 3 {
        return pages;
    }
    use std::collections::HashMap;
    let mut header_counts: HashMap<String, usize> = HashMap::new();
    let mut footer_counts: HashMap<String, usize> = HashMap::new();
    for page in &pages {
        let non_empty: Vec<&str> = page.lines().filter(|l| !l.trim().is_empty()).collect();
        if let Some(first) = non_empty.first() {
            *header_counts.entry(normalize_running_line(first)).or_insert(0) += 1;
        }
        if non_empty.len() > 1 {
            if let Some(last) = non_empty.last() {
                *footer_counts.entry(normalize_running_line(last)).or_insert(0) += 1;
            }
        }
    }
    pages
        .into_iter()
        .map(|page| {
            let mut lines: Vec<&str> = page.lines().collect();
            if let Some(first) = lines.iter().position(|l| !l.trim().is_empty()) {
                let norm = normalize_running_line(lines[first]);
                if is_candidate_running_line(&norm)
                    && header_counts.get(&norm).copied().unwrap_or(0) >= 3
                {
                    lines.remove(first);
                }
            }
            if let Some(last) = lines.iter().rposition(|l| !l.trim().is_empty()) {
                let norm = normalize_running_line(lines[last]);
                if is_candidate_running_line(&norm)
                    && footer_counts.get(&norm).copied().unwrap_or(0) >= 3
                {
                    lines.remove(last);
                }
            }
            lines.join("\n").trim().to_string()
        })
        .collect()
}

pub fn format_output(result: &ParseResult, base_name: &str, format: &str, is_spreadsheet: bool) -> String {
    if is_spreadsheet || format == "json" {
        let json_result = to_json_result(result);
        return serde_json::to_string_pretty(&json_result).unwrap_or_else(|e| {
            json!({ "error": e.to_string() }).to_string()
        });
    }
    if format == "txt" {
        if result.pages.is_empty() {
            return decode_html_entities(&result.text);
        }
        return result
            .pages
            .iter()
            .map(|p| decode_html_entities(&p.text))
            .collect::<Vec<_>>()
            .join("\n\n---\n\n");
    }
    // Markdown: decode HTML entities, dedent accidental 4-space prose blocks,
    // and strip repeated running page headers/footers.
    if result.pages.is_empty() {
        let cleaned = dedent_markdown_page(&decode_html_entities(&result.text));
        return format!("# {base_name}\n\n{cleaned}");
    }
    let cleaned_pages: Vec<String> = result
        .pages
        .iter()
        .map(|p| dedent_markdown_page(&decode_html_entities(&p.text)))
        .collect();
    let deduped = strip_repeated_headers_footers(cleaned_pages);
    let pages: Vec<String> = deduped
        .into_iter()
        .enumerate()
        .map(|(i, body)| format!("## Page {}\n\n{body}", i + 1))
        .collect();
    format!("# {base_name}\n\n{}", pages.join("\n\n---\n\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spreadsheet_extensions_force_json_output() {
        for ext in ["xls", "xlsx", "xlsm", "ods", "csv", "tsv"] {
            assert!(is_spreadsheet_ext(ext), "{ext}");
            let (path, _, is_ss) =
                output_paths(Path::new(&format!("report.{ext}")), Path::new("/out"), "md");
            assert!(is_ss);
            assert_eq!(path.extension().and_then(|e| e.to_str()), Some("json"));
        }
    }

    #[test]
    fn non_spreadsheet_respects_format() {
        let (path, _, is_ss) = output_paths(Path::new("doc.pdf"), Path::new("/out"), "txt");
        assert!(!is_ss);
        assert_eq!(path.extension().and_then(|e| e.to_str()), Some("txt"));
    }

    #[test]
    fn validate_format_rejects_unknown() {
        assert!(validate_output_format("md").is_ok());
        assert!(validate_output_format("bogus").is_err());
    }

    #[test]
    fn liteparse_config_uses_explicit_worker_count() {
        let cfg = build_liteparse_config(true, "eng".to_string(), 4);
        assert_eq!(cfg.num_workers, 4);
        let cfg_zero = build_liteparse_config(true, "eng".to_string(), 0);
        assert_eq!(cfg_zero.num_workers, 1, "worker count is clamped to >= 1");
    }

    #[test]
    fn host_triple_matches_current_os() {
        let triple = host_triple();
        #[cfg(target_os = "macos")]
        assert!(triple.ends_with("-apple-darwin"), "{triple}");
        #[cfg(target_os = "linux")]
        assert!(triple.contains("linux"), "{triple}");
        #[cfg(target_os = "windows")]
        assert!(triple.contains("windows"), "{triple}");
    }

    #[test]
    fn resolve_sidecar_prefers_env_then_errors_if_missing() {
        let prev = std::env::var("PARSEKIT_SIDECAR").ok();
        std::env::set_var("PARSEKIT_SIDECAR", "/no/such/parsekit-sidecar-characterization");
        let err = resolve_sidecar().unwrap_err();
        assert!(err.contains("PARSEKIT_SIDECAR not found"), "{err}");
        match prev {
            Some(v) => std::env::set_var("PARSEKIT_SIDECAR", v),
            None => std::env::remove_var("PARSEKIT_SIDECAR"),
        }
    }

    #[test]
    fn decode_html_entities_cleans_common_leaks() {
        assert_eq!(
            decode_html_entities("doesn&apos;t show &quot;AI&quot; &amp; fluid &lt;ok&gt;"),
            "doesn't show \"AI\" & fluid <ok>"
        );
    }

    #[test]
    fn dedent_markdown_page_strips_accidental_four_space_blocks() {
        let raw = "    Heading\n\n    Normal paragraph text\n        Indented line";
        assert_eq!(
            dedent_markdown_page(raw),
            "Heading\n\nNormal paragraph text\nIndented line"
        );
    }

    #[test]
    fn strip_repeated_headers_footers_drops_running_lines() {
        let pages = vec![
            "Body one\n\nReport · Confidential   1 / 3".to_string(),
            "Body two\n\nReport · Confidential   2 / 3".to_string(),
            "Body three\n\nReport · Confidential   3 / 3".to_string(),
        ];
        assert_eq!(
            strip_repeated_headers_footers(pages),
            vec!["Body one", "Body two", "Body three"]
        );
    }
}