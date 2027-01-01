#!/usr/bin/env bash
# Copy libpdfium.dylib next to ParseKit binaries so LiteParse can load it at runtime.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-$ROOT/src-tauri/binaries}"

# Prefer target/{release,debug}/deps, then fall back to any build/liteparse-pdfium-sys out dir
# (GitHub macOS runners and target-triple builds can place the dylib under nested target paths).
for profile in release debug; do
  CANDIDATE="$ROOT/src-tauri/target/$profile/deps/libpdfium.dylib"
  if [[ -f "$CANDIDATE" ]]; then
    SRC="$CANDIDATE"
    break
  fi
done

if [[ -z "${SRC:-}" && -d "$ROOT/src-tauri/target" ]]; then
  FOUND=$(find "$ROOT/src-tauri/target" -name "libpdfium.dylib" -type f 2>/dev/null | head -n 1 || true)
  if [[ -n "$FOUND" ]]; then
    SRC="$FOUND"
  fi
fi

if [[ -z "${SRC:-}" && -f "$DEST/libpdfium.dylib" ]]; then
  echo "libpdfium.dylib already present at $DEST/libpdfium.dylib"
  exit 0
fi

if [[ -z "${SRC:-}" ]]; then
  echo "error: libpdfium.dylib not found under src-tauri/target" >&2
  echo "hint: run npm run build:sidecar first (liteparse-pdfium-sys copies the dylib on compile)" >&2
  exit 1
fi

mkdir -p "$DEST"
cp "$SRC" "$DEST/libpdfium.dylib"
chmod 644 "$DEST/libpdfium.dylib"
echo "Bundled libpdfium.dylib → $DEST/libpdfium.dylib (from $SRC)"