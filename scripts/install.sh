#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEFAULT_PLUGINS_DIR="${HOME}/.gemini/config/plugins"
TARGET_DIR="${DEFAULT_PLUGINS_DIR}/gemini-starlight-theme"
BACKUP_ROOT="${TMPDIR:-/tmp}/gemini-starlight-theme-backups"
VALIDATE_ONLY=0
NO_BACKUP=0
TARGET_OVERRIDDEN=0

usage() {
  cat <<'EOF'
Usage: install.sh [--validate-only] [--no-backup] [--target <dir>]

Options:
  --validate-only  Validate plugin structure and JSON files without copying.
  --no-backup      Skip backing up an existing installation before replacing.
  --target <dir>   Custom destination directory (default: ~/.gemini/config/plugins/gemini-starlight-theme).
  -h, --help       Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --validate-only)
      VALIDATE_ONLY=1
      shift
      ;;
    --no-backup)
      NO_BACKUP=1
      shift
      ;;
    --target)
      if [[ $# -lt 2 ]]; then
        echo "Error: --target requires a directory argument" >&2
        exit 1
      fi
      TARGET_DIR="$2"
      TARGET_OVERRIDDEN=1
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

echo "=== Validating plugin in ${SOURCE_DIR} ==="

if [[ ! -f "${SOURCE_DIR}/plugin.json" ]]; then
  echo "Error: missing plugin.json at ${SOURCE_DIR}/plugin.json" >&2
  exit 1
fi

if [[ ! -d "${SOURCE_DIR}/themes" ]]; then
  echo "Error: missing themes directory at ${SOURCE_DIR}/themes" >&2
  exit 1
fi

if [[ ! -d "${SOURCE_DIR}/assets" ]]; then
  echo "Error: missing assets directory at ${SOURCE_DIR}/assets" >&2
  exit 1
fi

shopt -s nullglob
THEME_FILES=("${SOURCE_DIR}"/themes/*.json)
shopt -u nullglob

if [[ ${#THEME_FILES[@]} -eq 0 ]]; then
  echo "Error: no theme JSON files found in ${SOURCE_DIR}/themes" >&2
  exit 1
fi

echo "  [PASS] plugin.json found"
echo "  [PASS] ${#THEME_FILES[@]} theme file(s) found"
echo "  [PASS] assets directory found"

if command -v python3 >/dev/null 2>&1; then
  python3 - "$SOURCE_DIR" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
manifest = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
if not str(manifest.get("name", "")).strip():
    raise SystemExit("Error: plugin.json missing required 'name' field")

logo = manifest.get("logo")
if logo:
    logo_path = (root / logo).resolve()
    if root.resolve() not in logo_path.parents or not logo_path.is_file():
        raise SystemExit(f"Error: invalid or missing logo path: {logo}")

for tf in sorted((root / "themes").glob("*.json")):
    data = json.loads(tf.read_text(encoding="utf-8"))
    for slot, cfg in data.get("wallpapers", {}).items():
        src = cfg.get("src", "")
        wp_path = (root / src).resolve()
        if root.resolve() not in wp_path.parents or not wp_path.is_file():
            raise SystemExit(f"Error: {tf.name} missing wallpaper {slot} -> {src}")

print("  [PASS] python3 JSON and asset reference checks passed")
PY
else
  echo "  [INFO] python3 not found; skipping JSON parsing check"
fi

echo "=== Validation PASSED ==="

if [[ "${VALIDATE_ONLY}" -eq 1 ]]; then
  exit 0
fi

TARGET_DIR="${TARGET_DIR%/}"
if [[ "${TARGET_OVERRIDDEN}" -eq 0 ]]; then
  ALLOWED_PARENT="${DEFAULT_PLUGINS_DIR%/}"
  TARGET_PARENT="$(dirname "${TARGET_DIR}")"
  TARGET_LEAF="$(basename "${TARGET_DIR}")"
  if [[ "${TARGET_PARENT}" != "${ALLOWED_PARENT}" ]]; then
    echo "Error: refusing to modify target outside ${ALLOWED_PARENT}: ${TARGET_DIR}" >&2
    exit 1
  fi
  if [[ ! "${TARGET_LEAF}" =~ ^[a-z0-9][a-z0-9_-]{1,63}$ ]]; then
    echo "Error: invalid plugin directory name: ${TARGET_LEAF}" >&2
    exit 1
  fi
fi

mkdir -p "$(dirname "${TARGET_DIR}")"

if [[ -e "${TARGET_DIR}" ]]; then
  if [[ "${NO_BACKUP}" -eq 0 ]]; then
    mkdir -p "${BACKUP_ROOT}"
    STAMP="$(date +%Y%m%d-%H%M%S)"
    BACKUP_DIR="${BACKUP_ROOT}/$(basename "${TARGET_DIR}")-${STAMP}"
    cp -R "${TARGET_DIR}" "${BACKUP_DIR}"
    echo "Backed up existing plugin to: ${BACKUP_DIR}"
  fi
  rm -rf "${TARGET_DIR}"
fi

mkdir -p "${TARGET_DIR}"
cp "${SOURCE_DIR}/plugin.json" "${TARGET_DIR}/plugin.json"
if [[ -f "${SOURCE_DIR}/README.md" ]]; then
  cp "${SOURCE_DIR}/README.md" "${TARGET_DIR}/README.md"
fi
cp -R "${SOURCE_DIR}/themes" "${TARGET_DIR}/themes"
cp -R "${SOURCE_DIR}/assets" "${TARGET_DIR}/assets"

echo "Installed plugin to: ${TARGET_DIR}"
