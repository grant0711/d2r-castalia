#!/usr/bin/env bash
# Reproducibly fetch pinned upstream latedozer/Horror-mod commit, apply Castalia's
# Heart of Darkness patch, and build d2rl-horror-night.dll via upstream plugin/build.sh.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIN_JSON="$SCRIPT_DIR/UPSTREAM_PIN.json"
WORK_DIR="${WORK_DIR:-$SCRIPT_DIR/.build_work}"
SDK="${SDK:-$WORK_DIR/PluginSDK/include}"

UPSTREAM_REPO=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["upstream_repo"])' "$PIN_JSON")
UPSTREAM_COMMIT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["upstream_commit"])' "$PIN_JSON")
PATCH_FILE="$SCRIPT_DIR/$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["patch_file"])' "$PIN_JSON")"

rm -rf "$WORK_DIR/Horror-mod"
mkdir -p "$WORK_DIR"

echo "[castalia-atmosphere] Cloning https://github.com/${UPSTREAM_REPO}.git @ ${UPSTREAM_COMMIT} ..."
git clone --no-checkout "https://github.com/${UPSTREAM_REPO}.git" "$WORK_DIR/Horror-mod"
git -C "$WORK_DIR/Horror-mod" checkout --detach "$UPSTREAM_COMMIT"

echo "[castalia-atmosphere] Applying $(basename "$PATCH_FILE") ..."
git -C "$WORK_DIR/Horror-mod" apply --check "$PATCH_FILE"
git -C "$WORK_DIR/Horror-mod" apply "$PATCH_FILE"

if [ ! -f "$SDK/D2RLPlugin/api.h" ]; then
  echo "[castalia-atmosphere] Cloning D2RLoader/PluginSDK ..."
  rm -rf "$WORK_DIR/PluginSDK"
  git clone --depth 1 https://github.com/D2RLoader/PluginSDK.git "$WORK_DIR/PluginSDK"
  SDK="$WORK_DIR/PluginSDK/include"
fi

echo "[castalia-atmosphere] Building d2rl-horror-night.dll ..."
SDK="$SDK" bash "$WORK_DIR/Horror-mod/plugin/build.sh"

mkdir -p "$SCRIPT_DIR/build"
cp "$WORK_DIR/Horror-mod/plugin/build/d2rl-horror-night.dll" "$SCRIPT_DIR/build/d2rl-horror-night.dll"
ls -lh "$SCRIPT_DIR/build/d2rl-horror-night.dll"
