#!/usr/bin/env bash
# Reproducibly fetch pinned upstream latedozer/Horror-mod commit & pinned D2RLoader/PluginSDK commit,
# apply Castalia's patch series, build d2rl-horror-night.dll, and emit BUILD_MANIFEST.json.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIN_JSON="$SCRIPT_DIR/UPSTREAM_PIN.json"
WORK_DIR="${WORK_DIR:-$SCRIPT_DIR/.build_work}"
SDK="${SDK:-$WORK_DIR/PluginSDK/include}"

UPSTREAM_REPO=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["upstream_repo"])' "$PIN_JSON")
UPSTREAM_COMMIT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["upstream_commit"])' "$PIN_JSON")
SDK_REPO=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sdk_repo") or "D2RLoader/PluginSDK")' "$PIN_JSON")
SDK_COMMIT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sdk_commit") or "")' "$PIN_JSON")
OUTPUT_DLL=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["output_dll"])' "$PIN_JSON")
mapfile -t PATCH_FILES < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("\n".join(d.get("patches") or [d["patch_file"]]))' "$PIN_JSON")

REPO_URL="$UPSTREAM_REPO"
if [[ "$REPO_URL" != http* ]]; then
  REPO_URL="https://github.com/${UPSTREAM_REPO}.git"
fi

rm -rf "$WORK_DIR/Horror-mod"
mkdir -p "$WORK_DIR"

echo "[castalia-atmosphere] Cloning ${REPO_URL} @ ${UPSTREAM_COMMIT} ..."
git clone --no-checkout "$REPO_URL" "$WORK_DIR/Horror-mod"
git -C "$WORK_DIR/Horror-mod" fetch --depth 1 origin "$UPSTREAM_COMMIT"
git -C "$WORK_DIR/Horror-mod" checkout --detach "$UPSTREAM_COMMIT"

for PF in "${PATCH_FILES[@]}"; do
  PATCH_PATH="$SCRIPT_DIR/$PF"
  echo "[castalia-atmosphere] Applying $PF ..."
  git -C "$WORK_DIR/Horror-mod" apply --check "$PATCH_PATH"
  git -C "$WORK_DIR/Horror-mod" apply "$PATCH_PATH"
done

if [ ! -f "$SDK/D2RLPlugin/api.h" ]; then
  SDK_URL="$SDK_REPO"
  if [[ "$SDK_URL" != http* ]]; then
    SDK_URL="https://github.com/${SDK_REPO}.git"
  fi
  echo "[castalia-atmosphere] Cloning ${SDK_URL} @ ${SDK_COMMIT:-HEAD} ..."
  rm -rf "$WORK_DIR/PluginSDK"
  if [ -n "$SDK_COMMIT" ]; then
    git clone --no-checkout "$SDK_URL" "$WORK_DIR/PluginSDK"
    git -C "$WORK_DIR/PluginSDK" fetch --depth 1 origin "$SDK_COMMIT"
    git -C "$WORK_DIR/PluginSDK" checkout --detach "$SDK_COMMIT"
  else
    git clone --depth 1 "$SDK_URL" "$WORK_DIR/PluginSDK"
  fi
  SDK="$WORK_DIR/PluginSDK/include"
fi

echo "[castalia-atmosphere] Building ${OUTPUT_DLL} ..."
SDK="$SDK" bash "$WORK_DIR/Horror-mod/plugin/build.sh"

mkdir -p "$SCRIPT_DIR/build"
cp "$WORK_DIR/Horror-mod/plugin/build/${OUTPUT_DLL}" "$SCRIPT_DIR/build/${OUTPUT_DLL}"

python3 - "$PIN_JSON" "$SCRIPT_DIR" "$SCRIPT_DIR/build/${OUTPUT_DLL}" "$SCRIPT_DIR/build/BUILD_MANIFEST.json" <<'PY'
import hashlib, json, os, sys
pin_path, plugin_dir, dll_path, out_path = sys.argv[1:5]
pin = json.load(open(pin_path, encoding="utf-8"))
h_patch = hashlib.sha256()
for pf in pin.get("patches", []):
    with open(os.path.join(plugin_dir, pf), "rb") as f:
        h_patch.update(f.read())
with open(dll_path, "rb") as f:
    dll_sha = hashlib.sha256(f.read()).hexdigest()
manifest = {
    "name": pin.get("name"),
    "upstream_repo": pin.get("upstream_repo"),
    "upstream_commit": pin.get("upstream_commit"),
    "sdk_commit": pin.get("sdk_commit"),
    "patches": pin.get("patches", []),
    "patch_sha256": h_patch.hexdigest(),
    "output_dll": pin.get("output_dll"),
    "dll_sha256": dll_sha,
}
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
    f.write("\n")
print(f"[castalia-atmosphere] Manifest written -> {out_path} (dll_sha256={dll_sha})")
PY

ls -lh "$SCRIPT_DIR/build/${OUTPUT_DLL}"
