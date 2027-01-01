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

# Newer Cargo build layouts have no target/<profile>/deps at build-script time, so the copy
# never happens on a clean build. liteparse-pdfium-sys keeps its download in this cache.
if [[ -z "${SRC:-}" ]]; then
  CACHE="${XDG_CACHE_HOME:-$HOME/Library/Caches}/pdfium-rs"
  FOUND=$(find "$CACHE" -path "*/pdfium-mac-arm64/lib/libpdfium.dylib" -type f 2>/dev/null | sort -V | tail -n 1 || true)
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
TARGET_FILE="$DEST/libpdfium.dylib"
if [[ "$SRC" -ef "$TARGET_FILE" ]]; then
  echo "libpdfium.dylib already in place at $TARGET_FILE"
  exit 0
fi
TMP_FILE="$DEST/.libpdfium.dylib.$$.tmp"
cp "$SRC" "$TMP_FILE"
chmod 644 "$TMP_FILE"
mv -f "$TMP_FILE" "$TARGET_FILE"
echo "Bundled libpdfium.dylib → $TARGET_FILE (from $SRC)"