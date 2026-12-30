<p align="center">
  <img src="assets/branding/app-icon.png" alt="ParseKit" width="88" height="88">
</p>

<h1 align="center">ParseKit</h1>

<p align="center">
  Turn PDFs, Office docs, and images into clean Markdown, text, or JSON — right on your Mac.<br>
  Menu bar app · Built-in OCR · Zero cloud
</p>

<p align="center">
  <a href="https://github.com/harshabala/parsekit/releases/latest/download/ParseKit_0.2.14_aarch64.dmg"><strong>Download for Mac (Apple Silicon)</strong></a>
  · <a href="docs/INSTALL.md">Install guide</a>
  · <a href="https://github.com/harshabala/parsekit/releases/latest">Releases</a>
</p>

## See it in action

<table>
  <tr>
    <td width="50%"><img src="assets/screenshots/convert-files.png" alt="ParseKit Convert Files"><br><sub>1. Drop files to convert locally</sub></td>
    <td width="50%"><img src="assets/screenshots/completed-batch.png" alt="ParseKit Completed Batch"><br><sub>2. Review results and token savings</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/preferences.png" alt="ParseKit Preferences"><br><sub>3. Customize language, theme, and shortcuts</sub></td>
    <td width="50%"><img src="assets/screenshots/file-support.png" alt="ParseKit File Support"><br><sub>4. Check installed converters and OCR</sub></td>
  </tr>
</table>

### Step-by-step: how it looks and feels

1. **Convert Files** — Click the menu-bar icon to open the compact `360×520` popover. Pick an output folder, choose `TXT`, `MD`, or `JSON` (with automatic OCR for scans), drop files or folders, and click **Convert Files**.
2. **Processing & Results** — Track live progress in the popover or the `280×120` floating HUD. When finished, switch between **This batch** and **All time** in the Scoreboard to see real token savings and your local 48-day activity heatmap, then **Open Output** or **Copy Last File**.
3. **Preferences** — Switch between `English`, `中文`, and `Español`, choose `Light`, `Dark`, or `System` appearance, toggle **Launch at Login**, **Auto-convert on Copy**, and the **Floating Progress HUD**, or set your global shortcut (`⌃⇧M`).
4. **File Support** — See which converters are ready (`PDF` and `Tesseract OCR` are built in; `LibreOffice` and `ImageMagick` are optional with one-click copyable install commands), adjust OCR language and threads, and jump to **About ParseKit**.

## Why ParseKit

Drop any file or folder into the menu bar. ParseKit converts it on your Mac into clean `.md`, `.txt`, or `.json`—ready for Claude, ChatGPT, Obsidian, or local AI workflows.

- **100% local.** Your files never leave your Mac. No accounts, no uploads, no tracking.
- **Built-in PDF & OCR.** PDFs work out of the box, including scanned pages via Tesseract OCR.
- **Broad format support.** Handles Word, PowerPoint, and images automatically when LibreOffice or ImageMagick are installed. Check **Settings → File Support** anytime.
- **Fits your workflow.** Use the menu bar drop zone, Finder Quick Actions, a global shortcut (`⌃⇧M`), auto-convert on copy, or the `parsekit` CLI.

## Install

1. Download **[ParseKit_0.2.14_aarch64.dmg](https://github.com/harshabala/parsekit/releases/latest/download/ParseKit_0.2.14_aarch64.dmg)** (macOS 12+, Apple Silicon).
2. Drag **ParseKit** to your **Applications** folder.
3. Open ParseKit and click the icon in your top-right menu bar.

If macOS blocks the first launch (the app is not notarized yet), run this once in Terminal:

```bash
xattr -cr /Applications/ParseKit.app
```

See [docs/INSTALL.md](docs/INSTALL.md) for full details.

## CLI

Use ParseKit in scripts or AI agent workflows:

```bash
parsekit convert report.pdf --out ./out/report.md
```

## Built with

ParseKit is a native macOS app built with [Tauri](https://tauri.app), [Rust](https://www.rust-lang.org), [Svelte](https://svelte.dev), and [LiteParse](https://github.com/run-llama/liteparse). It only connects to the internet if you check for updates or download an OCR language pack.

Local token counts use `cl100k_base` (`max(0, baseline − output)`); the approximate long ChatGPT message is 800 tokens. Published benchmark fixtures show 0.0% reduction — see [docs/benchmark-results.md](docs/benchmark-results.md).

## Develop

```bash
git clone https://github.com/harshabala/parsekit.git
cd parsekit
npm install
npm run build:sidecar
npm run tauri dev
```

## Credits

Created by [Harsha Balakrishnan](https://github.com/harshabala).
Licensed under [Apache-2.0](LICENSE).
