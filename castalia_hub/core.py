"""
castalia_hub/core.py — Shared engine for both `bin/d2r-campaign` CLI and `bin/d2r-launcher` GUI.
Implements:
  - Config & local capability token storage (tokens.json)
  - Crash-safe per-campaign save profile swapper (solo / campaign-<id>)
  - Multi-version GitHub Releases mod cache with SHA-256 verification
  - Campaign Hub REST API client
  - D2R / D2RLoader detection, clipboard Game ID copy, log-tail auto-go-live & post-exit telemetry
"""
import datetime
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from typing import Any, Dict, List, Optional, Tuple

from castalia_hub.d2s_telemetry import (
    _load_castalia_skill_names,
    generate_dropin_character,
    parse_d2s_telemetry,
)
from castalia_hub.mod_manifest import verify_mod_directory
from castalia_hub.tcp_guard import (
    RESERVED_HOST_PORT,
    RESERVED_PUBLIC_PORT,
    TcpGuardThread,
    check_port_available,
)

REPO_ROOT = getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
GITHUB_REPO = "grant0711/d2r-castalia"
DEFAULT_DATA_DIR = (
    os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "CastaliaHub")
    if sys.platform == "win32"
    else os.path.expanduser("~/.local/share/castalia-hub")
)
DEFAULT_API_URL = os.environ.get("CASTALIA_API_URL", "https://castalia-campaign-hub.d2rcastalia.workers.dev")

# Save extensions swapped per campaign profile (Settings.json stays global & untouched!)
CHAR_EXTS = (".d2s", ".key", ".keyo", ".ctl", ".ctlo", ".map", ".ma0", ".ma1", ".ma2", ".ma3", ".ma4")
STASH_EXTS = (".d2i",)
SAVE_EXTS = CHAR_EXTS + STASH_EXTS
ATMOSPHERE_DLL_NAME = "d2rl-horror-night.dll"
EXPEDITION_DLL_NAME = "castalia-expedition.dll"
DEFAULT_ATMOSPHERE_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "lighting_mode": "heart_of_darkness",  # heart_of_darkness | indoor_only | always_night
    "storms_enabled": True,
    "storms_always": True,                 # True = consistent per-zone storms (HoD), False = dynamic squalls
    "density": "balanced",                 # light (2) | balanced (3) | heavy (5)
    "sounds_enabled": True,
    "volume": 22,                          # Calibrated baseline (~20% sweet spot) scaled live by D2R's in-game Sound slider
    "hazards_enabled": False,              # dust devils & lightning/meteor/ice direct hits
}
GAME_ID_LOG_RE = re.compile(r"(?:Game\s*ID|game_id|advertised_id)\s*[:=]\s*([A-Za-z0-9_-]{4,24})", re.I)
LISTENER_READY_RE = re.compile(r"Listener ready:\s*bound_port=(\d+)", re.I)
HOST_GAME_START_RE = re.compile(
    r"Starting TCP/IP listener:|The game listener and first player are ready",
    re.I,
)
LOCAL_GAME_JOIN_RE = re.compile(r"System join suppressed:\s*reason=local", re.I)
HOST_GAME_STOP_RE = re.compile(
    r"Active game shutdown requested\.|Stopping the server packet queue and listener\.|Host state stopped and cleared\.|System leave suppressed:\s*reason=local",
    re.I,
)
HOST_CHAR_LOG_RE = re.compile(r'\[HOST TRACE\].*character\.name="([^"]+)"')
CHAR_SAVE_LOG_RE = re.compile(r'Character save environment:\s*name="([^"]+)"')


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_char_file(filename: str) -> bool:
    low = filename.lower()
    if low == "settings.json":
        return False
    return low.endswith(CHAR_EXTS)


def _char_file_matches(filename: str, char_name: str) -> bool:
    if not _is_char_file(filename) or not char_name:
        return False
    stem = os.path.splitext(filename)[0].lower()
    target = char_name.strip().lower()
    if stem == target:
        return True
    # D2R also writes <CharName>0.keyo / <CharName>0.ctlo sidecars
    if filename.lower().endswith((".keyo", ".ctlo")) and stem == f"{target}0":
        return True
    return False


def _is_stash_file(filename: str) -> bool:
    return filename.lower().endswith(STASH_EXTS)


def _is_save_file(filename: str) -> bool:
    low = filename.lower()
    if low == "settings.json":
        return False
    return low.endswith(SAVE_EXTS)


class CastaliaHub:
    """Unified core engine shared by CLI and Desktop GUI."""

    def __init__(
        self,
        data_dir: Optional[str] = None,
        api_url: Optional[str] = None,
        d2r_game_dir: Optional[str] = None,
        d2r_save_dir: Optional[str] = None,
        dev_mode: Optional[bool] = None,
    ):
        self.is_dev_mode = bool(
            (os.environ.get("CASTALIA_LAUNCHER_DEV") == "1") if dev_mode is None else dev_mode
        )
        self.mod_name = "castalia-dev" if self.is_dev_mode else "castalia"

        self.data_dir = os.path.abspath(data_dir or os.environ.get("CASTALIA_HUB_DIR") or DEFAULT_DATA_DIR)
        self.versions_dir = os.path.join(self.data_dir, "versions")
        self.profiles_dir = os.path.join(self.data_dir, "profiles_dev" if self.is_dev_mode else "profiles")
        self.global_stash_dir = os.path.join(self.profiles_dir, "_global_stash")
        self.config_path = os.path.join(self.data_dir, "config_dev.json" if self.is_dev_mode else "config.json")
        self.tokens_path = os.path.join(self.data_dir, "tokens.json")
        self.active_profile_path = os.path.join(
            self.data_dir, "active_profile_dev.json" if self.is_dev_mode else "active_profile.json"
        )
        self.d2rl_state_backup_path = os.path.join(self.data_dir, "d2rl_state_backup.json")
        self.global_keybinds_key = os.path.join(self.data_dir, "global_keybinds.key")
        self.global_keybinds_ctl = os.path.join(self.data_dir, "global_keybinds.ctl")
        self.backups_dir = os.path.join(self.profiles_dir, "_backups")

        os.makedirs(self.versions_dir, exist_ok=True)
        os.makedirs(self.profiles_dir, exist_ok=True)
        os.makedirs(os.path.join(self.profiles_dir, "solo"), exist_ok=True)
        os.makedirs(self.global_stash_dir, exist_ok=True)
        os.makedirs(self.backups_dir, exist_ok=True)

        # In --dev mode, bootstrap config_dev.json from release config.json (never mutating config.json!)
        # and rewrite trailing mods/castalia -> mods/castalia-dev so dev saves stay 100% isolated.
        if self.is_dev_mode and not os.path.isfile(self.config_path):
            rel_cfg_path = os.path.join(self.data_dir, "config.json")
            seed = self._load_json(rel_cfg_path, default={}) if os.path.isfile(rel_cfg_path) else {}
            if isinstance(seed, dict):
                seed.pop("solo_migrated", None)
                seed.pop("solo_expedition_mode", None)
                if seed.get("d2r_save_dir"):
                    sdir = os.path.normpath(str(seed["d2r_save_dir"]))
                    if os.path.basename(sdir).lower() == "castalia":
                        seed["d2r_save_dir"] = os.path.join(os.path.dirname(sdir), self.mod_name)
            self.config = dict(seed) if isinstance(seed, dict) else {}
        else:
            self.config = self._load_json(self.config_path, default={})
        if api_url:
            self.config["api_url"] = api_url
        if d2r_game_dir:
            self.config["d2r_game_dir"] = d2r_game_dir
        if d2r_save_dir:
            self.config["d2r_save_dir"] = d2r_save_dir

        self.config.setdefault("api_url", DEFAULT_API_URL)
        self.config.setdefault("display_name", os.environ.get("USER") or os.environ.get("USERNAME") or "Wanderer")
        self.config.setdefault("d2r_game_dir", self._auto_detect_d2r_game_dir())
        if not d2r_game_dir:
            cur_gdir = (self.config.get("d2r_game_dir") or "").strip()
            if not (os.path.isfile(os.path.join(cur_gdir, "D2RLoader.exe")) or os.path.isfile(os.path.join(cur_gdir, "D2R.exe"))):
                detected = self._auto_detect_d2r_game_dir()
                if os.path.isfile(os.path.join(detected, "D2RLoader.exe")) or os.path.isfile(os.path.join(detected, "D2R.exe")):
                    self.config["d2r_game_dir"] = detected
        default_save_dir = self._auto_detect_d2r_save_dir()
        if self.is_dev_mode and os.path.basename(os.path.normpath(default_save_dir)).lower() == "castalia":
            default_save_dir = os.path.join(os.path.dirname(os.path.normpath(default_save_dir)), self.mod_name)
        self.config.setdefault("d2r_save_dir", default_save_dir)
        if not d2r_save_dir and sys.platform == "win32":
            cur_sdir = (self.config.get("d2r_save_dir") or "").strip()
            cur_root = os.path.dirname(os.path.dirname(cur_sdir)) if cur_sdir else ""
            if not (cur_root and os.path.isdir(cur_root)):
                detected_sdir = self._auto_detect_d2r_save_dir()
                if self.is_dev_mode and os.path.basename(os.path.normpath(detected_sdir)).lower() == "castalia":
                    detected_sdir = os.path.join(os.path.dirname(os.path.normpath(detected_sdir)), self.mod_name)
                det_root = os.path.dirname(os.path.dirname(detected_sdir))
                if os.path.isdir(det_root):
                    self.config["d2r_save_dir"] = detected_sdir
        self.config.setdefault("install_id", secrets.token_hex(16))
        self.config.setdefault("telemetry_enabled", True)
        self._save_json(self.config_path, self.config)
        self._sync_mod_excel_env()
        self._active_sessions = 0
        self._active_sessions_lock = threading.Lock()
        self._pending_feedback: Optional[Dict[str, Any]] = None
        self._api_url_override: Optional[str] = None
        self._telemetry_api_url: Optional[str] = None

    def _mod_dir(self, game_dir: Optional[str] = None) -> str:
        gdir = game_dir if game_dir is not None else (self.config.get("d2r_game_dir") or "")
        return os.path.join(gdir, "mods", self.mod_name)

    def _mod_mpq_dir(self, game_dir: Optional[str] = None) -> str:
        return os.path.join(self._mod_dir(game_dir), f"{self.mod_name}.mpq")

    def _sync_mod_excel_env(self) -> None:
        gdir = (self.config.get("d2r_game_dir") or "").strip()
        if gdir:
            cand = os.path.join(self._mod_mpq_dir(gdir), "data", "global", "excel")
            if os.path.isdir(cand):
                os.environ["CASTALIA_MOD_EXCEL"] = cand

    def uninstall_castalia(self, delete_saves: bool = False) -> Dict[str, Any]:
        """
        Cleanly remove Castalia mod files (mods/castalia), cached downloads, and optionally
        Castalia character saves/backups — never touching vanilla D2R, D2RLoader, or other mods.
        On Windows Setup.exe installs, also launches Inno Setup's unins000.exe.
        """
        if self.has_active_session():
            raise RuntimeError("Close Diablo II: Resurrected before uninstalling Castalia.")

        # Restore any temporary d2rloader.toml / state.json overrides & sync active profile first
        self.recover_if_dirty()

        removed: List[str] = []

        # 1. Remove <d2r_game_dir>/mods/castalia (strictly scoped)
        gdir = (self.config.get("d2r_game_dir") or "").strip()
        if gdir:
            mod_root = os.path.normpath(os.path.join(gdir, "mods", "castalia"))
            if os.path.isdir(mod_root) and os.path.basename(mod_root).lower() == "castalia":
                shutil.rmtree(mod_root, ignore_errors=False)
                removed.append(mod_root)

        # 2. Remove cached mod version zips
        if os.path.isdir(self.versions_dir):
            shutil.rmtree(self.versions_dir, ignore_errors=True)
            removed.append(self.versions_dir)

        # 3. Optionally remove Castalia character saves & Launcher profiles/backups (never vanilla saves)
        if delete_saves:
            sdir = os.path.normpath((self.config.get("d2r_save_dir") or "").strip())
            if sdir and os.path.isdir(sdir) and os.path.basename(sdir).lower() == "castalia":
                shutil.rmtree(sdir, ignore_errors=False)
                removed.append(sdir)
            if os.path.isdir(self.profiles_dir):
                shutil.rmtree(self.profiles_dir, ignore_errors=True)
                removed.append(self.profiles_dir)
            for p in (self.config_path, self.tokens_path, self.global_keybinds_key, self.global_keybinds_ctl):
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

        # 4. On Windows, launch Inno Setup unins000.exe if installed via CastaliaLauncher-Setup.exe
        launched_uninstaller = False
        if sys.platform == "win32":
            cand_roots = []
            if getattr(sys, "frozen", False):
                cand_roots.append(os.path.dirname(os.path.abspath(sys.executable)))
            local_app = os.environ.get("LOCALAPPDATA") or ""
            if local_app:
                cand_roots.append(os.path.join(local_app, "CastaliaLauncher"))
            for root in cand_roots:
                unins = os.path.join(root, "unins000.exe")
                if os.path.isfile(unins):
                    subprocess.Popen([unins], cwd=root)
                    launched_uninstaller = True
                    break

        return {
            "ok": True,
            "removed": removed,
            "kept_saves": not delete_saves,
            "launched_uninstaller": launched_uninstaller,
        }

    def has_active_session(self) -> bool:
        with self._active_sessions_lock:
            return self._active_sessions > 0

    # ── JSON & Token Helpers ──────────────────────────────────────────────────

    @staticmethod
    def _load_json(path: str, default: Any) -> Any:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return default
        return default

    @staticmethod
    def _save_json(path: str, data: Any) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        if os.name != "nt" and os.path.basename(path) == "tokens.json":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    DEFAULT_SORT_ORDER = [
        "cube", "summoning_stone", "tomes_keys", "hp_pots", "mp_pots",
        "other_pots", "runes", "gems", "jewelry", "equipment",
    ]

    def _normalized_sort_config(self) -> tuple[str, List[str]]:
        direction = str(self.config.get("sort_direction") or "left").strip().lower()
        if direction not in ("left", "right"):
            direction = "left"
        raw_order = self.config.get("sort_order")
        valid = set(self.DEFAULT_SORT_ORDER)
        cleaned: List[str] = []
        if isinstance(raw_order, list):
            for item in raw_order:
                k = str(item).strip().lower()
                if k in valid and k not in cleaned:
                    cleaned.append(k)
        for k in self.DEFAULT_SORT_ORDER:
            if k not in cleaned:
                cleaned.append(k)
        return direction, cleaned

    def _sync_sort_ini(self) -> Optional[str]:
        gdir = str(self.config.get("d2r_game_dir") or "").strip()
        if not gdir or not os.path.isdir(gdir):
            return None
        direction, order = self._normalized_sort_config()
        cfg_dir = os.path.join(gdir, "mods", self.mod_name, "d2rloader", "config")
        os.makedirs(cfg_dir, exist_ok=True)
        ini_path = os.path.join(cfg_dir, "castalia-sort.ini")
        tmp_path = ini_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("# Castalia Inventory Auto-Sort Config (managed by Castalia Launcher)\n")
            f.write(f"direction={direction}\n")
            f.write(f"order={','.join(order)}\n")
        os.replace(tmp_path, ini_path)
        return ini_path

    def get_config(self) -> Dict[str, Any]:
        out = dict(self.config)
        direction, order = self._normalized_sort_config()
        out["sort_direction"] = direction
        out["sort_order"] = order
        return out

    def update_config(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        for k in ("api_url", "display_name", "d2r_game_dir", "d2r_save_dir", "host_connect_address"):
            if k in updates and updates[k] is not None:
                self.config[k] = str(updates[k]).strip()
        if "sort_direction" in updates and updates["sort_direction"] is not None:
            d = str(updates["sort_direction"]).strip().lower()
            self.config["sort_direction"] = "right" if d == "right" else "left"
        if "sort_order" in updates and isinstance(updates["sort_order"], list):
            self.config["sort_order"] = [str(x).strip().lower() for x in updates["sort_order"]]
            _, norm_order = self._normalized_sort_config()
            self.config["sort_order"] = norm_order
        if "telemetry_enabled" in updates and updates["telemetry_enabled"] is not None:
            enabled = bool(updates["telemetry_enabled"])
            self.config["telemetry_enabled"] = enabled
            try:
                self._apply_d2rloader_toml_overrides(
                    {"d2rloader.developer.logs": {"chat_messages": enabled}}
                )
            except Exception:
                pass
        self._save_json(self.config_path, self.config)
        self._sync_mod_excel_env()
        try:
            self._sync_sort_ini()
        except Exception:
            pass
        return self.get_config()

    def load_tokens(self) -> Dict[str, Dict[str, str]]:
        return self._load_json(self.tokens_path, default={})

    def save_token(self, campaign_id: str, key: str, value: str) -> None:
        tokens = self.load_tokens()
        tokens.setdefault(campaign_id, {})[key] = value
        self._save_json(self.tokens_path, tokens)

    def get_token(self, campaign_id: str, key: str) -> Optional[str]:
        return self.load_tokens().get(campaign_id, {}).get(key)

    def export_tokens_json(self) -> str:
        return json.dumps(self.load_tokens(), indent=2)

    def import_tokens_json(self, raw_json: str) -> int:
        incoming = json.loads(raw_json)
        if not isinstance(incoming, dict):
            raise ValueError("tokens.json must be a JSON object")
        tokens = self.load_tokens()
        count = 0
        for cid, entry in incoming.items():
            if isinstance(entry, dict):
                tokens.setdefault(cid, {}).update(entry)
                count += 1
        self._save_json(self.tokens_path, tokens)
        return count

    # ── D2R & D2RLoader Environment Detection ────────────────────────────────

    @staticmethod
    def _parse_steam_library_vdf(vdf_path: str) -> List[str]:
        """Extract D2R candidate directories from a Steam libraryfolders.vdf file (read-only, no disk crawl)."""
        out: List[str] = []
        if not vdf_path or not os.path.isfile(vdf_path):
            return out
        try:
            with open(vdf_path, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read()
            for m in re.finditer(r'"path"\s+"([^"]+)"', raw, flags=re.IGNORECASE):
                lib_root = m.group(1).replace("\\\\", "\\").strip()
                if lib_root:
                    out.append(os.path.join(lib_root, "steamapps", "common", "Diablo II Resurrected"))
        except OSError:
            pass
        return out

    @staticmethod
    def _windows_registry_d2r_candidates() -> List[str]:
        """Read Battle.net Uninstall & Steam registry keys (read-only, no admin required) to find D2R on any drive."""
        if sys.platform != "win32":
            return []
        found: List[str] = []
        try:
            import winreg  # type: ignore

            # 1. Battle.net Uninstall key -> InstallLocation
            for subkey in (
                r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Diablo II Resurrected",
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Diablo II Resurrected",
            ):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as k:
                        loc, _ = winreg.QueryValueEx(k, "InstallLocation")
                        if isinstance(loc, str) and loc.strip():
                            found.append(loc.strip().strip('"'))
                except OSError:
                    pass

            # 2. Steam install root + libraryfolders.vdf
            steam_roots: List[str] = []
            for hive, subkey, valname in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        sp, _ = winreg.QueryValueEx(k, valname)
                        if isinstance(sp, str) and sp.strip():
                            steam_roots.append(os.path.normpath(sp.strip().strip('"')))
                except OSError:
                    pass
            for sroot in steam_roots:
                found.append(os.path.join(sroot, "steamapps", "common", "Diablo II Resurrected"))
                found.extend(CastaliaHub._parse_steam_library_vdf(os.path.join(sroot, "steamapps", "libraryfolders.vdf")))
        except Exception:
            pass
        return found

    @staticmethod
    def _windows_known_saved_games_dir() -> str:
        """Resolve Windows' true Saved Games Known Folder (FOLDERID_SavedGames) via SHGetKnownFolderPath."""
        fallback = os.path.join(os.path.expanduser("~"), "Saved Games")
        if sys.platform != "win32":
            return fallback
        try:
            import ctypes
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            # FOLDERID_SavedGames = {4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4}
            guid = _GUID(0x4C5C32FF, 0xBB9D, 0x43B0, (ctypes.c_ubyte * 8)(0xB5, 0xB4, 0x2D, 0x72, 0xE5, 0x4E, 0xAA, 0xA4))
            p_path = ctypes.c_wchar_p()
            hr = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(p_path))
            if hr == 0 and p_path.value:
                res = str(p_path.value)
                ctypes.windll.ole32.CoTaskMemFree(p_path)
                return res
        except Exception:
            pass
        return fallback

    @staticmethod
    def _auto_detect_d2r_game_dir() -> str:
        if sys.platform == "win32":
            raw_candidates = CastaliaHub._windows_registry_d2r_candidates() + [
                r"C:\Program Files (x86)\Diablo II Resurrected",
                r"C:\Program Files\Diablo II Resurrected",
                r"C:\Games\Diablo II Resurrected",
                r"C:\Program Files (x86)\Steam\steamapps\common\Diablo II Resurrected",
                r"D:\Diablo II Resurrected",
                r"D:\Games\Diablo II Resurrected",
                r"D:\Battle.net\Diablo II Resurrected",
                r"D:\Program Files (x86)\Diablo II Resurrected",
                r"D:\Program Files\Diablo II Resurrected",
                r"D:\SteamLibrary\steamapps\common\Diablo II Resurrected",
                r"E:\Diablo II Resurrected",
                r"E:\Games\Diablo II Resurrected",
                r"E:\SteamLibrary\steamapps\common\Diablo II Resurrected",
                r"F:\SteamLibrary\steamapps\common\Diablo II Resurrected",
            ]
            candidates: List[str] = []
            seen: set = set()
            for c in raw_candidates:
                norm = os.path.normpath(c)
                if norm.lower() not in seen:
                    seen.add(norm.lower())
                    candidates.append(norm)
            for c in candidates:
                if os.path.isfile(os.path.join(c, "D2RLoader.exe")):
                    return c
            for c in candidates:
                if os.path.isfile(os.path.join(c, "D2R.exe")):
                    return c
        else:
            candidates = [
                os.path.join(REPO_ROOT, "game", "Diablo II Resurrected"),
                os.path.expanduser("~/games/d2r/game/Diablo II Resurrected"),
                r"C:\Program Files (x86)\Diablo II Resurrected",
            ]
        for c in candidates:
            if os.path.isdir(c):
                return c
        return candidates[0]

    @staticmethod
    def _auto_detect_d2r_save_dir() -> str:
        if sys.platform == "win32":
            win_save = os.path.join(
                CastaliaHub._windows_known_saved_games_dir(),
                "Diablo II Resurrected",
                "mods",
                "castalia",
            )
            return win_save
        prefix = os.environ.get("D2R_PREFIX", "acct1")
        candidates = [
            os.path.join(
                REPO_ROOT,
                "prefixes",
                prefix,
                "pfx",
                "drive_c",
                "users",
                "steamuser",
                "Saved Games",
                "Diablo II Resurrected",
                "mods",
                "castalia",
            ),
            os.path.expanduser("~/Saved Games/Diablo II Resurrected/mods/castalia"),
        ]
        for c in candidates:
            if os.path.isdir(c):
                return c
        return candidates[0]

    MIN_D2RLOADER_VERSION = (1, 4, 2)
    MAX_D2RLOADER_EXCLUSIVE = (1, 5, 0)
    D2RLOADER_DOWNLOAD_URL = (
        "https://github.com/D2RLoader/D2RLoader/releases/download/v1.4.2-beta/D2RLoader-1.4.2-beta.zip"
    )

    @staticmethod
    def detect_d2rloader_version(game_dir: str) -> Optional[str]:
        """Read D2RLoader version (e.g. '1.4.2-beta') from D2RLoader.exe PE ProductVersion (or d2rloader.log fallback)."""
        if not game_dir:
            return None
        exe_path = os.path.join(game_dir, "D2RLoader.exe")
        if os.path.isfile(exe_path):
            try:
                with open(exe_path, "rb") as f:
                    data = f.read()
                m = re.search(
                    rb"P\x00r\x00o\x00d\x00u\x00c\x00t\x00V\x00e\x00r\x00s\x00i\x00o\x00n\x00.{0,12}?((?:\d\x00|\.\x00|-\x00|[a-zA-Z]\x00)+)",
                    data,
                    re.S,
                )
                if m:
                    ver = m.group(1).decode("utf-16le", errors="ignore").strip()
                    if re.match(r"^\d+\.\d+\.\d+", ver):
                        return ver
            except Exception:
                pass
        log_path = os.path.join(game_dir, "d2rloader", "logs", "d2rloader.log")
        if os.path.isfile(log_path):
            try:
                with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                    head = f.read(1024)
                m = re.search(r"D2RLoader\s+v(\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)", head)
                if m:
                    return m.group(1)
            except Exception:
                pass
        return None

    @classmethod
    def check_d2rloader_compat(cls, ver_str: Optional[str]) -> str:
        """Return 'ok', 'too_old', 'too_new', or 'unknown' for 1.4.2 <= version < 1.5.0."""
        if not ver_str:
            return "unknown"
        m = re.match(r"^(\d+)\.(\d+)\.(\d+)", ver_str.strip())
        if not m:
            return "unknown"
        v = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if v < cls.MIN_D2RLOADER_VERSION:
            return "too_old"
        if v >= cls.MAX_D2RLOADER_EXCLUSIVE:
            return "too_new"
        return "ok"

    @classmethod
    def is_d2rloader_outdated(cls, ver_str: Optional[str]) -> bool:
        return cls.check_d2rloader_compat(ver_str) in ("too_old", "too_new")

    def detect_d2r_env(self) -> Dict[str, Any]:
        game_dir = self.config.get("d2r_game_dir", "")
        save_dir = self.config.get("d2r_save_dir", "")
        loader_exe = os.path.join(game_dir, "D2RLoader.exe")
        loader_toml = os.path.join(game_dir, "d2rloader", "config", "d2rloader.toml")
        mod_dir = self._mod_mpq_dir(game_dir)
        ver_file = os.path.join(mod_dir, "castalia_version.json")
        installed_version = None
        installed_save_schema = 1
        if os.path.isfile(ver_file):
            vdata = self._load_json(ver_file, {})
            installed_version = vdata.get("version")
            try:
                installed_save_schema = int(vdata.get("save_schema") or 1)
            except Exception:
                installed_save_schema = 1
        self.check_save_schema_migration(installed_version=installed_version, installed_save_schema=installed_save_schema)
        loader_ver = self.detect_d2rloader_version(game_dir)
        loader_compat = self.check_d2rloader_compat(loader_ver)
        return {
            "d2r_game_dir": game_dir,
            "d2r_save_dir": save_dir,
            "game_dir_exists": os.path.isdir(game_dir),
            "d2rloader_found": os.path.isfile(loader_exe),
            "d2rloader_version": loader_ver,
            "d2rloader_compat": loader_compat,
            "d2rloader_outdated": loader_compat in ("too_old", "too_new"),
            "d2rloader_download_url": self.D2RLOADER_DOWNLOAD_URL,
            "d2rloader_toml_found": os.path.isfile(loader_toml),
            "installed_mod_version": installed_version,
            "installed_save_schema": installed_save_schema,
            "cached_versions": self.list_cached_versions(),
            "mod_name": self.mod_name,
            "dev_mode": self.is_dev_mode,
        }

    def check_save_schema_migration(
        self,
        installed_version: Optional[str] = None,
        installed_save_schema: Optional[int] = None,
        exclude_profile_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        When a breaking mod release increments `save_schema` (e.g. 0.5.x schema 1 -> 1.0.0 schema 2),
        automatically archive all pre-existing character & shared-stash saves from `profiles/` and
        the live D2R save dir into `profiles_archive/schema_v<old>_<ts>/` so players start fresh
        with zero corrupted items or crashes, and record a one-time UI notice banner.
        """
        if installed_save_schema is None:
            game_dir = self.config.get("d2r_game_dir", "")
            ver_file = os.path.join(self._mod_mpq_dir(game_dir), "castalia_version.json")
            if not os.path.isfile(ver_file):
                return None
            vdata = self._load_json(ver_file, {})
            installed_version = installed_version or vdata.get("version")
            try:
                installed_save_schema = int(vdata.get("save_schema") or 1)
            except Exception:
                installed_save_schema = 1

        mod_schema = int(installed_save_schema or 1)
        prev_schema_raw = self.config.get("save_schema")
        prev_schema = int(prev_schema_raw) if prev_schema_raw is not None else 1

        if mod_schema <= prev_schema:
            if prev_schema_raw is None:
                self.config["save_schema"] = mod_schema
                self._save_json(self.config_path, self.config)
            return None

        # Check whether any old save/stash files actually exist to archive
        live_dir = self.config.get("d2r_save_dir") or ""
        profile_entries = [
            e for e in os.listdir(self.profiles_dir)
            if os.path.isdir(os.path.join(self.profiles_dir, e))
        ]
        has_any_saves = False
        excl_pid = self.profile_id_for(exclude_profile_id) if exclude_profile_id else None
        for entry in profile_entries:
            if excl_pid and entry == excl_pid:
                continue
            pdir = os.path.join(self.profiles_dir, entry)
            if any(_is_save_file(f) for f in os.listdir(pdir)):
                has_any_saves = True
                break
        if not has_any_saves and live_dir and os.path.isdir(live_dir):
            has_any_saves = any(_is_save_file(f) for f in os.listdir(live_dir))

        if not has_any_saves:
            self.config["save_schema"] = mod_schema
            self._save_json(self.config_path, self.config)
            return None

        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        archive_dir = os.path.join(self.data_dir, "profiles_archive", f"schema_v{prev_schema}_{ts}")
        os.makedirs(archive_dir, exist_ok=True)
        archived_count = 0

        excl_pid = self.profile_id_for(exclude_profile_id) if exclude_profile_id else None
        for entry in profile_entries:
            if excl_pid and entry == excl_pid:
                continue
            pdir = os.path.join(self.profiles_dir, entry)
            dst_sub = os.path.join(archive_dir, entry)
            for fn in list(os.listdir(pdir)):
                src_p = os.path.join(pdir, fn)
                if not os.path.isfile(src_p):
                    continue
                os.makedirs(dst_sub, exist_ok=True)
                shutil.copy2(src_p, os.path.join(dst_sub, fn))
                os.remove(src_p)
                archived_count += 1

        if live_dir and os.path.isdir(live_dir):
            dst_live = os.path.join(archive_dir, "_live_d2r_saves")
            for fn in list(os.listdir(live_dir)):
                if not _is_save_file(fn):
                    continue
                src_p = os.path.join(live_dir, fn)
                if not os.path.isfile(src_p):
                    continue
                os.makedirs(dst_live, exist_ok=True)
                shutil.copy2(src_p, os.path.join(dst_live, fn))
                os.remove(src_p)
                archived_count += 1

        if os.path.isfile(self.active_profile_path):
            try:
                os.remove(self.active_profile_path)
            except OSError:
                pass

        notice = {
            "from_schema": prev_schema,
            "to_schema": mod_schema,
            "mod_version": str(installed_version or ""),
            "archived_count": archived_count,
            "archive_dir": archive_dir,
            "archived_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.config["save_schema"] = mod_schema
        self.config["pending_schema_notice"] = notice
        self._save_json(self.config_path, self.config)
        return notice

    def dismiss_schema_notice(self) -> Dict[str, Any]:
        self.config.pop("pending_schema_notice", None)
        self._save_json(self.config_path, self.config)
        return {"dismissed": True}

    # ── Crash-Safe Per-Campaign Save Profile Swapper ─────────────────────────

    def profile_id_for(self, target: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_-]", "", str(target or "").strip())
        if not safe or safe == "solo":
            return "solo"
        if safe == "solo_expedition":
            return "solo_expedition"
        return safe if safe.startswith("campaign-") else f"campaign-{safe}"

    def active_solo_profile_id(self) -> str:
        return "solo_expedition" if self.get_solo_expedition_enabled() else "solo"

    def resolve_profile_for_target(
        self,
        target: str,
        campaign: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, bool]:
        """
        Return (profile_id, use_global_stash) for any character/launch target:
          - Solo: ("solo_expedition", False) if solo Expedition ON else ("solo", True)
          - Open Party campaign: uses Solo profile & Solo stash, segregated only by Expedition Mode
          - Pilgrimage campaign: always isolated campaign-<id> profile & isolated campaign stash
        """
        if not target or target == "solo":
            if self.get_solo_expedition_enabled():
                return "solo_expedition", False
            return "solo", True
        if target == "solo_expedition":
            return "solo_expedition", False
        camp = campaign
        if camp is None:
            try:
                camp = self.get_campaign(target)
            except Exception:
                camp = None
        if camp and str(camp.get("campaign_mode") or "pilgrimage").strip().lower() == "open":
            if camp.get("expedition_mode"):
                return "solo_expedition", False
            return "solo", True
        return self.profile_id_for(target), False

    def profile_dir_for(self, target: str) -> str:
        pid = self.profile_id_for(target)
        pdir = os.path.join(self.profiles_dir, pid)
        os.makedirs(pdir, exist_ok=True)
        return pdir

    def migrate_initial_solo_saves(self) -> int:
        """One-time safe import of pre-existing live saves into profiles/solo/."""
        if os.path.isfile(self.active_profile_path):
            return 0
        solo_dir = self.profile_dir_for("solo")
        if any(_is_save_file(f) for f in os.listdir(solo_dir)):
            return 0
        live_dir = self.config["d2r_save_dir"]
        if not os.path.isdir(live_dir):
            return 0
        copied = 0
        for fn in os.listdir(live_dir):
            if _is_char_file(fn):
                shutil.copy2(os.path.join(live_dir, fn), os.path.join(solo_dir, fn))
                copied += 1
            elif _is_stash_file(fn):
                dst_stash = os.path.join(self.global_stash_dir, fn)
                if not os.path.isfile(dst_stash):
                    shutil.copy2(os.path.join(live_dir, fn), dst_stash)
                    copied += 1
        return copied

    def _migrate_global_stash(self) -> None:
        """Ensure any legacy .d2i in profiles/solo/ or live saves is seeded into profiles/_global_stash/."""
        os.makedirs(self.global_stash_dir, exist_ok=True)
        if any(_is_stash_file(f) for f in os.listdir(self.global_stash_dir)):
            return
        solo_dir = self.profile_dir_for("solo")
        for sdir in (solo_dir, self.config.get("d2r_save_dir") or ""):
            if not sdir or not os.path.isdir(sdir):
                continue
            found = False
            for fn in os.listdir(sdir):
                if _is_stash_file(fn):
                    shutil.copy2(os.path.join(sdir, fn), os.path.join(self.global_stash_dir, fn))
                    found = True
            if found:
                # Remove legacy .d2i from solo_dir so _global_stash is the single source of truth
                if sdir == solo_dir:
                    for fn in os.listdir(solo_dir):
                        if _is_stash_file(fn):
                            os.remove(os.path.join(solo_dir, fn))
                return

    @staticmethod
    def _is_pid_running(pid: Any) -> bool:
        if not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
            return False
        if sys.platform == "win32":
            try:
                import ctypes
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                STILL_ACTIVE = 259
                h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
                if not h:
                    return False
                try:
                    code = ctypes.c_ulong(0)
                    if ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
                        return int(code.value) == STILL_ACTIVE
                    return True
                finally:
                    ctypes.windll.kernel32.CloseHandle(h)
            except Exception:
                return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False

    def recover_if_dirty(self, check_pid_alive: bool = False) -> Optional[str]:
        """If active_profile.json exists (previous crash), sync live saves back, restore launch overrides & state.json."""
        if not os.path.isfile(self.active_profile_path):
            self._restore_d2rl_state()
            return None
        state = self._load_json(self.active_profile_path, {})
        if check_pid_alive:
            if self._is_pid_running(state.get("pid")):
                return None
            if sys.platform == "win32" and self._is_d2r_running_windows():
                return None
        pid = state.get("profile_id")
        stash_source = state.get("stash_source")
        selected_char = state.get("selected_char")
        if pid:
            self._sync_live_to_profile(pid, stash_source=stash_source, selected_char=selected_char)
            if pid not in ("solo", "solo_expedition"):
                try:
                    marker = os.path.join(self.profile_dir_for(pid), ".crash_recovered")
                    with open(marker, "w", encoding="utf-8") as mf:
                        mf.write(datetime.datetime.now(datetime.timezone.utc).isoformat())
                except Exception:
                    pass
        if state.get("prev_toml_overrides") or state.get("prev_settings_overrides"):
            self.restore_launch_rules(state)
        else:
            prev_port = state.get("prev_game_port")
            if isinstance(prev_port, int) and prev_port > 0:
                self.set_d2rloader_game_port(prev_port)
        self._restore_d2rl_state()
        os.remove(self.active_profile_path)
        if pid and (pid != "solo" or selected_char):
            try:
                self._restore_solo_to_live()
            except Exception:
                pass
        return pid

    # Alias for clarity in callers & tests
    recover_dirty_profile = recover_if_dirty

    def _stash_dir_for(self, stash_source: Optional[str], profile_id: str) -> str:
        if stash_source == "_global_stash" or (stash_source is None and profile_id == "solo"):
            os.makedirs(self.global_stash_dir, exist_ok=True)
            return self.global_stash_dir
        return self.profile_dir_for(stash_source or profile_id)

    def capture_global_keybinds(self, source_dirs: Optional[List[str]] = None) -> Dict[str, bool]:
        """
        Capture the player's most recently modified D2R keyboard (.key/.keyo) and controller (.ctl/.ctlo)
        binding files into <data_dir>/global_keybinds.{key,ctl} so new campaigns and drop-in characters
        automatically inherit them.
        """
        if source_dirs is None:
            dirs: List[str] = []
            live_dir = (self.config.get("d2r_save_dir") or "").strip()
            if live_dir and os.path.isdir(live_dir):
                dirs.append(live_dir)
                # Fall back to vanilla Saved Games/Diablo II Resurrected/ if no global template exists yet
                if not os.path.isfile(self.global_keybinds_key) or not os.path.isfile(self.global_keybinds_ctl):
                    parent_mods = os.path.dirname(live_dir)
                    if os.path.basename(parent_mods).lower() == "mods":
                        vanilla_dir = os.path.dirname(parent_mods)
                        if os.path.isdir(vanilla_dir):
                            dirs.append(vanilla_dir)
        else:
            dirs = [d for d in source_dirs if d and os.path.isdir(d)]

        captured = {"key": False, "ctl": False}
        for kind, exts, dst in (
            ("key", (".key", ".keyo"), self.global_keybinds_key),
            ("ctl", (".ctl", ".ctlo"), self.global_keybinds_ctl),
        ):
            best_path = None
            best_mtime = os.path.getmtime(dst) if os.path.isfile(dst) else -1.0
            for d in dirs:
                try:
                    entries = os.listdir(d)
                except OSError:
                    continue
                for fn in entries:
                    if not fn.lower().endswith(exts):
                        continue
                    fp = os.path.join(d, fn)
                    try:
                        st = os.stat(fp)
                    except OSError:
                        continue
                    if st.st_size <= 0:
                        continue
                    if st.st_mtime > best_mtime:
                        best_mtime = st.st_mtime
                        best_path = fp
            if best_path:
                shutil.copy2(best_path, dst)
                captured[kind] = True
        return captured

    def seed_char_keybinds(self, dest_dir: str, char_name: str, overwrite: bool = False) -> Dict[str, bool]:
        """Seed <char_name>.key/.keyo and .ctl/.ctlo files from the player's global keybinds."""
        clean = (char_name or "").strip()[:15]
        if not clean or not os.path.isdir(dest_dir):
            return {"key": False, "ctl": False}
        if not os.path.isfile(self.global_keybinds_key) or not os.path.isfile(self.global_keybinds_ctl):
            self.capture_global_keybinds()

        seeded = {"key": False, "ctl": False}
        for kind, src, targets in (
            ("key", self.global_keybinds_key, (f"{clean}.key", f"{clean}0.keyo")),
            ("ctl", self.global_keybinds_ctl, (f"{clean}.ctl", f"{clean}0.ctlo")),
        ):
            if not os.path.isfile(src):
                continue
            for fn in targets:
                dst = os.path.join(dest_dir, fn)
                if overwrite or not os.path.isfile(dst):
                    shutil.copy2(src, dst)
                    seeded[kind] = True
        return seeded

    def _backup_d2s_files(
        self,
        directory: str,
        reason: str = "swap",
        only_stem: Optional[str] = None,
        max_backups: int = 50,
    ) -> int:
        """
        Snapshot .d2s files from `directory` into profiles/_backups/ before any overwrite/delete.
        Deduplicates by (char_name, sha256) so unchanged saves never spam disk, and prunes to `max_backups`.
        """
        if not directory or not os.path.isdir(directory):
            return 0
        os.makedirs(self.backups_dir, exist_ok=True)
        safe_reason = re.sub(r"[^A-Za-z0-9_-]", "", str(reason or "auto"))[:20] or "auto"
        existing_hashes: set = set()
        for bfn in os.listdir(self.backups_dir):
            if bfn.lower().endswith(".d2s"):
                try:
                    existing_hashes.add(_sha256_file(os.path.join(self.backups_dir, bfn)))
                except Exception:
                    pass
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        saved = 0
        only_low = only_stem.strip().lower() if only_stem else None
        for fn in sorted(os.listdir(directory)):
            if not fn.lower().endswith(".d2s"):
                continue
            stem = os.path.splitext(fn)[0]
            if only_low and stem.lower() != only_low:
                continue
            src = os.path.join(directory, fn)
            try:
                digest = _sha256_file(src)
            except Exception:
                continue
            if digest in existing_hashes:
                continue
            safe_stem = re.sub(r"[^A-Za-z0-9_-]", "", stem)[:24] or "Char"
            dst = os.path.join(self.backups_dir, f"{stamp}_{safe_reason}_{safe_stem}_{digest[:8]}.d2s")
            try:
                shutil.copy2(src, dst)
                existing_hashes.add(digest)
                saved += 1
            except Exception:
                pass
        # Prune oldest backups beyond max_backups
        try:
            all_baks = [
                os.path.join(self.backups_dir, f)
                for f in os.listdir(self.backups_dir)
                if f.lower().endswith(".d2s")
            ]
            if len(all_baks) > max_backups:
                all_baks.sort(key=lambda p: os.path.getmtime(p), reverse=True)
                for old_p in all_baks[max_backups:]:
                    try:
                        os.remove(old_p)
                    except Exception:
                        pass
        except Exception:
            pass
        return saved

    def list_save_backups(self) -> List[Dict[str, Any]]:
        """List automatic .d2s safety backups in profiles/_backups/ (newest first)."""
        os.makedirs(self.backups_dir, exist_ok=True)
        gdir = self.config.get("d2r_game_dir")
        out: List[Dict[str, Any]] = []
        for fn in os.listdir(self.backups_dir):
            if not fn.lower().endswith(".d2s"):
                continue
            full = os.path.join(self.backups_dir, fn)
            # Filename format: YYYYMMDD_HHMMSS_<reason>_<CharName>_<hash8>.d2s
            m = re.match(r"^(\d{8}_\d{6})_(pre_[a-z]+|sync_back|live_merge|[A-Za-z0-9-]+)_(.+)_[0-9a-f]{8}\.d2s$", fn, flags=re.I)
            ts_str = m.group(1) if m else ""
            reason = m.group(2) if m else "backup"
            try:
                info = parse_d2s_telemetry(full, d2r_game_dir=gdir)
            except Exception as e:
                info = {"char_name": os.path.splitext(fn)[0], "char_level": 0, "class_name": "?", "char_wp": "?", "error": str(e)}
            info["filename"] = fn
            info["reason"] = reason
            info["backup_stamp"] = ts_str
            info["backup_mtime"] = os.path.getmtime(full)
            out.append(info)
        out.sort(key=lambda x: -float(x.get("backup_mtime", 0)))
        return out

    def restore_save_backup(self, filename: str, target: str = "solo") -> Dict[str, Any]:
        """Restore a .d2s snapshot from profiles/_backups/ into Solo (or Solo Expedition)."""
        clean_fn = os.path.basename(str(filename or "").strip())
        if not clean_fn or not clean_fn.lower().endswith(".d2s"):
            raise ValueError("Invalid backup filename.")
        src = os.path.join(self.backups_dir, clean_fn)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"Backup '{clean_fn}' not found.")

        gdir = self.config.get("d2r_game_dir")
        info = parse_d2s_telemetry(src, d2r_game_dir=gdir)
        char_name = re.sub(r"[^A-Za-z0-9_-]", "", str(info.get("char_name") or "").strip())[:15]
        if not char_name:
            raise ValueError("Could not read character name from backup file.")

        effective_target = self.active_solo_profile_id() if target == "solo" else target
        dst_dir = self.profile_dir_for(effective_target)
        # Back up any existing save of the same name before overwriting
        self._backup_d2s_files(dst_dir, reason="pre_restore", only_stem=char_name)
        dst = os.path.join(dst_dir, f"{char_name}.d2s")
        shutil.copy2(src, dst)
        if effective_target == "solo":
            try:
                from mod_builder.char_manager import strip_summoning_stone_file
                strip_summoning_stone_file(dst)
            except Exception:
                pass
        self.seed_char_keybinds(dst_dir, char_name, overwrite=False)

        # Keep live_dir in sync if standard solo is currently live
        live_dir = self.config.get("d2r_save_dir") or ""
        if effective_target == "solo" and live_dir and os.path.isdir(live_dir) and self._is_solo_live():
            self._backup_d2s_files(live_dir, reason="pre_restore", only_stem=char_name)
            shutil.copy2(dst, os.path.join(live_dir, f"{char_name}.d2s"))

        res = parse_d2s_telemetry(dst, d2r_game_dir=gdir)
        res["restored_to"] = effective_target
        return res

    def _sync_newer_live_to_solo(self) -> int:
        """
        When no campaign is swapped in (active_profile.json absent), merge any newer or newly-created
        saves in live_dir back into profiles/solo/ (and _global_stash) so playing directly via
        D2RLoader.exe outside the Launcher can NEVER be overwritten by stale profile copies.
        """
        if os.path.isfile(self.active_profile_path):
            return 0
        live_dir = self.config.get("d2r_save_dir") or ""
        if not live_dir or not os.path.isdir(live_dir):
            return 0
        solo_dir = self.profile_dir_for("solo")
        os.makedirs(self.global_stash_dir, exist_ok=True)
        synced = 0
        # 1. Sync any .d2s in live_dir that is missing from solo_dir OR strictly newer than solo_dir
        updated_stems: set = set()
        for fn in os.listdir(live_dir):
            if not fn.lower().endswith(".d2s"):
                continue
            src = os.path.join(live_dir, fn)
            dst = os.path.join(solo_dir, fn)
            try:
                src_mtime = os.path.getmtime(src)
                dst_mtime = os.path.getmtime(dst) if os.path.isfile(dst) else -1.0
            except OSError:
                continue
            if (not os.path.isfile(dst)) or (src_mtime > dst_mtime + 0.5):
                if os.path.isfile(dst):
                    self._backup_d2s_files(solo_dir, reason="live_merge", only_stem=os.path.splitext(fn)[0])
                shutil.copy2(src, dst)
                updated_stems.add(os.path.splitext(fn)[0].lower())
                synced += 1
        # Copy matching sidecars for any updated/new character
        if updated_stems:
            for fn in os.listdir(live_dir):
                if _is_char_file(fn) and not fn.lower().endswith(".d2s"):
                    stem = os.path.splitext(fn)[0].lower()
                    # Also handle <Name>0.keyo / <Name>0.ctlo
                    if stem in updated_stems or (stem.endswith("0") and stem[:-1] in updated_stems):
                        shutil.copy2(os.path.join(live_dir, fn), os.path.join(solo_dir, fn))
        # 2. Sync newer .d2i shared stash into _global_stash
        for fn in os.listdir(live_dir):
            if not _is_stash_file(fn):
                continue
            src = os.path.join(live_dir, fn)
            dst = os.path.join(self.global_stash_dir, fn)
            try:
                if (not os.path.isfile(dst)) or (os.path.getmtime(src) > os.path.getmtime(dst) + 0.5):
                    shutil.copy2(src, dst)
                    synced += 1
            except OSError:
                pass
        return synced

    def _sync_live_to_profile(
        self,
        profile_id: str,
        stash_source: Optional[str] = None,
        selected_char: Optional[str] = None,
    ) -> int:
        live_dir = self.config["d2r_save_dir"]
        pdir = self.profile_dir_for(profile_id)
        sdir = self._stash_dir_for(stash_source, profile_id)
        if not os.path.isdir(live_dir):
            return 0
        self.capture_global_keybinds([live_dir])
        self._backup_d2s_files(pdir, reason="sync_back", only_stem=selected_char or None)
        # Sync character files (.d2s/.key/.keyo/.ma*/.ctl/.ctlo) -> profile dir.
        # When selected_char was mounted in isolation, ONLY replace that character's files
        # so all other characters in the profile remain intact.
        for fn in os.listdir(pdir):
            if selected_char:
                if _char_file_matches(fn, selected_char):
                    os.remove(os.path.join(pdir, fn))
            elif _is_char_file(fn):
                os.remove(os.path.join(pdir, fn))
        # Sync shared stash files (.d2i) -> stash_source dir (_global_stash or campaign-<id>)
        for fn in os.listdir(sdir):
            if _is_stash_file(fn):
                os.remove(os.path.join(sdir, fn))
        count = 0
        for fn in os.listdir(live_dir):
            if _is_char_file(fn):
                shutil.copy2(os.path.join(live_dir, fn), os.path.join(pdir, fn))
                count += 1
            elif _is_stash_file(fn):
                shutil.copy2(os.path.join(live_dir, fn), os.path.join(sdir, fn))
                count += 1
        return count

    def swap_to_profile(
        self,
        target: str,
        shared_stash: bool = False,
        selected_char: Optional[str] = None,
    ) -> str:
        """
        Crash-safe swap: recover any dirty profile, clear live save files (preserving Settings.json),
        copy target character files (or ONLY `selected_char` when specified for foolproof Co-Op launch)
        + routed Shared Stash (.d2i from _global_stash when solo or shared_stash=True, else
        campaign-local isolated stash), and write active_profile.json lockfile.
        """
        self.migrate_initial_solo_saves()
        self._migrate_global_stash()
        recovered_pid = self.recover_if_dirty()
        # Preserve any solo progress played outside the Launcher before clearing live_dir
        # (only when we did NOT just recover a crashed campaign session still sitting in live_dir)
        if not recovered_pid:
            self._sync_newer_live_to_solo()

        pid = self.profile_id_for(target)
        pdir = self.profile_dir_for(pid)
        use_global_stash = (pid == "solo") or bool(shared_stash)
        stash_source = "_global_stash" if use_global_stash else pid
        sdir = self._stash_dir_for(stash_source, pid)

        live_dir = self.config["d2r_save_dir"]
        os.makedirs(live_dir, exist_ok=True)
        # Rolling safety backup of any .d2s in live_dir before clearing it
        self._backup_d2s_files(live_dir, reason="pre_swap")

        for fn in os.listdir(live_dir):
            if _is_save_file(fn):
                os.remove(os.path.join(live_dir, fn))

        # Ensure mounted character(s) inherit global keybindings if missing its own
        for fn in os.listdir(pdir):
            if fn.lower().endswith(".d2s"):
                if selected_char and not _char_file_matches(fn, selected_char):
                    continue
                self.seed_char_keybinds(pdir, os.path.splitext(fn)[0])

        for fn in os.listdir(pdir):
            if selected_char:
                if _char_file_matches(fn, selected_char):
                    shutil.copy2(os.path.join(pdir, fn), os.path.join(live_dir, fn))
            elif _is_char_file(fn):
                shutil.copy2(os.path.join(pdir, fn), os.path.join(live_dir, fn))

        for fn in os.listdir(sdir):
            if _is_stash_file(fn):
                shutil.copy2(os.path.join(sdir, fn), os.path.join(live_dir, fn))

        lock_payload: Dict[str, Any] = {
            "profile_id": pid,
            "stash_source": stash_source,
            "switched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "pid": os.getpid(),
        }
        if selected_char:
            lock_payload["selected_char"] = selected_char
        self._save_json(self.active_profile_path, lock_payload)
        return pid

    def _restore_solo_to_live(self) -> int:
        """Restore profiles/solo/ characters + _global_stash .d2i into the live D2R save dir."""
        self._migrate_global_stash()
        live_dir = self.config["d2r_save_dir"]
        solo_dir = self.profile_dir_for("solo")
        os.makedirs(live_dir, exist_ok=True)
        for fn in os.listdir(live_dir):
            if _is_save_file(fn):
                os.remove(os.path.join(live_dir, fn))
        copied = 0
        for fn in os.listdir(solo_dir):
            if _is_char_file(fn):
                shutil.copy2(os.path.join(solo_dir, fn), os.path.join(live_dir, fn))
                copied += 1
        for fn in os.listdir(self.global_stash_dir):
            if _is_stash_file(fn):
                shutil.copy2(os.path.join(self.global_stash_dir, fn), os.path.join(live_dir, fn))
                copied += 1
        return copied

    def sync_back_active_profile(self) -> Optional[str]:
        """Sync live saves back to the active profile (+ stash_source) and clear active_profile.json."""
        if not os.path.isfile(self.active_profile_path):
            return None
        state = self._load_json(self.active_profile_path, {})
        pid = state.get("profile_id")
        stash_source = state.get("stash_source")
        selected_char = state.get("selected_char")
        if pid:
            self._sync_live_to_profile(pid, stash_source=stash_source, selected_char=selected_char)
        os.remove(self.active_profile_path)
        return pid

    def get_selected_char(self, campaign_id: str) -> str:
        m = self.config.get("selected_chars")
        if isinstance(m, dict):
            return str(m.get(campaign_id) or "").strip()
        return ""

    def set_selected_char(self, campaign_id: str, char_name: str) -> str:
        clean = str(char_name or "").strip()
        m = self.config.get("selected_chars")
        if not isinstance(m, dict):
            m = {}
        if clean:
            m[campaign_id] = clean
        else:
            m.pop(campaign_id, None)
        self.config["selected_chars"] = m
        self._save_json(self.config_path, self.config)
        return clean

    def resolve_launch_char(self, target: str, selected_char: Optional[str] = None) -> Optional[str]:
        """
        Resolve the exact character name to mount for a Co-Op launch.
        Returns None for Solo launches (mounts full solo roster) or when no valid character is selected.
        Auto-selects when the target profile has exactly 1 character.
        """
        if not target or target == "solo":
            return None
        chars = self.list_profile_chars(target)
        valid_by_lower = {
            str(c.get("char_name") or "").strip().lower(): str(c.get("char_name") or "").strip()
            for c in chars
            if str(c.get("char_name") or "").strip()
        }
        if not valid_by_lower:
            return None
        for cand in (selected_char, self.get_selected_char(target)):
            if cand:
                hit = valid_by_lower.get(str(cand).strip().lower())
                if hit:
                    return hit
        if len(valid_by_lower) == 1:
            return next(iter(valid_by_lower.values()))
        return None

    def list_profile_chars(self, target: str) -> List[Dict[str, Any]]:
        """List all .d2s characters (with telemetry & build summary) in a profile."""
        pid, _ = self.resolve_profile_for_target(target)
        if pid == "solo":
            self.migrate_initial_solo_saves()
            self._sync_newer_live_to_solo()
        pdir = self.profile_dir_for(pid)
        gdir = self.config.get("d2r_game_dir")
        chars = []
        for fn in sorted(os.listdir(pdir)):
            if fn.lower().endswith(".d2s"):
                full = os.path.join(pdir, fn)
                try:
                    chars.append(parse_d2s_telemetry(full, d2r_game_dir=gdir))
                except Exception as e:
                    chars.append({"char_name": os.path.splitext(fn)[0], "error": str(e), "path": full})
        chars.sort(key=lambda c: -float(c.get("mtime", 0)))
        return chars

    def list_importable_chars(self, campaign_id: str) -> List[Dict[str, Any]]:
        """
        Scan Solo, Live D2R saves, and other Campaign profiles for existing .d2s characters
        that are not yet present in `campaign_id`, so a player can 1-click import them.
        """
        target_dir = self.profile_dir_for(campaign_id)
        existing_names = {
            os.path.splitext(f)[0].lower()
            for f in os.listdir(target_dir)
            if f.lower().endswith(".d2s")
        }
        gdir = self.config.get("d2r_game_dir")

        sources: List[Tuple[str, str]] = []
        live_dir = self.config.get("d2r_save_dir") or ""
        if live_dir and os.path.isdir(live_dir):
            sources.append(("Live Saves", live_dir))
        solo_dir = os.path.join(self.profiles_dir, "solo")
        if os.path.isdir(solo_dir):
            sources.append(("Solo", solo_dir))
        solo_exp_dir = os.path.join(self.profiles_dir, "solo_expedition")
        if os.path.isdir(solo_exp_dir):
            sources.append(("Solo (Expedition)", solo_exp_dir))
        if os.path.isdir(self.profiles_dir):
            target_pid = self.profile_id_for(campaign_id)
            for entry in sorted(os.listdir(self.profiles_dir)):
                if entry in ("solo", "solo_expedition", "_global_stash", "_backups", target_pid):
                    continue
                cdir = os.path.join(self.profiles_dir, entry)
                if os.path.isdir(cdir):
                    label = entry.replace("campaign-", "Campaign: ")
                    sources.append((label, cdir))

        seen_paths: set = set()
        seen_names: set = set()
        out: List[Dict[str, Any]] = []
        for label, sdir in sources:
            for fn in sorted(os.listdir(sdir)):
                if not fn.lower().endswith(".d2s"):
                    continue
                stem = os.path.splitext(fn)[0].lower()
                if stem in existing_names or stem in seen_names:
                    continue
                full = os.path.abspath(os.path.join(sdir, fn))
                if full in seen_paths or not os.path.isfile(full):
                    continue
                seen_paths.add(full)
                seen_names.add(stem)
                try:
                    info = parse_d2s_telemetry(full, d2r_game_dir=gdir)
                    info["source_label"] = label
                    info["source_path"] = full
                    out.append(info)
                except Exception:
                    continue
        out.sort(key=lambda c: -float(c.get("mtime", 0)))
        return out

    def import_char_to_campaign(self, campaign_id: str, source_path: str, respec: bool = False) -> Dict[str, Any]:
        """
        Copy an existing .d2s (and its sidecar .key/.ma*/.ctl files) from Solo, Live saves,
        or another campaign profile into `campaign_id`, optionally refunding all stats & skills.
        """
        abs_src = os.path.abspath(source_path or "")
        if not abs_src.lower().endswith(".d2s") or not os.path.isfile(abs_src):
            raise FileNotFoundError(f"Character save not found: {source_path}")

        allowed_roots = [os.path.abspath(self.profiles_dir)]
        live_dir = self.config.get("d2r_save_dir") or ""
        if live_dir:
            allowed_roots.append(os.path.abspath(live_dir))
        if not any(abs_src.startswith(r + os.sep) or os.path.dirname(abs_src) == r for r in allowed_roots):
            raise ValueError("Source character must reside inside D2R saves or CastaliaHub profiles.")

        # Enforce Pilgrimage rule: no importing outside characters into Pilgrimage campaigns
        try:
            camp = self.get_campaign(campaign_id)
            if str(camp.get("campaign_mode") or "pilgrimage") == "pilgrimage":
                raise ValueError("Importing existing characters is disabled in Pilgrimage campaigns.")
        except ValueError:
            raise
        except Exception:
            pass

        target_dir = self.profile_dir_for(campaign_id)
        src_dir = os.path.dirname(abs_src)
        base_name = os.path.basename(abs_src)
        stem = os.path.splitext(base_name)[0].lower()
        for fname in os.listdir(src_dir):
            if os.path.splitext(fname)[0].lower() == stem:
                fpath = os.path.join(src_dir, fname)
                if os.path.isfile(fpath):
                    shutil.copy2(fpath, os.path.join(target_dir, fname))

        dst_d2s = os.path.join(target_dir, base_name)
        if respec:
            from mod_builder.char_manager import configure_character_d2s
            configure_character_d2s(dst_d2s, reset_skills=True, reset_stats=True, reroll_seed=False)
        return parse_d2s_telemetry(dst_d2s, d2r_game_dir=self.config.get("d2r_game_dir"))

    def respec_profile_char(self, target: str, char_name: str, reset_stats: bool = True) -> Dict[str, Any]:
        """Launcher-level respec: refund all skill points (and optionally stat points) on a profile .d2s."""
        from mod_builder.char_manager import configure_character_d2s
        effective_target, _ = self.resolve_profile_for_target(target)
        pdir = self.profile_dir_for(effective_target)
        low_target = f"{char_name.strip().lower()}.d2s"
        match = next((f for f in os.listdir(pdir) if f.lower() == low_target), None)
        if not match:
            raise FileNotFoundError(f"Character '{char_name}' not found in profile '{effective_target}'.")
        dst_d2s = os.path.join(pdir, match)
        self._backup_d2s_files(pdir, reason="pre_respec", only_stem=os.path.splitext(match)[0])
        configure_character_d2s(dst_d2s, reset_skills=True, reset_stats=bool(reset_stats), reroll_seed=False)
        # Keep live save folder in sync if standard solo is currently live
        if effective_target == "solo" and self._is_solo_live():
            live_dir = self.config.get("d2r_save_dir") or ""
            live_copy = os.path.join(live_dir, match)
            if live_dir and os.path.isfile(live_copy):
                shutil.copy2(dst_d2s, live_copy)
        return parse_d2s_telemetry(dst_d2s, d2r_game_dir=self.config.get("d2r_game_dir"))

    @staticmethod
    def suggest_solo_clone_name(char_name: str) -> str:
        """Build a valid D2R (<=15 char) temp solo clone name like '<Name>_Solo'."""
        raw = re.sub(r"[_-]solo$", "", str(char_name or "").strip(), flags=re.I)
        base = re.sub(r"[^A-Za-z]", "", raw)[:10] or "Hero"
        return f"{base}_Solo"

    def _is_solo_live(self) -> bool:
        """True if live d2r_save_dir currently holds the solo profile (not a swapped-in campaign)."""
        if not os.path.isfile(self.active_profile_path):
            return True
        ap = self._load_json(self.active_profile_path, {})
        return str(ap.get("profile_id") or "solo") == "solo"

    def clone_campaign_char_to_solo(
        self,
        campaign_id: str,
        char_name: str,
        new_name: Optional[str] = None,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        One-way read-only clone of a campaign character into profiles/solo/ with a renamed
        in-game character name (default '<Name>_Solo') so the player knows it is a temporary
        solo copy and the campaign .d2s / Pilgrimage SHA-256 remains 100% untouched.
        """
        import struct
        from mod_builder.char_manager import (
            calc_d2s_checksum,
            grant_completed_act_waypoints,
            set_name_and_class,
            strip_summoning_stone,
        )

        src_dir = self.profile_dir_for(campaign_id)
        low_src = f"{char_name.strip().lower()}.d2s"
        match = next((f for f in os.listdir(src_dir) if f.lower() == low_src), None)
        if not match:
            raise FileNotFoundError(f"Character '{char_name}' not found in campaign profile '{campaign_id}'.")
        src_d2s = os.path.join(src_dir, match)
        src_stem = os.path.splitext(match)[0]

        clean_new = re.sub(r"[^A-Za-z_-]", "", (new_name or "").strip())[:15]
        if not clean_new:
            clean_new = self.suggest_solo_clone_name(src_stem)

        solo_dir = self.profile_dir_for("solo")
        existing = next((f for f in os.listdir(solo_dir) if f.lower() == f"{clean_new.lower()}.d2s"), None)
        if existing and not overwrite:
            raise FileExistsError(f"Solo character '{clean_new}' already exists.")

        with open(src_d2s, "rb") as f:
            raw = bytearray(f.read())
        set_name_and_class(raw, clean_new)
        strip_summoning_stone(raw)
        wps_granted = grant_completed_act_waypoints(raw)
        struct.pack_into("<I", raw, 12, calc_d2s_checksum(raw))

        dst_d2s = os.path.join(solo_dir, f"{clean_new}.d2s")
        with open(dst_d2s, "wb") as f:
            f.write(raw)

        # Copy non-map sidecars (.key, .ctl) under the new name
        for ext in (".key", ".ctl"):
            side = next((f for f in os.listdir(src_dir) if f.lower() == f"{src_stem.lower()}{ext}"), None)
            if side:
                shutil.copy2(os.path.join(src_dir, side), os.path.join(solo_dir, f"{clean_new}{ext}"))

        # Keep live save folder in sync when solo is currently active
        live_dir = self.config.get("d2r_save_dir") or ""
        if live_dir and os.path.isdir(live_dir) and self._is_solo_live():
            shutil.copy2(dst_d2s, os.path.join(live_dir, f"{clean_new}.d2s"))
            for ext in (".key", ".ctl"):
                sp = os.path.join(solo_dir, f"{clean_new}{ext}")
                if os.path.isfile(sp):
                    shutil.copy2(sp, os.path.join(live_dir, f"{clean_new}{ext}"))

        res = parse_d2s_telemetry(dst_d2s, d2r_game_dir=self.config.get("d2r_game_dir"))
        res["waypoints_granted"] = wps_granted
        return res

    def delete_solo_char(self, char_name: str) -> Dict[str, Any]:
        """Delete a character (and its non-stash sidecars) from profiles/solo/ and live solo saves."""
        clean = os.path.basename(str(char_name or "").strip())
        if not clean:
            raise ValueError("Character name is required.")
        stem_low = clean.lower()
        deletable_exts = CHAR_EXTS + (".d2s.env", ".d2s.bak")

        def _purge_in(directory: str) -> List[str]:
            removed: List[str] = []
            if not directory or not os.path.isdir(directory):
                return removed
            for fn in list(os.listdir(directory)):
                low = fn.lower()
                if any(low == f"{stem_low}{ext}" for ext in deletable_exts):
                    os.remove(os.path.join(directory, fn))
                    removed.append(fn)
            return removed

        active_solo = self.active_solo_profile_id()
        solo_dir = self.profile_dir_for(active_solo)
        self._backup_d2s_files(solo_dir, reason="pre_delete", only_stem=clean)
        removed_solo = _purge_in(solo_dir)
        if not removed_solo:
            raise FileNotFoundError(f"Solo character '{clean}' not found.")

        live_dir = self.config.get("d2r_save_dir") or ""
        if active_solo == "solo" and live_dir and os.path.isdir(live_dir) and self._is_solo_live():
            _purge_in(live_dir)

        return {"deleted": clean, "files_removed": len(removed_solo)}

    @staticmethod
    def has_directory_picker() -> bool:
        if sys.platform == "win32":
            return True
        return any(shutil.which(bin_name) for bin_name in ("zenity", "kdialog", "yad"))

    @staticmethod
    def browse_directory(title: str = "Select Folder", initial_dir: Optional[str] = None) -> Optional[str]:
        """Open a native OS folder picker dialog and return the chosen path (or None if cancelled)."""
        if sys.platform == "win32":
            safe_title = title.replace("'", "''")
            init_part = ""
            if initial_dir and os.path.isdir(initial_dir):
                safe_init = initial_dir.replace("'", "''")
                init_part = f"$f.SelectedPath = '{safe_init}'; "
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$top = New-Object System.Windows.Forms.Form; "
                "$top.TopMost = $true; $top.StartPosition = 'CenterScreen'; "
                "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
                f"$f.Description = '{safe_title}'; "
                f"{init_part}"
                "if ($f.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $f.SelectedPath }; "
                "$top.Dispose()"
            )
            try:
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-STA", "-Command", ps],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                chosen = (res.stdout or "").strip()
                return chosen or None
            except Exception:
                return None

        # Linux: try zenity, kdialog, or yad
        for cmd in (
            ["zenity", "--file-selection", "--directory", f"--title={title}"],
            ["kdialog", "--getexistingdirectory", initial_dir or os.path.expanduser("~"), "--title", title],
            ["yad", "--file-selection", "--directory", f"--title={title}"],
        ):
            if shutil.which(cmd[0]):
                try:
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                    chosen = (res.stdout or "").strip()
                    return chosen or None
                except Exception:
                    return None
        return None

    def detect_public_ip(self) -> str:
        """Detect the host's public IPv4/IPv6 address via our Worker (/api/my-ip) with api.ipify.org fallback."""
        candidates = []
        base = (self.config.get("api_url") or DEFAULT_API_URL).rstrip("/")
        if base and "127.0.0.1" not in base and "localhost" not in base:
            candidates.append(f"{base}/api/my-ip")
        candidates.append("https://api.ipify.org?format=json")
        last_err: Optional[Exception] = None
        for url in candidates:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "CastaliaHub/1.0"})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    ip = str(data.get("ip") or "").strip()
                    if ip and ip not in ("127.0.0.1", "::1"):
                        return ip
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"Could not detect public IP ({last_err or 'offline'}).")

    def test_host_reachability(self, address: Optional[str] = None, timeout: float = 4.0) -> Dict[str, Any]:
        """
        Test whether the configured host address (`host:port`, e.g. playit.gg tunnel)
        accepts TCP connections and optionally returns D2R's 0xAF server greeting.
        """
        raw_addr = (address if address is not None else self.config.get("host_connect_address") or "").strip()
        if not raw_addr:
            return {
                "reachable": False,
                "d2r_greeting": False,
                "address": "",
                "message": "No Host Connect Address configured yet (set your playit.gg IP:port in Settings).",
            }
        just_started = self.ensure_playit_running()
        host, port = self.parse_host_port(raw_addr)
        # If nothing is listening on local port 4000 yet (D2R not launched), bind a brief
        # temporary TCP listener so both router port-forwarding and playit.gg can be verified accurately.
        probe_srv: Optional[socket.socket] = None
        probe_stop = threading.Event()
        try:
            s_probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s_probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s_probe.bind(("0.0.0.0", RESERVED_PUBLIC_PORT))
            s_probe.listen(4)
            s_probe.settimeout(0.3)
            probe_srv = s_probe

            def _accept_probe() -> None:
                while not probe_stop.is_set():
                    try:
                        conn, _ = s_probe.accept()
                        conn.close()
                    except socket.timeout:
                        continue
                    except OSError:
                        break

            threading.Thread(target=_accept_probe, daemon=True).start()
        except OSError:
            probe_srv = None

        attempts = 5 if just_started else 1
        last_exc: Optional[Exception] = None
        try:
            for attempt in range(attempts):
                if just_started:
                    time.sleep(1.2)
                t0 = time.monotonic()
                try:
                    sock = socket.create_connection((host, port), timeout=min(timeout, 2.5) if just_started else timeout)
                    latency_ms = int(round((time.monotonic() - t0) * 1000))
                    d2r_greeting = False
                    try:
                        sock.settimeout(0.8)
                        data = sock.recv(8)
                        if data and data[0] == 0xAF:
                            d2r_greeting = True
                    except socket.timeout:
                        pass
                    finally:
                        sock.close()
                    if d2r_greeting:
                        msg = f"Reachable ({latency_ms} ms) — D2R host server is live and responding!"
                    else:
                        msg = f"TCP port reachable ({latency_ms} ms) — ready to host!"
                    return {
                        "reachable": True,
                        "d2r_greeting": d2r_greeting,
                        "latency_ms": latency_ms,
                        "address": f"{host}:{port}",
                        "message": msg,
                    }
                except Exception as exc:
                    last_exc = exc
        finally:
            probe_stop.set()
            if probe_srv is not None:
                try:
                    probe_srv.close()
                except OSError:
                    pass
        return {
            "reachable": False,
            "d2r_greeting": False,
            "latency_ms": None,
            "address": f"{host}:{port}",
            "message": f"Could not reach {host}:{port} ({last_exc}). Forward TCP port 4000 on your router or run playit.gg.",
        }

    def create_dropin_char(
        self,
        target: str,
        char_name: str,
        class_code: str,
        level: int,
        wp_code: str,
        has_cube: Optional[bool] = None,
        host_progress_b64: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_name = (char_name or "").strip()
        if (
            not re.fullmatch(r"[A-Za-z][A-Za-z_-]{0,13}[A-Za-z]", clean_name)
            or (clean_name.count("-") + clean_name.count("_")) > 1
        ):
            raise ValueError(
                "Invalid D2R character name: must be 2–15 letters only (no numbers or spaces, at most one '-' or '_')."
            )
        camp = None
        is_expedition = False
        if target == "solo":
            is_expedition = self.get_solo_expedition_enabled()
        else:
            try:
                camp = self.get_campaign(target)
                is_expedition = bool(camp.get("expedition_mode"))
            except Exception:
                camp = None
        effective_target, _ = self.resolve_profile_for_target(target, campaign=camp)
        pdir = self.profile_dir_for(effective_target)
        if camp is not None and self.get_token(target, "host_token"):
            existing_d2s = [f for f in os.listdir(pdir) if f.lower().endswith(".d2s")]
            if existing_d2s and str(camp.get("campaign_mode") or "pilgrimage") == "pilgrimage":
                raise ValueError("Pilgrimage Hosts are locked to their original Level 1 character.")
        res = generate_dropin_character(
            pdir,
            char_name,
            class_code,
            level,
            wp_code,
            has_cube=has_cube,
            host_progress_b64=host_progress_b64,
        )
        self.seed_char_keybinds(pdir, clean_name, overwrite=True)
        d2s_path = res.get("d2s_path") or os.path.join(pdir, f"{char_name.strip()[:15]}.d2s")
        gdir = self.config.get("d2r_game_dir") or ""
        if os.path.isfile(d2s_path):
            from mod_builder.char_manager import (
                clear_d2s_items,
                has_normal_cube_quest_flag,
                write_starter_kit_sidecar,
            )
            with open(d2s_path, "rb") as _f:
                _raw = bytearray(_f.read())
            eff_cube = bool(has_cube) if has_cube is not None else has_normal_cube_quest_flag(_raw)
            clear_d2s_items(_raw)
            with open(d2s_path, "wb") as _f:
                _f.write(_raw)
            if gdir and os.path.isdir(gdir):
                sidecar_path = write_starter_kit_sidecar(
                    clean_name,
                    int(level),
                    mod_dir=self._mod_dir(gdir),
                    expedition_mode=is_expedition,
                    has_cube=eff_cube,
                )
                if sidecar_path:
                    res["starter_kit_sidecar"] = sidecar_path
            if is_expedition:
                res["expedition_stone"] = True
            res["has_cube"] = eff_cube
        return res

    # ── Multi-Version Mod Cache (GitHub Releases + SHA-256) ──────────────────

    def list_cached_versions(self) -> List[str]:
        if not os.path.isdir(self.versions_dir):
            return []
        vers = [d.lstrip("v") for d in sorted(os.listdir(self.versions_dir)) if os.path.isdir(os.path.join(self.versions_dir, d))]
        return vers

    def list_github_releases(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """Fetch published Castalia releases from GitHub Releases API (5-min in-memory cache + local fallback)."""
        now = time.time()
        cached = getattr(self, "_releases_cache", None)
        if not force_refresh and cached and (now - cached[0]) < 300:
            return cached[1]
        url = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=50"
        req = urllib.request.Request(url, headers={"User-Agent": "CastaliaHub/1.0", "Accept": "application/vnd.github+json"})
        releases: List[Dict[str, Any]] = []
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                for rel in json.loads(resp.read().decode()):
                    if rel.get("draft"):
                        continue
                    tag = rel.get("tag_name", "")
                    ver = tag.lstrip("v")
                    zip_url = None
                    sha_url = None
                    launcher_zip_url = None
                    launcher_sha_url = None
                    for a in rel.get("assets", []):
                        aname = a.get("name", "")
                        if aname.startswith("castalia-v") and aname.endswith(".zip"):
                            zip_url = a["browser_download_url"]
                        elif aname.startswith("castalia-v") and aname.endswith(".sha256"):
                            sha_url = a["browser_download_url"]
                        elif aname == "castalia-launcher-win64.zip":
                            launcher_zip_url = a["browser_download_url"]
                        elif aname == "castalia-launcher-win64.zip.sha256":
                            launcher_sha_url = a["browser_download_url"]
                    releases.append({
                        "version": ver,
                        "tag": tag,
                        "published_at": rel.get("published_at", ""),
                        "body": (rel.get("body") or "").strip(),
                        "html_url": rel.get("html_url", ""),
                        "zip_url": zip_url,
                        "sha_url": sha_url,
                        "launcher_zip_url": launcher_zip_url,
                        "launcher_sha_url": launcher_sha_url,
                        "cached": os.path.isdir(os.path.join(self.versions_dir, tag)),
                    })
        except Exception:
            pass

        # Include local dev/installed version if not yet in GitHub Releases
        local_cfg = self._load_json(os.path.join(REPO_ROOT, "tools", "mod_builder", "mod_config.json"), {})
        local_ver = local_cfg.get("version")
        if local_ver and not any(r["version"] == local_ver for r in releases):
            releases.insert(0, {
                "version": local_ver,
                "tag": f"v{local_ver}",
                "published_at": "local-dev",
                "body": "",
                "html_url": f"https://github.com/{GITHUB_REPO}/releases",
                "zip_url": None,
                "sha_url": None,
                "cached": True,
            })
        if releases:
            self._releases_cache = (now, releases)
        return releases

    def mark_notes_seen(self, version: str) -> Dict[str, Any]:
        ver = str(version or "").strip().lstrip("v")
        if ver:
            self.config["last_seen_notes_version"] = ver
            self._save_json(self.config_path, self.config)
        return {"ok": True, "last_seen_notes_version": self.config.get("last_seen_notes_version", "")}

    def get_release_notes_delta(
        self,
        from_ver: Optional[str] = None,
        to_ver: Optional[str] = None,
    ) -> Dict[str, Any]:
        from .release_notes import compute_delta_releases
        releases = self.list_github_releases()
        delta = compute_delta_releases(releases, from_ver=from_ver, to_ver=to_ver)
        return {
            "from_version": (from_ver or "").lstrip("v"),
            "to_version": (to_ver or "").lstrip("v"),
            "count": len(delta),
            "releases": delta,
        }

    def delete_cached_version(self, version: str) -> bool:
        tag = f"v{version.lstrip('v')}"
        vdir = os.path.join(self.versions_dir, tag)
        if os.path.isdir(vdir):
            shutil.rmtree(vdir)
            return True
        return False

    @staticmethod
    def _semver_tuple(ver: Optional[str]) -> Tuple[int, ...]:
        if not ver:
            return (0, 0, 0)
        parts = []
        for token in str(ver).strip().lstrip("v").split("."):
            digits = ""
            for ch in token:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts)

    def get_launcher_update_info(self, app_root: Optional[str] = None, force_refresh: bool = False) -> Dict[str, Any]:
        """Check whether a newer castalia-launcher-win64.zip is published on GitHub Releases."""
        root = os.path.abspath(app_root or REPO_ROOT)
        is_git_checkout = os.path.isdir(os.path.join(root, ".git"))
        ver_meta = self._load_json(os.path.join(root, "launcher_version.json"), {})
        current_ver = str(ver_meta.get("version") or "").strip().lstrip("v")
        if not current_ver:
            mod_cfg = self._load_json(os.path.join(root, "tools", "mod_builder", "mod_config.json"), {})
            current_ver = str(mod_cfg.get("version") or "0.0.0").strip().lstrip("v")

        latest_rel = None
        for rel in self.list_github_releases(force_refresh=force_refresh):
            if rel.get("launcher_zip_url"):
                if latest_rel is None or self._semver_tuple(rel.get("version")) > self._semver_tuple(latest_rel.get("version")):
                    latest_rel = rel

        latest_ver = str(latest_rel.get("version") or "").lstrip("v") if latest_rel else current_ver
        available = (
            (not is_git_checkout)
            and bool(latest_rel)
            and self._semver_tuple(latest_ver) > self._semver_tuple(current_ver)
        )
        return {
            "supported": not is_git_checkout,
            "current_version": current_ver,
            "latest_version": latest_ver,
            "available": available,
            "tag": latest_rel.get("tag") if latest_rel else None,
            "zip_url": latest_rel.get("launcher_zip_url") if latest_rel else None,
            "sha_url": latest_rel.get("launcher_sha_url") if latest_rel else None,
        }

    def apply_launcher_update(
        self,
        app_root: Optional[str] = None,
        zip_url: Optional[str] = None,
        sha_url: Optional[str] = None,
        target_version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Download and verify castalia-launcher-win64.zip from GitHub Releases and update the
        installed plain-text launcher `app/` tree in place. Refuses to overwrite a git checkout.
        """
        root = os.path.abspath(app_root or REPO_ROOT)
        if os.path.isdir(os.path.join(root, ".git")):
            raise RuntimeError("Self-update is disabled in git development checkouts.")

        if not zip_url:
            info = self.get_launcher_update_info(app_root=root, force_refresh=True)
            if not info.get("available") or not info.get("zip_url"):
                return {"updated": False, "reason": "already_up_to_date", "version": info.get("current_version")}
            zip_url = info["zip_url"]
            sha_url = info.get("sha_url")
            target_version = info.get("latest_version")

        tmp_zip = os.path.join(self.versions_dir, "castalia-launcher-update.zip.tmp")
        stage_dir = os.path.join(self.versions_dir, "_launcher_update_stage")
        if os.path.isdir(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)
        try:
            urllib.request.urlretrieve(zip_url, tmp_zip)
            if sha_url:
                with urllib.request.urlopen(sha_url, timeout=10) as sr:
                    expected_sha = sr.read().decode("utf-8").strip().split()[0].lower()
                actual_sha = _sha256_file(tmp_zip).lower()
                if actual_sha != expected_sha:
                    raise RuntimeError("SHA-256 mismatch for castalia-launcher-win64.zip!")

            os.makedirs(stage_dir, exist_ok=True)
            real_stage = os.path.realpath(stage_dir)
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                for member in zf.infolist():
                    dest = os.path.realpath(os.path.join(real_stage, member.filename))
                    if not (dest == real_stage or dest.startswith(real_stage + os.sep)):
                        raise RuntimeError(f"Unsafe zip entry in launcher archive: {member.filename}")
                zf.extractall(real_stage)

            staged_app = os.path.join(real_stage, "app")
            if not os.path.isfile(os.path.join(staged_app, "bin", "d2r-launcher")):
                raise RuntimeError("Downloaded launcher archive is missing app/bin/d2r-launcher.")

            # Copy updated plain-text launcher scripts & static UI assets into installed app_root
            for dirpath, dirnames, filenames in os.walk(staged_app):
                rel_dir = os.path.relpath(dirpath, staged_app)
                dst_dir = root if rel_dir == "." else os.path.join(root, rel_dir)
                os.makedirs(dst_dir, exist_ok=True)
                for fn in filenames:
                    shutil.copy2(os.path.join(dirpath, fn), os.path.join(dst_dir, fn))

            # Clear stale __pycache__ so the restarted process compiles fresh bytecode
            for dirpath, dirnames, _ in os.walk(root):
                if "__pycache__" in dirnames:
                    shutil.rmtree(os.path.join(dirpath, "__pycache__"), ignore_errors=True)

            if target_version:
                ver_file = os.path.join(root, "launcher_version.json")
                if not os.path.isfile(ver_file):
                    self._save_json(ver_file, {"version": str(target_version).lstrip("v")})

            return {"updated": True, "version": str(target_version or "").lstrip("v"), "app_root": root}
        finally:
            if os.path.isfile(tmp_zip):
                try:
                    os.remove(tmp_zip)
                except OSError:
                    pass
            if os.path.isdir(stage_dir):
                shutil.rmtree(stage_dir, ignore_errors=True)

    def verify_mod_integrity(self, version: str) -> Tuple[bool, List[str]]:
        """
        Verify `<D2R>/mods/castalia/` against the official release manifest (or cached release dir
        for pre-manifest versions). Returns `(ok, mismatches)`.
        """
        ver = str(version or "").lstrip("v")
        tag = f"v{ver}" if ver else ""
        game_dir = self.config.get("d2r_game_dir") or ""
        live_mod_dir = self._mod_dir(game_dir)
        cache_mod_dir = os.path.join(self.versions_dir, tag, "mods", "castalia") if tag else None
        return verify_mod_directory(
            live_mod_dir,
            cache_mod_dir=cache_mod_dir,
            version=ver,
            mod_name=self.mod_name,
        )

    def ensure_version_installed(self, version: str, active_target: Optional[str] = None) -> str:
        """
        Ensure <D2R>/mods/castalia/castalia.mpq matches `version` byte-for-byte.
        Uses local versions/vX.Y.Z cache or downloads from GitHub Releases with SHA-256 check.
        In --dev mode (mods/castalia-dev), never overwrites local dev files.
        """
        if self.is_dev_mode:
            return "dev_local"
        ver = version.lstrip("v")
        tag = f"v{ver}"
        game_dir = self.config["d2r_game_dir"]
        mod_mpq = self._mod_mpq_dir(game_dir)
        ver_json = os.path.join(mod_mpq, "castalia_version.json")
        cache_dir = os.path.join(self.versions_dir, tag)
        cache_mpq = os.path.join(cache_dir, "mods", "castalia", "castalia.mpq")
        healed = False
        if os.path.isfile(ver_json) and self._load_json(ver_json, {}).get("version") == ver:
            ok, mismatches = self.verify_mod_integrity(ver)
            if ok:
                return f"already_installed:{ver}"
            sample = ", ".join(mismatches[:5])
            extra = f" (+{len(mismatches) - 5} more)" if len(mismatches) > 5 else ""
            print(f"[CastaliaHub] Mod integrity mismatch for {tag} ({sample}{extra}); auto-healing from official release...")
            healed = True
        if not os.path.isdir(cache_mpq):
            try:
                rels = self.list_github_releases()
                match = next((r for r in rels if r["version"] == ver and r.get("zip_url")), None)
                if not match:
                    if healed and os.path.isdir(mod_mpq):
                        # Offline or unpublished version (e.g. unit test / pre-release): keep existing install
                        return f"already_installed:{ver}"
                    raise RuntimeError(f"Castalia {tag} is not installed locally and no GitHub Release zip was found.")
                tmp_zip = os.path.join(self.versions_dir, f"castalia-{tag}.zip.tmp")
                urllib.request.urlretrieve(match["zip_url"], tmp_zip)
                if match.get("sha_url"):
                    with urllib.request.urlopen(match["sha_url"], timeout=10) as sr:
                        expected_sha = sr.read().decode().strip().split()[0]
                    h = hashlib.sha256()
                    with open(tmp_zip, "rb") as zf:
                        for chunk in iter(lambda: zf.read(1024 * 1024), b""):
                            h.update(chunk)
                    if h.hexdigest() != expected_sha:
                        os.remove(tmp_zip)
                        raise RuntimeError(f"SHA-256 mismatch for castalia-{tag}.zip!")
                os.makedirs(cache_dir, exist_ok=True)
                real_cache = os.path.realpath(cache_dir)
                with zipfile.ZipFile(tmp_zip, "r") as zf:
                    for member in zf.infolist():
                        dest = os.path.realpath(os.path.join(real_cache, member.filename))
                        if not (dest == real_cache or dest.startswith(real_cache + os.sep)):
                            raise RuntimeError(f"Unsafe zip entry detected in castalia-{tag}.zip: {member.filename}")
                    zf.extractall(real_cache)
                os.remove(tmp_zip)
            except (urllib.error.URLError, OSError):
                if healed and os.path.isdir(mod_mpq):
                    # Offline fallback: don't block Solo play if GitHub is unreachable
                    return f"already_installed:{ver}"
                raise

        # Swap into game mod directory
        if os.path.isdir(mod_mpq):
            shutil.rmtree(mod_mpq)
        os.makedirs(os.path.dirname(mod_mpq), exist_ok=True)
        shutil.copytree(cache_mpq, mod_mpq)
        # Also sync bundled D2RLoader plugins (plugins/ + plugins_disabled/) and default configs if included
        for sub in ("plugins", "plugins_disabled"):
            cache_sub = os.path.join(cache_dir, "mods", "castalia", "d2rloader", sub)
            if os.path.isdir(cache_sub):
                dst_sub = os.path.join(game_dir, "mods", "castalia", "d2rloader", sub)
                os.makedirs(dst_sub, exist_ok=True)
                for fn in os.listdir(cache_sub):
                    src_p = os.path.join(cache_sub, fn)
                    if os.path.isfile(src_p):
                        # If the plugin currently lives in the opposite folder (e.g. user toggled it), update it there too
                        other_sub = "plugins_disabled" if sub == "plugins" else "plugins"
                        other_p = os.path.join(game_dir, "mods", "castalia", "d2rloader", other_sub, fn)
                        if os.path.isfile(other_p):
                            shutil.copy2(src_p, other_p)
                        else:
                            shutil.copy2(src_p, os.path.join(dst_sub, fn))
        # Clean up retired plugins from pre-1.4.1 installs (now native in D2RLoader 1.4.1+)
        for retired_dll in ("d2rl-ruffneckk-vendor-stock-refresh.dll",):
            for sub in ("plugins", "plugins_disabled"):
                old_p = os.path.join(game_dir, "mods", "castalia", "d2rloader", sub, retired_dll)
                if os.path.isfile(old_p):
                    try:
                        os.remove(old_p)
                    except OSError:
                        pass
        cache_cfg = os.path.join(cache_dir, "mods", "castalia", "d2rloader", "config")
        if os.path.isdir(cache_cfg):
            dst_cfg = os.path.join(game_dir, "mods", "castalia", "d2rloader", "config")
            os.makedirs(dst_cfg, exist_ok=True)
            for fn in os.listdir(cache_cfg):
                src_p = os.path.join(cache_cfg, fn)
                dst_p = os.path.join(dst_cfg, fn)
                # Always refresh Castalia's mod-managed configs (d2rloader.toml & castalia-archetypes.json);
                # preserve user-toggled configs (castalia_plugin.json, horror-night.toml, etc.).
                if os.path.isfile(src_p) and (fn in ("d2rloader.toml", "castalia-archetypes.json") or not os.path.isfile(dst_p)):
                    shutil.copy2(src_p, dst_p)
            old_vr_cfg = os.path.join(dst_cfg, "ruffneckk-vendor-stock-refresh.toml")
            if os.path.isfile(old_vr_cfg):
                try:
                    os.remove(old_vr_cfg)
                except OSError:
                    pass
        cache_atmo = os.path.join(cache_dir, "mods", "castalia", "atmosphere_addon")
        if os.path.isdir(cache_atmo):
            dst_atmo = os.path.join(game_dir, "mods", "castalia", "atmosphere_addon")
            if os.path.isdir(dst_atmo):
                shutil.rmtree(dst_atmo)
            shutil.copytree(cache_atmo, dst_atmo)
        self.check_save_schema_migration(exclude_profile_id=active_target)
        self._sync_mod_excel_env()
        # Re-apply user's Solo Expedition & Atmosphere preferences onto the freshly swapped mod & plugins
        try:
            self.apply_expedition_mode_addon(self.get_solo_expedition_enabled())
            self.apply_atmosphere_addon(bool(self.get_atmosphere_config().get("enabled", True)))
        except Exception:
            pass
        return f"healed:{ver}" if healed else f"swapped:{ver}"

    # ── Campaign Hub REST API Client ─────────────────────────────────────────

    def _api(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        token: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> Any:
        base = (base_url or self._api_url_override or self.config["api_url"]).rstrip("/")
        url = f"{base}{path}"
        headers = {"Accept": "application/json", "User-Agent": "CastaliaHub/1.0"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", "ignore")
            raise RuntimeError(f"API {method} {path} failed ({e.code}): {err_body}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Cannot reach Campaign API at {base}: {e.reason}") from e

    def list_campaigns(self, ruleset: Optional[str] = None, open_only: bool = False) -> List[Dict[str, Any]]:
        qs = {}
        if ruleset:
            qs["ruleset"] = ruleset
        if open_only:
            qs["open_seats"] = "true"
        suffix = ("?" + urllib.parse.urlencode(qs)) if qs else ""
        camps = self._api("GET", f"/api/campaigns{suffix}")
        seen_ids = {c.get("id") for c in camps if isinstance(c, dict)}
        # Include the local Host's own archived campaigns (hidden from other players, visible to Host so they can revive)
        tokens = self.load_tokens()
        for cid, entry in list(tokens.items()):
            if cid in seen_ids or not isinstance(entry, dict) or not entry.get("host_token"):
                continue
            try:
                c = self._api("GET", f"/api/campaigns/{cid}", token=entry["host_token"])
                if isinstance(c, dict) and c.get("status") == "archived":
                    if ruleset and c.get("ruleset") != ruleset:
                        continue
                    c["is_host"] = True
                    camps.append(c)
            except Exception:
                pass
        return camps

    def get_campaign(self, campaign_id: str) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token") or self.get_token(campaign_id, "rsvp_token")
        data = self._api("GET", f"/api/campaigns/{campaign_id}", token=tok)
        data["is_host"] = bool(self.get_token(campaign_id, "host_token"))
        data["my_rsvp_id"] = self.get_token(campaign_id, "rsvp_id")
        if data["is_host"] and data.get("status") != "completed":
            self._auto_bump_campaign_version(data)
        return data

    def create_campaign(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        payload.setdefault("host_name", self.config["display_name"])
        res = self._api("POST", "/api/campaigns", body=payload)
        cid = res["campaign"]["id"]
        self.save_token(cid, "host_token", res["host_token"])
        self.profile_dir_for(cid)
        return res

    def update_campaign(self, campaign_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token")
        if not tok:
            raise RuntimeError(f"No local host_token found for campaign '{campaign_id}'")
        return self._api("PATCH", f"/api/campaigns/{campaign_id}", body=updates, token=tok)

    def delete_campaign(self, campaign_id: str) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token")
        if not tok:
            raise RuntimeError(f"No local host_token found for campaign '{campaign_id}'")
        res = self._api("DELETE", f"/api/campaigns/{campaign_id}", token=tok)
        tokens = self.load_tokens()
        if campaign_id in tokens:
            tokens.pop(campaign_id, None)
            self._save_json(self.tokens_path, tokens)
        return res

    def ensure_playit_running(self) -> bool:
        """
        Ensure the local playit.gg agent is running in the background if installed.
        Returns True if we just started it (so callers can give it ~1.5s to connect),
        False if it was already running or not installed.
        """
        addr = (self.config.get("host_connect_address") or "").strip().lower()
        if not addr or addr.startswith(("127.", "localhost", "example.")):
            return False
        try:
            if os.name == "nt":
                chk = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq playit.exe", "/NH"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if "playit.exe" in (chk.stdout or "").lower():
                    return False
                cands = [
                    shutil.which("playit") or "",
                    r"C:\Program Files\playit_gg\bin\playit.exe",
                    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "playit_gg", "playit.exe"),
                ]
                exe = next((p for p in cands if p and os.path.isfile(p)), "")
                if not exe:
                    return False
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
                subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                return True
            else:
                # 1. Prefer systemd user service if installed
                has_svc = subprocess.run(
                    ["systemctl", "--user", "cat", "castalia-playit.service"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
                if has_svc.returncode == 0:
                    active = subprocess.run(
                        ["systemctl", "--user", "is-active", "--quiet", "castalia-playit.service"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                    if active.returncode == 0:
                        return False
                    subprocess.run(
                        ["systemctl", "--user", "reset-failed", "castalia-playit.service"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                    subprocess.run(
                        ["systemctl", "--user", "start", "castalia-playit.service"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=8,
                    )
                    return True
                # 2. Fallback: launch local playit binary directly if present
                pg = subprocess.run(["pgrep", "-x", "playit"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                if pg.returncode == 0:
                    return False
                exe = shutil.which("playit") or os.path.expanduser("~/.local/bin/playit")
                if not (exe and os.path.isfile(exe)):
                    return False
                cmd = [exe]
                secret_path = os.path.join(self.data_dir, "playit.toml")
                if os.path.isfile(secret_path):
                    cmd += ["--secret_path", secret_path]
                log_path = os.path.join(self.data_dir, "playit.log")
                lf = open(log_path, "ab")
                subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
                return True
        except Exception:
            return False

    @staticmethod
    def _refresh_playit_tunnel_if_stale(max_age_seconds: int = 1800) -> None:
        """
        On Linux hosts running castalia-playit.service, restart the tunnel daemon before
        publishing Go Live if it has been running longer than `max_age_seconds`.
        Prevents overnight/sleep-stale playit control sessions from silently accepting
        client TCP handshakes without forwarding them to 127.0.0.1:4000.
        """
        if os.name == "nt":
            return
        try:
            active = subprocess.run(
                ["systemctl", "--user", "is-active", "--quiet", "castalia-playit.service"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            if active.returncode != 0:
                return
            prop = subprocess.run(
                ["systemctl", "--user", "show", "-p", "ActiveEnterTimestamp", "--value", "castalia-playit.service"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            ts_str = (prop.stdout or "").strip()
            stale = False
            if ts_str:
                try:
                    # Format: "Thu 2026-11-26 18:16:02 UTC"
                    parts = ts_str.split()
                    if len(parts) >= 3:
                        dt = datetime.datetime.strptime(f"{parts[1]} {parts[2]}", "%Y-%m-%d %H:%M:%S").replace(
                            tzinfo=datetime.timezone.utc
                        )
                        age = (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds()
                        stale = age > max_age_seconds
                except Exception:
                    stale = False
            if stale:
                subprocess.run(
                    ["systemctl", "--user", "restart", "castalia-playit.service"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=8,
                )
        except Exception:
            pass

    def go_live(
        self,
        campaign_id: str,
        game_id: str = "",
        live_state: Optional[str] = None,
        live_password: Optional[str] = None,
        live_difficulty: Optional[int] = None,
    ) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token")
        if not tok:
            raise RuntimeError(f"No local host_token found for campaign '{campaign_id}'")
        body: Dict[str, Any] = {"live_join_info": game_id}
        if live_state in ("lobby", "in_game", "local_game"):
            body["live_state"] = live_state
        if live_password is not None:
            body["live_password"] = live_password
        if live_difficulty in (0, 1, 2):
            body["live_difficulty"] = int(live_difficulty)
        return self._api("POST", f"/api/campaigns/{campaign_id}/go-live", body=body, token=tok)

    def end_session(
        self,
        campaign_id: str,
        current_level: Optional[int] = None,
        current_wp: Optional[str] = None,
        next_session_utc: Optional[str] = None,
        has_cube: Optional[bool] = None,
        host_progress_b64: Optional[str] = None,
        session_seconds: Optional[int] = None,
        host_char_name: Optional[str] = None,
        host_char_hash: Optional[str] = None,
        pilgrimage_invalidated_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token")
        if not tok:
            raise RuntimeError(f"No local host_token found for campaign '{campaign_id}'")
        body: Dict[str, Any] = {}
        if current_level is not None:
            body["current_level"] = current_level
        if current_wp is not None:
            body["current_wp"] = current_wp
        if next_session_utc is not None:
            body["next_session_utc"] = next_session_utc
        if has_cube is not None:
            body["has_cube"] = bool(has_cube)
        if host_progress_b64:
            body["host_progress_b64"] = str(host_progress_b64)
        if session_seconds is not None and int(session_seconds) > 0:
            body["session_seconds"] = int(session_seconds)
        if host_char_name:
            body["host_char_name"] = str(host_char_name)
        if host_char_hash:
            body["host_char_hash"] = str(host_char_hash)
        if pilgrimage_invalidated_reason:
            body["pilgrimage_invalidated_reason"] = str(pilgrimage_invalidated_reason)
        return self._api("POST", f"/api/campaigns/{campaign_id}/end-session", body=body, token=tok)

    def _import_existing_char_to_campaign(self, campaign_id: str, char_name: str) -> Optional[str]:
        """
        If a player RSVPs as 'returning' with a character that already exists in their live
        D2R save folder or solo profile (e.g. played manually before installing the launcher),
        copy that .d2s and its sidecar files into the campaign's isolated profile folder.
        """
        if not char_name:
            return None
        target_dir = self.profile_dir_for(campaign_id)
        low_target = f"{char_name.lower()}.d2s"
        if any(f.lower() == low_target for f in os.listdir(target_dir)):
            return next(os.path.join(target_dir, f) for f in os.listdir(target_dir) if f.lower() == low_target)

        search_dirs = [
            self.config.get("d2r_save_dir") or "",
            os.path.join(self.profiles_dir, "solo"),
        ]
        for sdir in search_dirs:
            if not sdir or not os.path.isdir(sdir):
                continue
            match_d2s = next((f for f in os.listdir(sdir) if f.lower() == low_target), None)
            if not match_d2s:
                continue
            stem = os.path.splitext(match_d2s)[0].lower()
            for fname in os.listdir(sdir):
                if os.path.splitext(fname)[0].lower() == stem:
                    src = os.path.join(sdir, fname)
                    if os.path.isfile(src):
                        shutil.copy2(src, os.path.join(target_dir, fname))
            return os.path.join(target_dir, match_d2s)
        return None

    def rsvp_campaign(
        self,
        campaign_id: str,
        char_name: str,
        char_class: str,
        join_mode: str = "returning",
        char_level: int = 1,
        char_wp: str = "a1n",
        build_summary: str = "",
        player_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        if join_mode == "returning":
            imported = self._import_existing_char_to_campaign(campaign_id, char_name)
            if imported:
                try:
                    t = parse_d2s_telemetry(imported, d2r_game_dir=self.config.get("d2r_game_dir"))
                    char_level = int(t.get("char_level") or char_level)
                    char_wp = str(t.get("char_wp") or char_wp)
                    char_class = str(t.get("char_class") or char_class)
                    if not build_summary and t.get("build_summary"):
                        build_summary = str(t["build_summary"])
                except Exception:
                    pass
        body = {
            "player_name": player_name or self.config["display_name"],
            "join_mode": join_mode,
            "char_name": char_name,
            "char_class": char_class,
            "char_level": char_level,
            "char_wp": char_wp,
            "build_summary": build_summary,
        }
        res = self._api("POST", f"/api/campaigns/{campaign_id}/rsvp", body=body)
        self.save_token(campaign_id, "rsvp_token", res["rsvp_token"])
        self.save_token(campaign_id, "rsvp_id", res["rsvp"]["id"])
        self.save_token(campaign_id, "char_name", char_name)
        return res

    def cancel_rsvp(self, campaign_id: str, rsvp_id: Optional[str] = None) -> Dict[str, Any]:
        rid = rsvp_id or self.get_token(campaign_id, "rsvp_id")
        tok = self.get_token(campaign_id, "host_token") or self.get_token(campaign_id, "rsvp_token")
        if not rid or not tok:
            raise RuntimeError("No RSVP id or token found for this campaign.")
        return self._api("DELETE", f"/api/campaigns/{campaign_id}/rsvp/{rid}", token=tok)

    def send_telemetry(self, campaign_id: str, telem: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        rid = self.get_token(campaign_id, "rsvp_id")
        tok = self.get_token(campaign_id, "rsvp_token") or self.get_token(campaign_id, "host_token")
        if not rid or not tok:
            return None
        char_hash = telem.get("char_hash")
        if not char_hash and telem.get("path") and os.path.isfile(telem["path"]):
            try:
                char_hash = _sha256_file(telem["path"])
            except Exception:
                char_hash = None
        body: Dict[str, Any] = {
            "char_name": telem["char_name"],
            "char_class": telem["char_class"],
            "char_level": telem["char_level"],
            "char_wp": telem["char_wp"],
            "build_summary": telem["build_summary"],
        }
        if char_hash:
            body["char_hash"] = str(char_hash)
        return self._api("PATCH", f"/api/campaigns/{campaign_id}/rsvp/{rid}/telemetry", body=body, token=tok)

    def complete_campaign(self, campaign_id: str, summary: str, death_count: int = 0, sessions_played: int = 1) -> Dict[str, Any]:
        tok = self.get_token(campaign_id, "host_token")
        if not tok:
            raise RuntimeError(f"No local host_token found for campaign '{campaign_id}'")
        return self._api(
            "POST",
            f"/api/campaigns/{campaign_id}/complete",
            body={"summary": summary, "death_count": death_count, "sessions_played": sessions_played},
            token=tok,
        )

    def list_chronicles(self) -> List[Dict[str, Any]]:
        return self._api("GET", "/api/chronicles")

    def report_anonymous_session(
        self,
        *,
        mode: str,
        session_seconds: int,
        pre_char: Optional[Dict[str, Any]] = None,
        post_char: Optional[Dict[str, Any]] = None,
        session_deaths: int = 0,
        campaign_id: Optional[str] = None,
        expedition_mode: bool = False,
        atmosphere_addon: bool = False,
        mod_version: str = "",
        timeline: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Send an anonymous session summary (no IP, no character name) if telemetry_enabled is True."""
        if not self.config.get("telemetry_enabled", True):
            return None
        install_id = str(self.config.get("install_id") or "").strip()
        if not install_id:
            install_id = secrets.token_hex(16)
            self.config["install_id"] = install_id
            self._save_json(self.config_path, self.config)
        payload: Dict[str, Any] = {
            "install_id": install_id,
            "event_type": "session_end",
            "mode": "campaign" if mode == "campaign" else "solo",
            "campaign_id": campaign_id,
            "mod_version": str(mod_version or ""),
            "expedition_mode": bool(expedition_mode),
            "atmosphere_addon": bool(atmosphere_addon),
            "os_platform": sys.platform,
            "session_seconds": max(0, int(session_seconds)),
            "session_deaths": max(0, int(session_deaths)),
        }
        if timeline:
            payload["timeline"] = list(timeline)[:250]
        if post_char:
            payload.update({
                "char_class": post_char.get("char_class"),
                "is_hardcore": bool(post_char.get("is_hardcore", False)),
                "start_level": int(pre_char["char_level"]) if (pre_char and pre_char.get("char_level") is not None) else 1,
                "end_level": int(post_char["char_level"]) if post_char.get("char_level") is not None else None,
                "start_gold": int(pre_char["total_gold"]) if (pre_char and pre_char.get("total_gold") is not None) else 0,
                "end_gold": int(post_char["total_gold"]) if post_char.get("total_gold") is not None else None,
                "start_wp": str(pre_char.get("char_wp") or "a1n") if pre_char else "a1n",
                "end_wp": str(post_char.get("char_wp") or ""),
                "quest_position": str(post_char.get("quest_position") or "Start"),
                "quests_completed": int(post_char.get("quests_completed") or 0),
                "has_died": bool(post_char.get("has_died", False)),
                "build_summary": str(post_char.get("build_summary") or ""),
            })
        try:
            res = self._api("POST", "/api/telemetry/session", body=payload, base_url=self._telemetry_api_url)
            town_zones = {
                "rogue encampment",
                "lut gholein",
                "kurast docks",
                "the pandemonium fortress",
                "harrogath",
            }
            non_town_sec = sum(
                max(0, int(e.get("sec") or 0))
                for e in (timeline or [])
                if isinstance(e, dict)
                and e.get("sec") is not None
                and str(e.get("zone") or "").strip().lower() not in town_zones
            )
            min_sec = int(os.environ.get("CASTALIA_FEEDBACK_MIN_SECONDS", "300") or "300")
            if res and res.get("ok") and res.get("id") and non_town_sec >= min_sec:
                self._pending_feedback = {
                    "id": str(res["id"]),
                    "mode": payload["mode"],
                    "char_class": payload.get("char_class") or "",
                    "end_level": payload.get("end_level"),
                    "session_seconds": payload["session_seconds"],
                    "session_deaths": payload["session_deaths"],
                }
            return res
        except Exception:
            return None

    def get_pending_feedback(self) -> Optional[Dict[str, Any]]:
        if not self.config.get("telemetry_enabled", True):
            return None
        return dict(self._pending_feedback) if self._pending_feedback else None

    def dismiss_session_feedback(self) -> Dict[str, Any]:
        self._pending_feedback = None
        return {"ok": True}

    def submit_session_feedback(
        self,
        session_id: str,
        rating: str = "",
        note: str = "",
    ) -> Dict[str, Any]:
        install_id = str(self.config.get("install_id") or "").strip()
        if not install_id:
            raise ValueError("install_id missing")
        res = self._api(
            "PATCH",
            f"/api/telemetry/session/{session_id}/feedback",
            body={
                "install_id": install_id,
                "rating": str(rating or "").strip().lower(),
                "note": str(note or "").strip()[:500],
            },
            base_url=self._telemetry_api_url,
        )
        self._pending_feedback = None
        return res

    @staticmethod
    def _load_level_names(d2r_game_dir: str, mod_name: str = "castalia") -> Dict[int, str]:
        candidates = [
            os.path.join(d2r_game_dir or "", "mods", mod_name, f"{mod_name}.mpq", "data", "global", "excel", "levels.txt"),
            os.path.join(d2r_game_dir or "", "mods", "castalia", "castalia.mpq", "data", "global", "excel", "levels.txt"),
            os.path.join(REPO_ROOT, "vanilla-reference", "data", "global", "excel", "levels.txt"),
        ]
        lvl_path = next((p for p in candidates if p and os.path.isfile(p)), "")
        if not lvl_path:
            return {}
        names: Dict[int, str] = {}
        try:
            with open(lvl_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
            if not lines:
                return {}
            hdr = lines[0].split("\t")
            i_id = hdr.index("Id")
            i_nm = hdr.index("LevelName")
            for ln in lines[1:]:
                cols = ln.split("\t")
                if len(cols) > max(i_id, i_nm) and cols[i_id].isdigit() and cols[i_nm]:
                    names[int(cols[i_id])] = cols[i_nm].strip()
        except Exception:
            pass
        return names

    def _collect_session_timeline(
        self,
        stop_event: threading.Event,
        session_t0: float,
        d2r_log_path: str,
        initial_log_offset: int,
        out_timeline: List[Dict[str, Any]],
        poll_interval: float = 4.0,
    ) -> None:
        """
        Lightweight in-session poller that captures incremental .d2s autosave snapshots (~30s),
        live zone transitions (`[Expedition] zone=<id>`), and local-player death counts in memory
        (buffered locally, sent once on session exit).
        """
        save_dir = self.config.get("d2r_save_dir") or ""
        game_dir = self.config.get("d2r_game_dir") or ""
        level_names = self._load_level_names(game_dir, mod_name=self.mod_name)
        skill_names = _load_castalia_skill_names(game_dir)
        zone_re = re.compile(r"\[(?:Castalia|Expedition)\]\s+zone=(\d+)")
        zstat_re = re.compile(
            r"\[Castalia\]\s+zstat=(\d+)\s+sec=(\d+)\s+deaths=(\d+)\s+"
            r"hp=([\d,]+)\s+mp=([\d,]+)\s+st=([\d,]+)"
            r"(?:\s+sk=([\d,:]+))?(?:\s+sw=(\d+))?(?:\s+seq=([\dx,]+))?"
        )
        plugin_log_path = os.path.join(self._mod_dir(game_dir), "d2rloader", "logs", "castalia-expedition.log") if game_dir else ""
        initial_d2r_mt = os.path.getmtime(d2r_log_path) if os.path.isfile(d2r_log_path) else 0.0
        log_offset = initial_log_offset
        log_reset_for_session = not os.path.isfile(d2r_log_path)
        initial_plugin_mt = os.path.getmtime(plugin_log_path) if (plugin_log_path and os.path.isfile(plugin_log_path)) else 0.0
        plugin_log_offset = os.path.getsize(plugin_log_path) if (plugin_log_path and os.path.isfile(plugin_log_path)) else 0
        plugin_log_reset_for_session = not (plugin_log_path and os.path.isfile(plugin_log_path))
        last_mtime = 0.0
        if save_dir and os.path.isdir(save_dir):
            try:
                for fn in os.listdir(save_dir):
                    if fn.lower().endswith(".d2s"):
                        mt = os.path.getmtime(os.path.join(save_dir, fn))
                        if mt > last_mtime:
                            last_mtime = mt
            except Exception:
                pass
        active_char_name = ""
        current_zone = ""
        running_deaths = 0
        last_state: Optional[Tuple[Any, ...]] = None
        last_snap: Optional[Dict[str, Any]] = None

        def _parse_pool(csv_str: str) -> List[int]:
            return [int(x) for x in csv_str.split(",") if x.strip()][:6]

        def _drain_plugin_log(cur_elapsed: int) -> None:
            nonlocal plugin_log_offset, plugin_log_reset_for_session, current_zone, running_deaths
            if not (plugin_log_path and os.path.isfile(plugin_log_path)):
                return
            try:
                cur_sz = os.path.getsize(plugin_log_path)
                cur_mt = os.path.getmtime(plugin_log_path)
                if (not plugin_log_reset_for_session and cur_mt > initial_plugin_mt) or cur_sz < plugin_log_offset:
                    plugin_log_offset = 0
                    plugin_log_reset_for_session = True
                if cur_sz <= plugin_log_offset:
                    return
                with open(plugin_log_path, "r", encoding="utf-8", errors="ignore") as pf:
                    pf.seek(plugin_log_offset)
                    pchunk = pf.read()
                    plugin_log_offset = pf.tell()
                for ln in pchunk.splitlines():
                    zm = zone_re.search(ln)
                    if zm:
                        zid = int(zm.group(1))
                        current_zone = level_names.get(zid, f"Zone#{zid}")
                        continue
                    sm = zstat_re.search(ln)
                    if sm and len(out_timeline) < 250:
                        zid = int(sm.group(1))
                        zsec = int(sm.group(2))
                        zdeaths = int(sm.group(3))
                        snap = last_snap or {"cls": "", "lvl": 1, "wp": "a1n", "q": "Start", "gold": 0}
                        zentry: Dict[str, Any] = {
                            "t": cur_elapsed,
                            "zone": level_names.get(zid, f"Zone#{zid}"),
                            "sec": zsec,
                            "lvl": snap["lvl"],
                            "wp": snap["wp"],
                            "q": snap["q"],
                            "gold": snap["gold"],
                            "deaths": max(running_deaths, zdeaths),
                            "zdeaths": zdeaths,
                            "hp": _parse_pool(sm.group(4)),
                            "mp": _parse_pool(sm.group(5)),
                            "st": _parse_pool(sm.group(6)),
                        }
                        if snap.get("cls"):
                            zentry["cls"] = snap["cls"]
                        if sm.group(7):
                            sk_map: Dict[str, int] = {}
                            total_casts = 0
                            for tok in sm.group(7).split(","):
                                if ":" not in tok:
                                    continue
                                sid_s, cnt_s = tok.split(":", 1)
                                try:
                                    sid_i = int(sid_s)
                                    cnt_i = int(cnt_s)
                                except ValueError:
                                    continue
                                if cnt_i <= 0:
                                    continue
                                sname = "Attack" if sid_i == 0 else skill_names.get(sid_i, f"Skill#{sid_i}")
                                sk_map[sname] = sk_map.get(sname, 0) + cnt_i
                                total_casts += cnt_i
                            if sk_map and total_casts > 0:
                                zentry["sk"] = sk_map
                                h_bits = 0.0
                                for c_i in sk_map.values():
                                    p_i = c_i / total_casts
                                    h_bits -= p_i * math.log2(p_i)
                                zentry["es"] = round(2.0 ** h_bits, 2)
                        if sm.group(8) is not None:
                            zentry["sw"] = int(sm.group(8))
                        if sm.group(9):
                            zentry["seq"] = sm.group(9)[:160]
                        out_timeline.append(zentry)
            except Exception:
                pass

        while not stop_event.wait(poll_interval):
            if len(out_timeline) >= 250:
                continue
            elapsed = max(0, int(round(time.monotonic() - session_t0)))
            # 1. Inspect most recently updated .d2s in live save dir if mtime changed
            if save_dir and os.path.isdir(save_dir):
                try:
                    best_p, best_mt = None, last_mtime
                    for fn in os.listdir(save_dir):
                        if fn.lower().endswith(".d2s"):
                            fp = os.path.join(save_dir, fn)
                            mt = os.path.getmtime(fp)
                            if mt > best_mt:
                                best_mt = mt
                                best_p = fp
                    if best_p:
                        last_mtime = best_mt
                        telem = parse_d2s_telemetry(best_p, d2r_game_dir=game_dir)
                        active_char_name = str(telem.get("char_name") or "").strip()
                        last_snap = {
                            "cls": str(telem.get("char_class") or "").strip().lower(),
                            "lvl": int(telem.get("char_level") or 1),
                            "wp": str(telem.get("char_wp") or "a1n"),
                            "q": str(telem.get("quest_position") or "Start"),
                            "gold": int(telem.get("total_gold") or 0),
                        }
                except Exception:
                    pass
            # 2a. Read new d2rloader.log lines for zone=<LevelId> transitions & local player deaths
            #     (never stores, prints, or transmits chat text)
            if os.path.isfile(d2r_log_path):
                try:
                    cur_sz = os.path.getsize(d2r_log_path)
                    cur_mt = os.path.getmtime(d2r_log_path)
                    if (not log_reset_for_session and cur_mt > initial_d2r_mt) or cur_sz < log_offset:
                        log_offset = 0
                        log_reset_for_session = True
                    if cur_sz > log_offset:
                        with open(d2r_log_path, "r", encoding="utf-8", errors="ignore") as lf:
                            lf.seek(log_offset)
                            chunk = lf.read()
                            log_offset = lf.tell()
                        death_re = re.compile(rf"\b{re.escape(active_char_name)}\s+was slain by\b", re.IGNORECASE) if active_char_name else None
                        for ln in chunk.splitlines():
                            zm = zone_re.search(ln)
                            if zm:
                                zid = int(zm.group(1))
                                current_zone = level_names.get(zid, f"Zone#{zid}")
                            if death_re and death_re.search(ln):
                                running_deaths += 1
                except Exception:
                    pass
            # 2b. Read new castalia.dll server log lines for live zone transitions & per-zone-visit resource stats
            _drain_plugin_log(elapsed)
            # 3. Append delta snapshot only when something actually changed
            if last_snap:
                cur_state = (last_snap.get("cls", ""), last_snap["lvl"], last_snap["wp"], last_snap["q"], last_snap["gold"], running_deaths, current_zone)
                if cur_state != last_state:
                    last_state = cur_state
                    entry: Dict[str, Any] = {
                        "t": elapsed,
                        "lvl": last_snap["lvl"],
                        "wp": last_snap["wp"],
                        "q": last_snap["q"],
                        "gold": last_snap["gold"],
                        "deaths": running_deaths,
                    }
                    if last_snap.get("cls"):
                        entry["cls"] = last_snap["cls"]
                    if current_zone:
                        entry["zone"] = current_zone
                    out_timeline.append(entry)

        # Final drain on game exit so the last zone visit flushed by Server_Unload() is captured
        _drain_plugin_log(max(0, int(round(time.monotonic() - session_t0))))

    def get_telemetry_summary(self, days: Optional[int] = None) -> Dict[str, Any]:
        suffix = f"?days={int(days)}" if (days is not None and int(days) > 0) else ""
        return self._api("GET", f"/api/telemetry/summary{suffix}")

    # ── Clipboard & Launch Handoff ───────────────────────────────────────────

    @staticmethod
    def copy_to_clipboard(text: str) -> bool:
        if not text:
            return False
        cmds = (
            [["clip"]]
            if sys.platform == "win32"
            else [["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["wl-copy"], ["clip"]]
        )
        kwargs: Dict[str, Any] = {"input": text, "text": True, "check": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for cmd in cmds:
            if shutil.which(cmd[0]):
                try:
                    subprocess.run(cmd, **kwargs)
                    return True
                except Exception:
                    continue
        return False

    @staticmethod
    def _detect_public_ipv4() -> Optional[str]:
        try:
            with urllib.request.urlopen("https://api.ipify.org", timeout=4) as r:
                ip = r.read().decode("utf-8").strip()
                if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", ip):
                    return ip
        except Exception:
            pass
        return None

    def _find_live_d2s(self, char_name: str) -> Optional[str]:
        """Locate <d2r_save_dir>/<char_name>.d2s (case-insensitive)."""
        save_dir = self.config.get("d2r_save_dir") or ""
        if not char_name or not save_dir or not os.path.isdir(save_dir):
            return None
        target_low = f"{char_name.strip().lower()}.d2s"
        try:
            for fn in os.listdir(save_dir):
                if fn.lower() == target_low:
                    return os.path.join(save_dir, fn)
        except Exception:
            pass
        return None

    def _tail_d2rloader_log_for_game_id(
        self,
        campaign_id: str,
        stop_event: threading.Event,
        hosted_char_names: Optional[List[str]] = None,
        initial_state: str = "lobby",
        initial_join_info: str = "",
        initial_level: Optional[int] = None,
        initial_wp: Optional[str] = None,
        ready_event: Optional[threading.Event] = None,
        poll_interval: float = 1.5,
    ) -> None:
        log_path = os.path.join(self.config["d2r_game_dir"], "d2rloader", "logs", "d2rloader.log")
        offset = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
        if ready_event is not None:
            ready_event.set()
        current_state = initial_state
        current_join_info = initial_join_info
        current_difficulty: Optional[int] = None
        pending_difficulty: Optional[int] = None
        host_diff_re = re.compile(r"Applying host launch parameters:.*\bdifficulty=([0-2])\b")
        is_tcpip_hosting = initial_state == "in_game"
        last_level: Optional[int] = int(initial_level) if initial_level is not None else None
        last_wp: Optional[str] = str(initial_wp).strip().lower() if initial_wp else None
        fallback_addr = (self.config.get("host_connect_address") or "").strip()
        last_heartbeat = time.monotonic()
        heartbeat_interval = 300.0  # Refresh LIVE updated_at every 5 min so active sessions never look like ghosts
        while not stop_event.is_set():
            if os.path.isfile(log_path):
                try:
                    cur_size = os.path.getsize(log_path)
                    if cur_size < offset:
                        offset = 0  # D2RLoader truncated/rotated d2rloader.log on startup
                    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                        f.seek(offset)
                        chunk = f.read()
                        offset = f.tell()
                    if chunk:
                        desired_state = current_state
                        desired_join_info = current_join_info
                        desired_difficulty = current_difficulty
                        saved_char_name: Optional[str] = None
                        for line in chunk.splitlines():
                            dm = host_diff_re.search(line)
                            if dm:
                                pending_difficulty = int(dm.group(1))
                                if desired_state == "in_game":
                                    desired_difficulty = pending_difficulty
                            if hosted_char_names is not None:
                                cm = HOST_CHAR_LOG_RE.search(line)
                                if cm:
                                    cname = cm.group(1).strip()
                                    if cname and cname not in hosted_char_names:
                                        hosted_char_names.append(cname)
                            sm = CHAR_SAVE_LOG_RE.search(line)
                            if sm:
                                saved_char_name = sm.group(1).strip()
                            gm = GAME_ID_LOG_RE.search(line)
                            if gm:
                                is_tcpip_hosting = True
                                desired_state = "in_game"
                                desired_join_info = gm.group(1)
                                if pending_difficulty is not None:
                                    desired_difficulty = pending_difficulty
                            elif LISTENER_READY_RE.search(line) or HOST_GAME_START_RE.search(line):
                                is_tcpip_hosting = True
                                desired_state = "in_game"
                                if not desired_join_info:
                                    desired_join_info = fallback_addr
                                if pending_difficulty is not None:
                                    desired_difficulty = pending_difficulty
                            elif LOCAL_GAME_JOIN_RE.search(line):
                                if not is_tcpip_hosting:
                                    desired_state = "local_game"
                            elif HOST_GAME_STOP_RE.search(line):
                                is_tcpip_hosting = False
                                desired_state = "lobby"
                                desired_join_info = fallback_addr
                                desired_difficulty = None
                                pending_difficulty = None
                        if (
                            desired_state != current_state
                            or (desired_state == "in_game" and desired_join_info != current_join_info)
                            or (desired_state == "in_game" and desired_difficulty != current_difficulty)
                        ):
                            try:
                                self.go_live(
                                    campaign_id,
                                    desired_join_info,
                                    live_state=desired_state,
                                    live_difficulty=desired_difficulty,
                                )
                                current_state = desired_state
                                current_join_info = desired_join_info
                                current_difficulty = desired_difficulty
                                last_heartbeat = time.monotonic()
                            except Exception:
                                pass
                        if saved_char_name:
                            d2s_path = self._find_live_d2s(saved_char_name)
                            if d2s_path:
                                try:
                                    telem = parse_d2s_telemetry(d2s_path, d2r_game_dir=self.config.get("d2r_game_dir"))
                                    lvl = int(telem.get("char_level") or 0)
                                    wp = str(telem.get("char_wp") or "").strip().lower()
                                    if lvl > 0 and wp and (lvl != last_level or wp != last_wp):
                                        self.update_campaign(campaign_id, {"current_level": lvl, "current_wp": wp})
                                        last_level = lvl
                                        last_wp = wp
                                        try:
                                            self.send_telemetry(campaign_id, telem)
                                        except Exception:
                                            pass
                                except Exception:
                                    pass
                except Exception:
                    pass
            # Periodic 5-minute Host heartbeat while D2R is running
            if time.monotonic() - last_heartbeat >= heartbeat_interval:
                try:
                    self.go_live(
                        campaign_id,
                        current_join_info,
                        live_state=current_state,
                        live_difficulty=current_difficulty,
                    )
                except Exception:
                    pass
                last_heartbeat = time.monotonic()
            stop_event.wait(poll_interval)

    @staticmethod
    def parse_host_port(addr: str) -> Tuple[str, int]:
        s = (addr or "").strip()
        if ":" in s and s.count(":") == 1:
            host, port_str = s.rsplit(":", 1)
            if port_str.isdigit():
                return host.strip(), int(port_str)
        return s, 4000

    def set_d2rloader_game_port(self, port: int) -> Optional[int]:
        """Update game_port in global d2rloader/config/d2rloader.toml and return the previous port."""
        toml_path = self._global_d2rloader_toml_path()
        if not os.path.isfile(toml_path):
            return None
        with open(toml_path, "r", encoding="utf-8") as f:
            raw = f.read()
        m = re.search(r"^(\s*game_port\s*=\s*)(\d+)(\s*)$", raw, flags=re.M)
        if not m:
            return None
        prev_port = int(m.group(2))
        if prev_port == port:
            return prev_port
        updated = raw[: m.start(2)] + str(port) + raw[m.end(2) :]
        with open(toml_path, "w", encoding="utf-8") as f:
            f.write(updated)
        return prev_port

    @staticmethod
    def _format_toml_value(val: Any) -> str:
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, int):
            return str(val)
        return json.dumps(str(val))

    def _global_d2rloader_toml_path(self) -> str:
        """Global D2RLoader config (required by D2RLoader for [d2rloader.*] sections)."""
        return os.path.join(self.config["d2r_game_dir"], "d2rloader", "config", "d2rloader.toml")

    def _mod_d2rloader_toml_path(self) -> str:
        """Mod-local D2RLoader config (supported by D2RLoader for [d2rcore.*] sections)."""
        return os.path.join(self._mod_dir(), "d2rloader", "config", "d2rloader.toml")

    def _d2rloader_toml_path(self) -> str:
        return self._global_d2rloader_toml_path()

    def _settings_json_paths(self) -> List[str]:
        """Return existing Settings.json path(s) D2R reads (mod save dir + parent root if under mods/<mod>)."""
        save_dir = os.path.normpath(self.config.get("d2r_save_dir") or "")
        if not save_dir:
            return []
        candidates = [os.path.join(save_dir, "Settings.json")]
        parent = os.path.dirname(save_dir)
        if os.path.basename(parent).lower() == "mods":
            root_settings = os.path.normpath(os.path.join(parent, "..", "Settings.json"))
            if root_settings not in candidates:
                candidates.append(root_settings)
        return [p for p in candidates if os.path.isfile(p)]

    def _apply_d2rloader_toml_overrides(
        self,
        overrides: Dict[str, Dict[str, Any]],
        raw_literals: bool = False,
    ) -> Dict[str, Dict[str, Optional[str]]]:
        """
        Route [d2rcore.*] overrides to mod-local mods/castalia/d2rloader/config/d2rloader.toml
        (isolated from other mods) and [d2rloader.*] overrides to global d2rloader/config/d2rloader.toml
        (since D2RLoader does not allow mods to override [d2rloader.*] sections).
        Returns combined {section: {key: previous_raw_literal_or_None}} for exact restore.
        """
        if not overrides:
            return {}
        mod_ov = {sec: kv for sec, kv in overrides.items() if sec.startswith("d2rcore.")}
        glob_ov = {sec: kv for sec, kv in overrides.items() if not sec.startswith("d2rcore.")}
        prev: Dict[str, Dict[str, Optional[str]]] = {}
        if mod_ov:
            prev.update(
                self._apply_toml_overrides_to_file(
                    self._mod_d2rloader_toml_path(),
                    mod_ov,
                    raw_literals=raw_literals,
                    create_if_missing=True,
                )
            )
        if glob_ov:
            prev.update(
                self._apply_toml_overrides_to_file(
                    self._global_d2rloader_toml_path(),
                    glob_ov,
                    raw_literals=raw_literals,
                    create_if_missing=False,
                )
            )
        return prev

    def _apply_toml_overrides_to_file(
        self,
        toml_path: str,
        overrides: Dict[str, Dict[str, Any]],
        raw_literals: bool = False,
        create_if_missing: bool = False,
    ) -> Dict[str, Dict[str, Optional[str]]]:
        """
        Section-aware in-place update of a TOML file preserving all comments, formatting, and line endings.
        Returns {section: {key: previous_raw_literal_or_None}} for every key whose value changed.
        When `raw_literals=True`, values in `overrides` are written verbatim (or key removed if None).
        """
        if not overrides:
            return {}
        if not os.path.isfile(toml_path):
            if raw_literals or not create_if_missing:
                return {}
            os.makedirs(os.path.dirname(toml_path), exist_ok=True)
            lines: List[str] = ["# Castalia mod-local D2RCore overrides (isolated from global d2rloader.toml)\n"]
        else:
            with open(toml_path, "r", encoding="utf-8", newline="") as f:
                lines = f.read().splitlines(keepends=True)

        prev: Dict[str, Dict[str, Optional[str]]] = {}
        handled: Dict[str, set] = {sec: set() for sec in overrides}
        current_section: Optional[str] = None
        new_lines: List[str] = []
        changed = not os.path.isfile(toml_path)
        default_eol = "\r\n" if any(l.endswith("\r\n") for l in lines) else "\n"

        def _flush_missing_for(sec: Optional[str]) -> None:
            nonlocal changed
            if not sec or sec not in overrides:
                return
            for k, v in overrides[sec].items():
                if k in handled[sec]:
                    continue
                if raw_literals and v is None:
                    handled[sec].add(k)
                    continue
                new_raw = str(v) if raw_literals else self._format_toml_value(v)
                prev.setdefault(sec, {})[k] = None
                new_lines.append(f"{k} = {new_raw}{default_eol}")
                handled[sec].add(k)
                changed = True

        for line in lines:
            if line.endswith("\r\n"):
                body, eol = line[:-2], "\r\n"
            elif line.endswith("\n"):
                body, eol = line[:-1], "\n"
            else:
                body, eol = line, ""

            sec_m = re.match(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$", body)
            if sec_m:
                _flush_missing_for(current_section)
                current_section = sec_m.group(1).strip()
                new_lines.append(line)
                continue

            if current_section and current_section in overrides:
                kv_m = re.match(r"^(\s*)([A-Za-z0-9_]+)(\s*=\s*)(.*?)(\s*(?:#.*)?)$", body)
                if kv_m:
                    indent, key, eq, old_raw, trailing = kv_m.groups()
                    sec_ov = overrides[current_section]
                    if key in sec_ov:
                        handled[current_section].add(key)
                        val = sec_ov[key]
                        if raw_literals and val is None:
                            changed = True
                            continue
                        new_raw = str(val) if raw_literals else self._format_toml_value(val)
                        if old_raw != new_raw:
                            prev.setdefault(current_section, {})[key] = old_raw
                            new_lines.append(f"{indent}{key}{eq}{new_raw}{trailing}{eol}")
                            changed = True
                            continue
            new_lines.append(line)

        _flush_missing_for(current_section)

        # Append any sections that did not exist yet in the file
        for sec, sec_ov in overrides.items():
            missing_keys = [
                (k, v)
                for k, v in sec_ov.items()
                if k not in handled[sec] and not (raw_literals and v is None)
            ]
            if missing_keys:
                if new_lines and not new_lines[-1].endswith(("\n", "\r\n")):
                    new_lines[-1] += default_eol
                if new_lines and new_lines[-1].strip():
                    new_lines.append(default_eol)
                new_lines.append(f"[{sec}]{default_eol}")
                for k, v in missing_keys:
                    new_raw = str(v) if raw_literals else self._format_toml_value(v)
                    prev.setdefault(sec, {})[k] = None
                    new_lines.append(f"{k} = {new_raw}{default_eol}")
                changed = True

        if changed:
            os.makedirs(os.path.dirname(toml_path), exist_ok=True)
            with open(toml_path, "w", encoding="utf-8", newline="") as f:
                f.write("".join(new_lines))
        return prev

    def _compute_pilgrimage_launch_args(self) -> Optional[str]:
        """If [d2rloader] launch_arguments contains -enablerespec or -debug_mode, return cleaned string."""
        toml_path = self._d2rloader_toml_path()
        if not os.path.isfile(toml_path):
            return None
        with open(toml_path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
        in_section = False
        for line in lines:
            sec_m = re.match(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$", line)
            if sec_m:
                in_section = sec_m.group(1).strip() == "d2rloader"
                continue
            if in_section:
                kv_m = re.match(r"^\s*launch_arguments\s*=\s*(.*?)\s*(?:#.*)?$", line)
                if kv_m:
                    raw_val = kv_m.group(1).strip()
                    try:
                        parsed = json.loads(raw_val)
                    except Exception:
                        parsed = raw_val.strip("\"'")
                    tokens = str(parsed).split()
                    banned = {"-enablerespec", "-debug_mode"}
                    cleaned = [t for t in tokens if t.lower() not in banned]
                    if len(cleaned) != len(tokens):
                        return " ".join(cleaned)
                    return None
        return None

    def _apply_settings_json_overrides(self, overrides: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Update keys in D2R Settings.json file(s) and return {path: {key: prev_value_or_sentinel}}."""
        if not overrides:
            return {}
        prev_map: Dict[str, Dict[str, Any]] = {}
        for path in self._settings_json_paths():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    continue
                changed = False
                file_prev: Dict[str, Any] = {}
                for k, v in overrides.items():
                    if k not in data:
                        file_prev[k] = {"__missing__": True}
                        data[k] = v
                        changed = True
                    elif data[k] != v:
                        file_prev[k] = data[k]
                        data[k] = v
                        changed = True
                if changed:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=4)
                    prev_map[path] = file_prev
            except Exception:
                continue
        return prev_map

    def _restore_settings_json_overrides(self, prev_map: Dict[str, Dict[str, Any]]) -> None:
        if not prev_map:
            return
        for path, file_prev in prev_map.items():
            if not os.path.isfile(path) or not isinstance(file_prev, dict):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    continue
                for k, old_v in file_prev.items():
                    if isinstance(old_v, dict) and old_v.get("__missing__"):
                        data.pop(k, None)
                    else:
                        data[k] = old_v
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4)
            except Exception:
                continue

    def apply_launch_rules(
        self,
        campaign: Optional[Dict[str, Any]],
        is_host: bool,
        join_port: Optional[int] = None,
        persist_to_active_profile: bool = False,
    ) -> Dict[str, Any]:
        """
        Enforce mode-specific rules & reliability guards in d2rloader.toml and Settings.json.
        Returns a snapshot dict of previous values so restore_launch_rules() (or crash recovery)
        restores the player's exact original Solo settings.
        """
        if campaign is None:
            return {"prev_toml_overrides": {}, "prev_settings_overrides": {}}

        mode = str(campaign.get("campaign_mode") or "open").strip().lower()
        target_port = RESERVED_HOST_PORT if is_host else (int(join_port) if join_port else RESERVED_PUBLIC_PORT)

        # Reliability guards (both modes, Host & Joiner)
        toml_overrides: Dict[str, Dict[str, Any]] = {
            "d2rloader": {
                "default_mod": self.mod_name,
                "show_tcpip_button": True,
            },
            "d2rloader.advanced": {
                "game_port": target_port,
            },
        }
        settings_overrides: Dict[str, Any] = {
            "Offline Desecrated Zones Enabled": 0,
        }

        # Host-only log hooks (auto-LIVE listener detection + local system events like deaths/joins)
        # Note: d2rloader.log stays strictly local on the Host machine; personal chat is never uploaded or stored.
        if is_host:
            toml_overrides["d2rloader.developer.logs"] = {
                "enabled": True,
                "hosting": True,
                "chat_messages": True,
            }

        if mode == "pilgrimage":
            # Client-enforced Pilgrimage locks (Host & Joiner)
            toml_overrides["d2rcore.player"] = {"enable_respec": False, "drop_mercenary_equipment_on_hire": False}
            toml_overrides["d2rloader.developer"] = {"enable_console": False}
            toml_overrides["d2rloader.advanced"]["allow_global_extensions"] = False
            cleaned_args = self._compute_pilgrimage_launch_args()
            if cleaned_args is not None:
                toml_overrides["d2rloader"]["launch_arguments"] = cleaned_args
            # Server-authoritative Pilgrimage locks (Host only — Joiner values are ignored by D2Game)
            if is_host:
                toml_overrides["d2rloader"]["always_generate_new_maps"] = True
                settings_overrides["Offline Difficulty Scaling"] = 1
        else:
            toml_overrides["d2rcore.player"] = {"enable_respec": True, "drop_mercenary_equipment_on_hire": False}

        prev_toml = self._apply_d2rloader_toml_overrides(toml_overrides, raw_literals=False)
        prev_settings = self._apply_settings_json_overrides(settings_overrides)
        personal_atmo = self.get_atmosphere_config()
        effective_atmo_enabled = bool(personal_atmo.get("enabled", True))
        prev_atmo_enabled = effective_atmo_enabled
        self.apply_atmosphere_addon(effective_atmo_enabled, cfg=personal_atmo)
        prev_exp_enabled = self.get_solo_expedition_enabled()
        effective_exp_enabled = bool(campaign.get("expedition_mode"))
        self.apply_expedition_mode_addon(effective_exp_enabled)
        snapshot = {
            "prev_toml_overrides": prev_toml,
            "prev_settings_overrides": prev_settings,
            "prev_atmosphere_enabled": prev_atmo_enabled,
            "prev_expedition_enabled": prev_exp_enabled,
        }
        if persist_to_active_profile and os.path.isfile(self.active_profile_path):
            ap = self._load_json(self.active_profile_path, {})
            if prev_toml:
                ap["prev_toml_overrides"] = prev_toml
            if prev_settings:
                ap["prev_settings_overrides"] = prev_settings
            ap["prev_atmosphere_enabled"] = prev_atmo_enabled
            ap["prev_expedition_enabled"] = prev_exp_enabled
            self._save_json(self.active_profile_path, ap)
        return snapshot

    def restore_launch_rules(self, snapshot: Optional[Dict[str, Any]]) -> None:
        """Restore exact pre-launch d2rloader.toml, Settings.json, atmosphere, and expedition state."""
        if not snapshot:
            return
        prev_toml = snapshot.get("prev_toml_overrides")
        if isinstance(prev_toml, dict) and prev_toml:
            self._apply_d2rloader_toml_overrides(prev_toml, raw_literals=True)
        prev_settings = snapshot.get("prev_settings_overrides")
        if isinstance(prev_settings, dict) and prev_settings:
            self._restore_settings_json_overrides(prev_settings)
        if "prev_atmosphere_enabled" in snapshot:
            try:
                self.apply_atmosphere_addon(bool(snapshot["prev_atmosphere_enabled"]))
            except Exception:
                pass
        if "prev_expedition_enabled" in snapshot:
            try:
                self.apply_expedition_mode_addon(bool(snapshot["prev_expedition_enabled"]))
            except Exception:
                pass

    def get_solo_expedition_enabled(self) -> bool:
        """Return whether Solo Play currently has Expedition Mode enabled (default False)."""
        return bool(self.config.get("solo_expedition_mode", False))

    def set_solo_expedition_enabled(self, enabled: bool) -> Dict[str, Any]:
        """Persist Solo Play Expedition Mode preference and apply immediately on disk."""
        val = bool(enabled)
        self.config["solo_expedition_mode"] = val
        self._save_json(self.config_path, self.config)
        st = self.apply_expedition_mode_addon(val)
        return {"enabled": val, **st}

    def apply_expedition_mode_addon(self, enabled: bool) -> Dict[str, Any]:
        """
        Toggle Expedition Mode cleanly on disk:
          - Writes mods/castalia/d2rloader/config/castalia_plugin.json (`{"expedition_mode": true/false}`)
            for unified `castalia.dll` (so zone telemetry & Auto-Host stay always-on in Standard Mode)
          - Legacy fallback: moves `castalia-expedition.dll` if present on older installs
          - Applies or reverts Expedition `.txt` tables in castalia.mpq/data/global/excel/
        """
        gdir = self.config.get("d2r_game_dir") or ""
        if not gdir or not os.path.isdir(gdir):
            return {"expedition_applied": False, "dll_installed": False}

        mod_dir = self._mod_dir(gdir)
        cfg_dir = os.path.join(mod_dir, "d2rloader", "config")
        os.makedirs(cfg_dir, exist_ok=True)
        plugin_cfg_path = os.path.join(cfg_dir, "castalia_plugin.json")
        self._save_json(plugin_cfg_path, {"expedition_mode": bool(enabled)})

        plugins_dir = os.path.join(mod_dir, "d2rloader", "plugins")
        disabled_dir = os.path.join(mod_dir, "d2rloader", "plugins_disabled")
        unified_dll = os.path.join(plugins_dir, "castalia.dll")
        active_dll = os.path.join(plugins_dir, EXPEDITION_DLL_NAME)
        disabled_dll = os.path.join(disabled_dir, EXPEDITION_DLL_NAME)

        if os.path.isfile(unified_dll):
            # Clean up legacy split Castalia DLLs on upgrade so FrameHook is never double-installed
            for legacy_dir in (plugins_dir, disabled_dir):
                for legacy_name in ("castalia-autohost.dll", EXPEDITION_DLL_NAME):
                    lp = os.path.join(legacy_dir, legacy_name)
                    if os.path.isfile(lp):
                        try:
                            os.remove(lp)
                        except OSError:
                            pass
        elif enabled:
            os.makedirs(plugins_dir, exist_ok=True)
            if not os.path.isfile(active_dll) and os.path.isfile(disabled_dll):
                shutil.move(disabled_dll, active_dll)
        else:
            if os.path.isfile(active_dll):
                os.makedirs(disabled_dir, exist_ok=True)
                shutil.move(active_dll, disabled_dll)

        excel_dir = os.path.join(self._mod_mpq_dir(gdir), "data", "global", "excel")
        if os.path.isfile(os.path.join(excel_dir, "levels.txt")) and os.path.isfile(os.path.join(excel_dir, "misc.txt")):
            try:
                from mod_builder.expedition import apply_expedition_mode
                apply_expedition_mode(enabled=enabled, excel_dir=excel_dir, update_strings=False)
            except Exception:
                pass

        return {
            "expedition_applied": True,
            "expedition_enabled": bool(enabled),
            "dll_installed": os.path.isfile(unified_dll) or os.path.isfile(active_dll),
        }

    def get_atmosphere_config(self) -> Dict[str, Any]:
        """Return merged user settings for the optional Castalia Atmosphere Addon."""
        raw = self.config.get("atmosphere")
        cfg = dict(DEFAULT_ATMOSPHERE_CONFIG)
        if isinstance(raw, dict):
            for k in DEFAULT_ATMOSPHERE_CONFIG:
                if k in raw and raw[k] is not None:
                    cfg[k] = raw[k]
        if cfg["lighting_mode"] not in ("heart_of_darkness", "indoor_only", "always_night"):
            cfg["lighting_mode"] = "heart_of_darkness"
        if cfg["density"] not in ("light", "balanced", "heavy"):
            cfg["density"] = "balanced"
        # Always use Castalia's calibrated audio baseline (scaled live by D2R's in-game Sound slider)
        cfg["sounds_enabled"] = True
        cfg["volume"] = DEFAULT_ATMOSPHERE_CONFIG["volume"]
        return cfg

    def set_atmosphere_config(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update and persist curated Atmosphere Addon settings, and sync disk state immediately."""
        cfg = self.get_atmosphere_config()
        for k in DEFAULT_ATMOSPHERE_CONFIG:
            if k in updates and updates[k] is not None:
                if isinstance(DEFAULT_ATMOSPHERE_CONFIG[k], bool):
                    cfg[k] = bool(updates[k])
                elif isinstance(DEFAULT_ATMOSPHERE_CONFIG[k], int):
                    cfg[k] = int(updates[k])
                else:
                    cfg[k] = str(updates[k]).strip()
        if cfg["lighting_mode"] not in ("heart_of_darkness", "indoor_only", "always_night"):
            cfg["lighting_mode"] = "heart_of_darkness"
        if cfg["density"] not in ("light", "balanced", "heavy"):
            cfg["density"] = "balanced"
        cfg["volume"] = max(0, min(150, int(cfg["volume"])))
        self.config["atmosphere"] = cfg
        self._save_json(self.config_path, self.config)
        status = self.apply_atmosphere_addon(bool(cfg["enabled"]), cfg=cfg)
        return {**cfg, **status}

    @staticmethod
    def render_atmosphere_toml(cfg: Dict[str, Any]) -> str:
        """Render curated horror-night.toml from high-level Castalia Launcher settings."""
        mode_map = {"heart_of_darkness": 0, "always_night": 1, "indoor_only": 2}
        density_map = {"light": 2, "balanced": 3, "heavy": 5}
        lighting_mode = mode_map.get(str(cfg.get("lighting_mode") or "heart_of_darkness"), 0)
        radius = density_map.get(str(cfg.get("density") or "balanced"), 3)
        storms_on = "true" if cfg.get("storms_enabled", True) else "false"
        storms_always = "true" if cfg.get("storms_always", True) else "false"
        sounds_on = "true" if cfg.get("sounds_enabled", True) else "false"
        hazards_on = "true" if cfg.get("hazards_enabled", False) else "false"
        vol = max(0, min(150, int(cfg.get("volume", 75))))
        wind_vol = max(0, min(200, int(round(vol * 0.9))))
        ash_wind = max(0, min(250, int(round(vol * 1.6))))
        return (
            "# Auto-generated by Castalia Launcher — Atmosphere & Weather Addon\n"
            "# Based on latedozer/Horror-mod (MIT License)\n\n"
            "[plugin]\n"
            "enabled = true\n"
            "advanced_menu = false\n"
            f"lighting_mode = {lighting_mode}\n\n"
            "[phantoms]\n"
            "enabled = false\n\n"
            "[sounds]\n"
            f"enabled = {sounds_on}\n"
            "min_interval = 90\n"
            "max_interval = 240\n"
            f"volume = {max(0, int(round(vol * 0.7)))}\n\n"
            "[weather]\n"
            f"enabled = {storms_on}\n"
            "intensity = 100\n\n"
            "[storm]\n"
            f"enabled = {storms_on}\n"
            "min_interval = 12\n"
            "max_interval = 35\n"
            f"volume = {max(0, min(150, int(round(vol * 4.3))))}\n"
            "sky_flash = true\n"
            "lightning_bolts = true\n"
            f"direct_hits = {hazards_on}\n"
            "indoor_thunder = true\n\n"
            "[rainstorm]\n"
            f"enabled = {storms_on}\n"
            f"always = {storms_always}\n"
            "layer1 = 1\n"
            "layer2 = 14\n"
            "layer3 = 3\n"
            "layer4 = 10\n"
            f"field_radius = {radius}\n"
            "field_move = false\n"
            f"wind_volume = {max(0, int(round(vol * 0.65)))}\n\n"
            "[sandstorm]\n"
            f"enabled = {storms_on}\n"
            f"always = {storms_always}\n"
            "strength = 95\n"
            "layer1 = 6\n"
            "layer2 = 5\n"
            "layer3 = 3\n"
            "layer4 = 0\n"
            f"field_radius = {radius}\n"
            "field_spacing = 22\n"
            "field_move = false\n"
            f"wind_volume = {max(0, min(200, int(round(vol * 1.15))))}\n"
            f"devils = {hazards_on}\n\n"
            "[monsoon]\n"
            f"enabled = {storms_on}\n"
            f"always = {storms_always}\n"
            "strength = 90\n"
            f"field_radius = {radius}\n"
            f"wind_volume = {wind_vol}\n"
            f"rain_volume = {vol}\n"
            f"jungle_volume = {max(0, int(round(vol * 0.8)))}\n\n"
            "[ashstorm]\n"
            f"enabled = {storms_on}\n"
            f"always = {storms_always}\n"
            "strength = 90\n"
            f"field_radius = {radius}\n"
            f"wind_volume = {ash_wind}\n"
            f"fire_volume = {max(0, int(round(vol * 0.8)))}\n"
            f"burst_volume = {max(0, int(round(vol * 0.8)))}\n"
            f"meteors = {storms_on}\n"
            f"meteor_hits = {hazards_on}\n\n"
            "[blizzard]\n"
            f"enabled = {storms_on}\n"
            f"always = {storms_always}\n"
            "strength = 90\n"
            f"field_radius = {radius}\n"
            f"wind_volume = {vol}\n"
            f"howl_volume = {max(0, int(round(vol * 0.8)))}\n"
            f"gust_volume = {max(0, int(round(vol * 0.9)))}\n"
            f"ice = {storms_on}\n"
            f"ice_hits = {hazards_on}\n"
        )

    def apply_atmosphere_addon(self, enabled: bool, cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Toggle the optional Castalia Atmosphere Addon cleanly on disk:
          - Moves d2rl-horror-night.dll between plugins/ and plugins_disabled/
          - Syncs mods/castalia/atmosphere_addon/data/hd/env/vis/ <-> castalia.mpq/data/hd/env/vis/
          - Syncs pure-black loading screen overrides (loadscreenpanel*.json) <-> castalia.mpq/data/global/ui/layouts/
          - Writes mods/castalia/d2rloader/config/horror-night.toml when enabled
          (In-world cave pupil Light Radius adaptation in castalia.dll automatically follows d2rl-horror-night.dll.)
        """
        gdir = self.config.get("d2r_game_dir") or ""
        if not gdir or not os.path.isdir(gdir):
            return {"addon_applied": False, "dll_installed": False, "vis_installed": False}

        mod_dir = self._mod_dir(gdir)
        plugins_dir = os.path.join(mod_dir, "d2rloader", "plugins")
        disabled_dir = os.path.join(mod_dir, "d2rloader", "plugins_disabled")
        cfg_dir = os.path.join(mod_dir, "d2rloader", "config")
        active_dll = os.path.join(plugins_dir, ATMOSPHERE_DLL_NAME)
        disabled_dll = os.path.join(disabled_dir, ATMOSPHERE_DLL_NAME)
        src_vis = os.path.join(mod_dir, "atmosphere_addon", "data", "hd", "env", "vis")
        live_vis = os.path.join(self._mod_mpq_dir(gdir), "data", "hd", "env", "vis")
        src_layouts = os.path.join(mod_dir, "atmosphere_addon", "data", "global", "ui", "layouts")
        live_layouts = os.path.join(self._mod_mpq_dir(gdir), "data", "global", "ui", "layouts")
        loadscreen_files = ("loadscreenpanelhd.json", "loadscreenpanel.json")

        if enabled:
            os.makedirs(plugins_dir, exist_ok=True)
            if not os.path.isfile(active_dll) and os.path.isfile(disabled_dll):
                shutil.move(disabled_dll, active_dll)
            if os.path.isdir(src_vis):
                os.makedirs(live_vis, exist_ok=True)
                for fn in os.listdir(src_vis):
                    if fn.endswith(".json"):
                        shutil.copy2(os.path.join(src_vis, fn), os.path.join(live_vis, fn))
            if os.path.isdir(src_layouts):
                os.makedirs(live_layouts, exist_ok=True)
                for fn in loadscreen_files:
                    src_f = os.path.join(src_layouts, fn)
                    if os.path.isfile(src_f):
                        shutil.copy2(src_f, os.path.join(live_layouts, fn))
            os.makedirs(cfg_dir, exist_ok=True)
            eff_cfg = cfg or self.get_atmosphere_config()
            with open(os.path.join(cfg_dir, "horror-night.toml"), "w", encoding="utf-8") as f:
                f.write(self.render_atmosphere_toml(eff_cfg))
        else:
            if os.path.isfile(active_dll):
                os.makedirs(disabled_dir, exist_ok=True)
                shutil.move(active_dll, disabled_dll)
            if os.path.isdir(live_vis):
                shutil.rmtree(live_vis, ignore_errors=True)
            for fn in loadscreen_files:
                live_f = os.path.join(live_layouts, fn)
                if os.path.isfile(live_f):
                    try:
                        os.remove(live_f)
                    except OSError:
                        pass

        return {
            "addon_applied": True,
            "addon_enabled": bool(enabled),
            "dll_installed": os.path.isfile(active_dll) or os.path.isfile(disabled_dll),
            "vis_installed": os.path.isdir(src_vis),
        }

    def _d2rl_state_path(self) -> str:
        return os.path.join(self.config["d2r_game_dir"], "d2rloader", "data", "state.json")

    def _snapshot_d2rl_state(self) -> None:
        """Save the user's pre-Castalia d2rloader/data/state.json multiplayer fields so other mods are unaffected."""
        if os.path.isfile(self.d2rl_state_backup_path):
            return
        st_path = self._d2rl_state_path()
        if not os.path.isfile(st_path):
            self._save_json(self.d2rl_state_backup_path, {"existed": False, "multiplayer": None})
            return
        st = self._load_json(st_path, {})
        mp = st.get("multiplayer") if isinstance(st, dict) else None
        self._save_json(
            self.d2rl_state_backup_path,
            {"existed": True, "multiplayer": mp if isinstance(mp, dict) else None},
        )

    def _restore_d2rl_state(self) -> None:
        """Restore d2rloader/data/state.json back to its exact pre-Castalia multiplayer fields."""
        if not os.path.isfile(self.d2rl_state_backup_path):
            return
        try:
            bk = self._load_json(self.d2rl_state_backup_path, {})
            st_path = self._d2rl_state_path()
            if not bk.get("existed"):
                if os.path.isfile(st_path):
                    os.remove(st_path)
            elif os.path.isfile(st_path):
                st = self._load_json(st_path, {})
                if isinstance(st, dict):
                    orig_mp = bk.get("multiplayer")
                    if orig_mp is None:
                        st.pop("multiplayer", None)
                    else:
                        st["multiplayer"] = orig_mp
                    self._save_json(st_path, st)
        except Exception:
            pass
        finally:
            try:
                os.remove(self.d2rl_state_backup_path)
            except OSError:
                pass

    @staticmethod
    def _build_semantic_game_name(campaign: Dict[str, Any], diff_idx: int = 0) -> str:
        """
        Build a deterministic unique D2R game name (<=15 chars) ending in the campaign's 4-char ID suffix:
          - Pilgrimage: Cas-<WP>-<4char>  (e.g. Cas-A3NM-61a3)
          - Open Party: Cas-<N|NM|H>-<4char>  (e.g. Cas-NM-e681, Cas-H-e681)
        """
        cid = str(campaign.get("id") or "")
        suffix = cid.rsplit("-", 1)[-1][:4] if "-" in cid else "0000"
        mode = str(campaign.get("campaign_mode") or "pilgrimage").strip().lower()
        if mode == "open":
            diff_tag = ("N", "NM", "H")[max(0, min(2, int(diff_idx)))]
            return f"Cas-{diff_tag}-{suffix}"[:15]
        wp = str(campaign.get("current_wp", "a1n")).upper()
        return f"Cas-{wp}-{suffix}"[:15]

    @staticmethod
    def _generate_session_password() -> str:
        """Generate a short, unambiguous 6-char session password for Pilgrimage hosting."""
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
        return "".join(secrets.choice(alphabet) for _ in range(6))

    @staticmethod
    def _highest_unlocked_difficulty(char_telem: Optional[Dict[str, Any]]) -> int:
        """Return 2 (Hell) if NM Baal cleared, 1 (Nightmare) if Normal Baal cleared, else 0 (Normal)."""
        if not isinstance(char_telem, dict):
            return 0
        if char_telem.get("nm_baal_cleared"):
            return 2
        if char_telem.get("normal_baal_cleared"):
            return 1
        return 0

    def write_launch_intent(
        self,
        campaign: Optional[Dict[str, Any]],
        is_host: bool,
        selected_char_telem: Optional[Dict[str, Any]] = None,
        session_password: Optional[str] = None,
    ) -> Optional[str]:
        """Write or clear mods/castalia/d2rloader/config/castalia_launch_intent.json for castalia.dll."""
        intent_dir = os.path.join(self._mod_dir(), "d2rloader", "config")
        intent_path = os.path.join(intent_dir, "castalia_launch_intent.json")
        if campaign is None:
            if os.path.isfile(intent_path):
                os.remove(intent_path)
            self._restore_d2rl_state()
            return None

        mode = str(campaign.get("campaign_mode") or "pilgrimage").strip().lower()
        is_open = mode == "open"
        wp = str(campaign.get("current_wp", "a1n")).lower()
        if is_open and selected_char_telem is not None:
            diff_idx = self._highest_unlocked_difficulty(selected_char_telem)
        else:
            diff_idx = 1 if wp.endswith("nm") else (2 if wp.endswith("h") else 0)

        game_name = self._build_semantic_game_name(campaign, diff_idx=diff_idx)
        # D2R's native CreateNewEmptyGame hard-rejects descriptions > 31 bytes (szGameDesc[32]).
        if is_open:
            description = "Castalia Open | d2r-castalia"[:31]
            password = ""
            max_players = int(campaign.get("max_seats") or 8)
        else:
            description = "Castalia Pilg | d2r-castalia"[:31]
            if is_host:
                password = str(session_password or "").strip()[:15]
            else:
                password = str(campaign.get("live_password") or session_password or "").strip()[:15]
            max_players = int(campaign.get("max_seats") or 5)

        join_host, join_port = self.parse_host_port(str(campaign.get("live_join_info") or ""))
        payload = {
            "mode": "host" if is_host else "join",
            "campaign_id": str(campaign.get("id", "")),
            "campaign_mode": mode,
            "game_name": game_name,
            "description": description,
            "password": password,
            "difficulty": diff_idx,
            "unlisted": False,
            "lan_only": False,
            "max_players": max_players,
            "level_diff_enabled": False,
            "game_id": join_host,
            "game_port": join_port,
        }
        os.makedirs(intent_dir, exist_ok=True)
        self._save_json(intent_path, payload)

        # Also pre-populate D2RLoader's native multiplayer form state (d2rloader/data/state.json)
        # so Host Game Name, Password, Description, Difficulty, Max Players, Listed/LAN flags —
        # and Joiner Direct Join address — are already filled in the instant Multiplayer auto-opens!
        try:
            d2rl_state_path = self._d2rl_state_path()
            d2rl_root = os.path.join(self.config["d2r_game_dir"], "d2rloader")
            if os.path.isdir(d2rl_root):
                os.makedirs(os.path.dirname(d2rl_state_path), exist_ok=True)
                self._snapshot_d2rl_state()
                st = self._load_json(d2rl_state_path, {})
                if not isinstance(st, dict):
                    st = {}
                st.setdefault("version", 1)
                st.setdefault("tutorialSeen", True)
                st.setdefault("routerProtocol", "none")
                mp = st.get("multiplayer")
                if not isinstance(mp, dict):
                    mp = {}
                if is_host:
                    mp["gameName"] = game_name
                    mp["password"] = password
                    mp["description"] = description
                    mp["difficulty"] = diff_idx
                    mp["maxPlayers"] = max_players
                    mp["levelDifferenceEnabled"] = False
                    mp["unlisted"] = False
                    mp["lanOnly"] = False
                elif join_host:
                    mp["directJoinAddress"] = join_host
                st["multiplayer"] = mp
                self._save_json(d2rl_state_path, st)
        except Exception:
            pass
        return intent_path

    @staticmethod
    def _parse_semver(ver: str) -> Optional[Tuple[int, int, int]]:
        m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", str(ver or "").strip())
        if not m:
            return None
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))

    def _auto_bump_campaign_version(self, campaign: Dict[str, Any]) -> Optional[str]:
        """
        If a newer published GitHub release exists within the same MAJOR.MINOR line
        (e.g. 0.4.1 -> 0.4.2, but NOT 0.4.x -> 0.5.0 or 1.0.0), automatically bump the
        campaign's pinned castalia_version so Host and joining guests stay in sync.
        """
        cur_ver = str(campaign.get("castalia_version") or "").lstrip("v")
        cur_tuple = self._parse_semver(cur_ver)
        if not cur_tuple:
            return None
        try:
            rels = self.list_github_releases()
        except Exception:
            return None
        best_tuple = cur_tuple
        best_ver: Optional[str] = None
        for rel in rels:
            # Only auto-bump to published releases that guests can actually download
            if not rel.get("zip_url"):
                continue
            rv = str(rel.get("version") or "").lstrip("v")
            rt = self._parse_semver(rv)
            if not rt:
                continue
            if rt[0] == cur_tuple[0] and rt[1] == cur_tuple[1] and rt > best_tuple:
                best_tuple = rt
                best_ver = rv
        if not best_ver:
            return None
        try:
            self.update_campaign(campaign["id"], {"castalia_version": best_ver})
            campaign["castalia_version"] = best_ver
            return best_ver
        except Exception:
            return None

    @staticmethod
    def pilgrimage_victory_met(telem: Dict[str, Any], scope: Optional[str] = "full") -> bool:
        sc = str(scope or "full").strip().lower()
        if sc == "normal":
            return bool(telem.get("normal_baal_cleared"))
        if sc == "nightmare":
            return bool(telem.get("nm_baal_cleared"))
        return bool(telem.get("hell_baal_cleared"))

    def _pending_sync_path(self, campaign_id: str) -> str:
        return os.path.join(self.profile_dir_for(campaign_id), ".pending_sync.json")

    def flush_pending_sync(self, campaign_id: str) -> Dict[str, Any]:
        """
        Replay any post-session telemetry or end-session rollover that failed due to
        a transient network outage at D2R exit, *only* if the local .d2s SHA-256 still
        matches the exact hash recorded when D2R exited (preserving tamper detection).
        """
        path = self._pending_sync_path(campaign_id)
        if not os.path.isfile(path):
            return {"flushed": False}
        pending = self._load_json(path, {})
        if not isinstance(pending, dict) or not pending:
            try:
                os.remove(path)
            except Exception:
                pass
            return {"flushed": False}

        pdir = self.profile_dir_for(campaign_id)
        rec_name = str(pending.get("char_name") or "").strip()
        rec_hash = str(pending.get("char_hash") or "").strip()
        if rec_name and rec_hash:
            target_low = f"{rec_name.lower()}.d2s"
            d2s_path = next(
                (os.path.join(pdir, fn) for fn in os.listdir(pdir) if fn.lower() == target_low),
                None,
            )
            if not d2s_path or _sha256_file(d2s_path) != rec_hash:
                # Local .d2s was altered *after* the offline exit — drop pending sync so
                # verify_pilgrimage_integrity flags the mismatch honestly.
                try:
                    os.remove(path)
                except Exception:
                    pass
                return {"flushed": False, "tampered": True}

        flushed_any = False
        still_pending = False
        if pending.get("telemetry_pending") and isinstance(pending.get("telemetry_char"), dict):
            try:
                self.send_telemetry(campaign_id, pending["telemetry_char"])
                pending["telemetry_pending"] = False
                flushed_any = True
            except Exception:
                still_pending = True

        if pending.get("end_session_pending") and isinstance(pending.get("end_session_kwargs"), dict):
            try:
                self.end_session(campaign_id, **pending["end_session_kwargs"])
                pending["end_session_pending"] = False
                flushed_any = True
            except Exception:
                still_pending = True

        if not still_pending:
            try:
                os.remove(path)
            except Exception:
                pass
        elif flushed_any:
            self._save_json(path, pending)
        return {"flushed": flushed_any, "still_pending": still_pending}

    def verify_pilgrimage_integrity(
        self,
        campaign_id: str,
        campaign: Optional[Dict[str, Any]] = None,
        consume_crash_marker: bool = False,
        selected_char: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Pre-launch Pilgrimage integrity verification for both Host and Joiners:
          - First flushes any pending offline post-session sync (if .d2s still matches exit hash).
          - Host: checks locked `host_char_name` & `.d2s` SHA-256 continuity (crash recovery exempt).
          - Joiner: requires Host to be LIVE (`waiting_for_live`) and checks RSVP `.d2s` SHA-256 continuity
            before launch (`blocked=True` so a tampered Joiner cannot taint the party's Pilgrimage run).
        """
        flush_res = self.flush_pending_sync(campaign_id)
        if flush_res.get("flushed"):
            camp = self.get_campaign(campaign_id)
            if isinstance(campaign, dict):
                campaign.update(camp)
        else:
            camp = campaign or self.get_campaign(campaign_id)
        if str(camp.get("campaign_mode") or "open").lower() != "pilgrimage":
            return {"ok": True, "skipped": True}

        is_host = bool(camp.get("is_host")) or bool(self.get_token(campaign_id, "host_token"))
        pdir = self.profile_dir_for(campaign_id)
        crash_marker = os.path.join(pdir, ".crash_recovered")
        crash_exempt = os.path.isfile(crash_marker)
        if crash_exempt and consume_crash_marker:
            try:
                os.remove(crash_marker)
            except Exception:
                pass

        def _find_d2s(expected_name: str) -> Optional[str]:
            target_low = f"{expected_name.lower()}.d2s"
            for fn in os.listdir(pdir):
                if fn.lower() == target_low:
                    return os.path.join(pdir, fn)
            return None

        if is_host:
            locked_name = str(camp.get("host_char_name") or "").strip()
            expected_hash = str(camp.get("host_char_hash") or "").strip()
            if not locked_name or not expected_hash:
                return {"ok": True, "role": "host", "initial": True}
            if selected_char and selected_char.strip().lower() != locked_name.lower():
                return {
                    "ok": False,
                    "role": "host",
                    "blocked": True,
                    "reason": f"This Pilgrimage is locked to Host character '{locked_name}'. Select '{locked_name}' to launch.",
                }
            d2s_path = _find_d2s(locked_name)
            if not d2s_path:
                return {
                    "ok": False,
                    "role": "host",
                    "blocked": False,
                    "reason": f"Locked Pilgrimage character '{locked_name}.d2s' was removed or swapped.",
                }
            if crash_exempt:
                return {"ok": True, "role": "host", "crash_exempt": True, "char_name": locked_name}
            actual_hash = _sha256_file(d2s_path)
            if actual_hash != expected_hash:
                return {
                    "ok": False,
                    "role": "host",
                    "blocked": False,
                    "reason": f"Host character '{locked_name}.d2s' was modified outside of a campaign session.",
                }
            return {"ok": True, "role": "host", "char_name": locked_name, "char_hash": actual_hash}

        # Joiner checks
        if str(camp.get("status") or "").lower() != "live" or str(camp.get("live_state") or "").lower() != "in_game":
            return {
                "ok": False,
                "role": "joiner",
                "blocked": True,
                "waiting_for_live": True,
                "reason": "Waiting for Host to create the game before launching into a Pilgrimage campaign.",
            }
        if not str(camp.get("live_join_info") or "").strip():
            return {
                "ok": False,
                "role": "joiner",
                "blocked": True,
                "reason": "A confirmed RSVP is required to join a Pilgrimage campaign.",
            }
        rsvp_id = self.get_token(campaign_id, "rsvp_id")
        rsvps = camp.get("rsvps") or []
        my_rsvp = next((r for r in rsvps if r.get("id") == rsvp_id), None)
        if my_rsvp and my_rsvp.get("char_name") and selected_char and selected_char.strip().lower() != str(my_rsvp["char_name"]).strip().lower():
            return {
                "ok": False,
                "role": "joiner",
                "blocked": True,
                "reason": f"Your Pilgrimage RSVP is locked to '{my_rsvp['char_name']}'. Select '{my_rsvp['char_name']}' to launch.",
            }
        if my_rsvp and my_rsvp.get("char_hash") and my_rsvp.get("char_name"):
            cname = str(my_rsvp["char_name"]).strip()
            expected_hash = str(my_rsvp["char_hash"]).strip()
            d2s_path = _find_d2s(cname)
            if not d2s_path:
                return {
                    "ok": False,
                    "role": "joiner",
                    "blocked": True,
                    "reason": f"Your Pilgrimage character '{cname}.d2s' is missing from this campaign profile.",
                }
            if not crash_exempt:
                actual_hash = _sha256_file(d2s_path)
                if actual_hash != expected_hash:
                    return {
                        "ok": False,
                        "role": "joiner",
                        "blocked": True,
                        "reason": f"Your Pilgrimage character '{cname}.d2s' was modified outside of a campaign session and cannot join this Pilgrimage run.",
                    }
        return {"ok": True, "role": "joiner"}

    @staticmethod
    def _is_d2r_running_windows() -> bool:
        """True if D2R.exe is currently running on Windows."""
        if sys.platform != "win32":
            return False
        try:
            res = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq D2R.exe", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return "d2r.exe" in (res.stdout or "").lower()
        except Exception:
            return False

    @classmethod
    def _wait_for_d2r_exit_windows(cls, spawn_grace_s: float = 12.0, poll_s: float = 2.0) -> None:
        """
        On Windows, D2RLoader.exe can spawn D2R.exe and exit early. Wait for D2R.exe
        to appear (up to spawn_grace_s) and then block until D2R.exe exits before
        syncing saves back or tearing down TcpGuard / launch rules.
        """
        if sys.platform != "win32":
            return
        deadline = time.monotonic() + spawn_grace_s
        saw_d2r = False
        while time.monotonic() < deadline:
            if cls._is_d2r_running_windows():
                saw_d2r = True
                break
            time.sleep(0.5)
        if not saw_d2r:
            return
        while cls._is_d2r_running_windows():
            time.sleep(poll_s)

    def preflight_host_ports(self, target: str) -> None:
        """
        Verify both reserved hosting ports (4000 for Castalia TCP Guard, 4001 for D2RLoader host)
        are free before launching a Host session. No-op for Solo or Joiners.
        """
        if not target or target == "solo" or not self.get_token(target, "host_token"):
            return
        try:
            check_port_available("0.0.0.0", RESERVED_PUBLIC_PORT)
        except OSError as exc:
            raise RuntimeError(
                f"Port {RESERVED_PUBLIC_PORT} (reserved for Castalia TCP Guard) is already in use ({exc}). "
                f"Close any standalone d2r-tcp-guard or other process using port {RESERVED_PUBLIC_PORT} and retry."
            ) from exc
        try:
            check_port_available("127.0.0.1", RESERVED_HOST_PORT)
        except OSError as exc:
            raise RuntimeError(
                f"Port {RESERVED_HOST_PORT} (reserved for D2RLoader host) is already in use ({exc}). "
                f"Close any other D2R or proxy process using port {RESERVED_HOST_PORT} and retry."
            ) from exc

    def launch_session(
        self,
        target: str,
        dry_run: bool = False,
        allow_invalidate: bool = False,
        selected_char: Optional[str] = None,
    ) -> Dict[str, Any]:
        if dry_run:
            return self._launch_session_inner(
                target,
                dry_run=True,
                allow_invalidate=allow_invalidate,
                selected_char=selected_char,
            )
        with self._active_sessions_lock:
            if self._active_sessions > 0:
                raise RuntimeError("Diablo II: Resurrected is already running.")
            self._active_sessions += 1
        try:
            return self._launch_session_inner(
                target,
                dry_run=False,
                allow_invalidate=allow_invalidate,
                selected_char=selected_char,
            )
        finally:
            with self._active_sessions_lock:
                self._active_sessions = max(0, self._active_sessions - 1)

    def check_join_difficulty_eligibility(
        self,
        target: str,
        char_name: Optional[str] = None,
        campaign: Optional[Dict[str, Any]] = None,
        char_telem: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        For Open Party Joiners, require the Host to be IN GAME and verify the selected character
        has unlocked the Host's live difficulty (0=Normal, 1=Nightmare, 2=Hell).
        """
        if not target or target == "solo":
            return {"ok": True}
        camp = campaign or self.get_campaign(target)
        is_host = bool(camp.get("is_host")) or bool(self.get_token(target, "host_token"))
        mode = str(camp.get("campaign_mode") or "pilgrimage").strip().lower()
        if is_host or mode != "open":
            return {"ok": True}
        if str(camp.get("status") or "").lower() != "live" or str(camp.get("live_state") or "").lower() != "in_game":
            return {
                "ok": False,
                "reason": "Waiting for Host to create the game before joining.",
            }
        live_diff = camp.get("live_difficulty")
        if live_diff not in (0, 1, 2):
            return {"ok": True}
        telem = char_telem
        if telem is None and char_name:
            chars = self.list_profile_chars(target)
            telem = next((c for c in chars if str(c.get("char_name") or "").lower() == char_name.lower()), None)
        unlocked = self._highest_unlocked_difficulty(telem)
        if unlocked < int(live_diff):
            diff_label = ("Normal", "Nightmare", "Hell")[int(live_diff)]
            req_boss = "Normal Baal" if int(live_diff) == 1 else "Nightmare Baal"
            cname = char_name or (telem.get("char_name") if isinstance(telem, dict) else "Selected character")
            return {
                "ok": False,
                "reason": f"Host is in {diff_label} — '{cname}' has not cleared {req_boss} yet. Pick a {diff_label} character or create one below.",
            }
        return {"ok": True}

    def _launch_session_inner(
        self,
        target: str,
        dry_run: bool = False,
        allow_invalidate: bool = False,
        selected_char: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Full launch lifecycle:
          1. If campaign: fetch snapshot, require & lock a selected character, auto-bump patch version
             (same MAJOR.MINOR) for Host, verify Pilgrimage integrity (LIVE gate + .d2s SHA-256 continuity),
             sync pinned mod version, write castalia_launch_intent.json, apply mode-specific d2rloader.toml
             & Settings.json rules
          2. Swap isolated save profile (mounting ONLY `chosen_char` for Co-Op) into live mods/castalia/
          3. Launch D2RLoader (via bin/d2r-mod --coop on Linux or D2RLoader.exe on Windows)
          4. On exit: restore launch rules, clear intent, sync saves back, restore full Solo saves,
             parse .d2s telemetry + hash & auto-roll Host
        """
        campaign = None
        is_host = False
        copied_game_id = None
        join_port = 4000
        launch_rules_snapshot = None
        chosen_char: Optional[str] = None
        chosen_char_telem: Optional[Dict[str, Any]] = None
        session_password: Optional[str] = None

        if not dry_run:
            loader_ver = self.detect_d2rloader_version(self.config.get("d2r_game_dir", ""))
            compat = self.check_d2rloader_compat(loader_ver)
            if compat == "too_old":
                raise RuntimeError(
                    f"Castalia requires D2RLoader 1.4.2-beta – 1.4.x (detected {loader_ver}). "
                    f"Download D2RLoader 1.4.2-beta here: {self.D2RLOADER_DOWNLOAD_URL} "
                    "and extract it into your Diablo II Resurrected folder."
                )
            if compat == "too_new":
                raise RuntimeError(
                    f"Castalia currently supports D2RLoader 1.4.2-beta – 1.4.x (detected {loader_ver}, "
                    "which is not yet supported). Until Castalia updates for 1.5.x, download D2RLoader 1.4.2-beta "
                    f"here: {self.D2RLOADER_DOWNLOAD_URL} and extract it into your Diablo II Resurrected folder."
                )

        if target != "solo":
            chosen_char = self.resolve_launch_char(target, selected_char=selected_char)
            if not dry_run and not chosen_char:
                raise ValueError("Please select or create a character before launching Co-Op.")
            if chosen_char:
                self.set_selected_char(target, chosen_char)
                profile_chars = self.list_profile_chars(target)
                chosen_char_telem = next(
                    (c for c in profile_chars if str(c.get("char_name") or "").lower() == chosen_char.lower()),
                    None,
                )
            campaign = self.get_campaign(target)
            is_host = bool(campaign.get("is_host"))
            is_pilgrimage = str(campaign.get("campaign_mode") or "pilgrimage").strip().lower() == "pilgrimage"
            if is_host and is_pilgrimage:
                session_password = self._generate_session_password()
            if is_host and not dry_run:
                self._auto_bump_campaign_version(campaign)
            if not dry_run and not is_host and not is_pilgrimage:
                elig = self.check_join_difficulty_eligibility(
                    target,
                    char_name=chosen_char,
                    campaign=campaign,
                    char_telem=chosen_char_telem,
                )
                if not elig.get("ok"):
                    raise ValueError(elig.get("reason") or "Character cannot join this difficulty.")
            if not dry_run and is_pilgrimage:
                chk = self.verify_pilgrimage_integrity(
                    target,
                    campaign=campaign,
                    consume_crash_marker=True,
                    selected_char=chosen_char,
                )
                if not chk.get("ok"):
                    if chk.get("blocked") or not allow_invalidate:
                        raise ValueError(chk.get("reason") or "Pilgrimage integrity check failed.")
                    try:
                        self.update_campaign(target, {"pilgrimage_invalidated_reason": chk["reason"]})
                        campaign["pilgrimage_invalidated_reason"] = chk["reason"]
                    except Exception:
                        pass
            ver_status = self.ensure_version_installed(campaign["castalia_version"], active_target=target)
            if campaign.get("live_join_info") and not is_host:
                join_host, join_port = self.parse_host_port(str(campaign["live_join_info"]))
                copied_game_id = join_host
                # For password-protected Pilgrimages, copy the session password to clipboard so
                # Joiners can Ctrl+V straight into the password prompt (IP is already pre-filled!).
                live_pw = str(campaign.get("live_password") or "").strip()
                if is_pilgrimage and live_pw:
                    self.copy_to_clipboard(live_pw)
                else:
                    self.copy_to_clipboard(join_host)
        else:
            ver_status = "dev_local" if self.is_dev_mode else "solo_current"
            if not dry_run and not self.is_dev_mode:
                try:
                    env = self.detect_d2r_env()
                    inst = str(env.get("installed_mod_version") or "").lstrip("v")
                    rels = self.list_github_releases()
                    latest = next((r["version"] for r in rels if r.get("zip_url")), None)
                    target_ver = latest if (latest and self._semver_tuple(latest) > self._semver_tuple(inst)) else (inst or latest)
                    if target_ver:
                        ver_status = self.ensure_version_installed(target_ver)
                except Exception:
                    pass

        tcp_guard: Optional[TcpGuardThread] = None
        if campaign and is_host and not dry_run:
            self.ensure_playit_running()
            tcp_guard = TcpGuardThread(
                listen_host="0.0.0.0",
                listen_port=RESERVED_PUBLIC_PORT,
                target_host="127.0.0.1",
                target_port=RESERVED_HOST_PORT,
            )
            tcp_guard.start()

        try:
            swap_target, use_shared_stash = self.resolve_profile_for_target(target, campaign=campaign)
            pid = self.swap_to_profile(swap_target, shared_stash=use_shared_stash, selected_char=chosen_char)
            intent_path = self.write_launch_intent(
                campaign,
                is_host,
                selected_char_telem=chosen_char_telem,
                session_password=session_password,
            )
            if campaign and is_host and intent_path:
                intent_data = self._load_json(intent_path, {})
                if intent_data.get("game_name"):
                    self.copy_to_clipboard(intent_data["game_name"])
            if campaign and not dry_run:
                launch_rules_snapshot = self.apply_launch_rules(
                    campaign,
                    is_host=is_host,
                    join_port=join_port,
                    persist_to_active_profile=True,
                )
            elif not campaign and not dry_run:
                try:
                    self._apply_d2rloader_toml_overrides({"d2rloader": {"default_mod": self.mod_name}})
                    self._apply_settings_json_overrides({"Offline Desecrated Zones Enabled": 0})
                    self.apply_expedition_mode_addon(self.get_solo_expedition_enabled())
                    self.apply_atmosphere_addon(bool(self.get_atmosphere_config().get("enabled", True)))
                except Exception:
                    pass
            result: Dict[str, Any] = {
                "profile_id": pid,
                "selected_char": chosen_char,
                "version_status": ver_status,
                "copied_game_id": copied_game_id,
                "launch_intent_path": intent_path,
                "dry_run": dry_run,
            }
            if dry_run:
                return result

            stop_evt = threading.Event()
            tail_thread = None
            hosted_char_names: List[str] = []
            if campaign and is_host:
                host_addr = (self.config.get("host_connect_address") or "").strip()
                try:
                    self._refresh_playit_tunnel_if_stale()
                    self.go_live(target, host_addr, live_state="lobby", live_password=session_password or "")
                except Exception:
                    pass
                tail_thread = threading.Thread(
                    target=self._tail_d2rloader_log_for_game_id,
                    args=(
                        target,
                        stop_evt,
                        hosted_char_names,
                        "lobby",
                        host_addr,
                        campaign.get("current_level"),
                        campaign.get("current_wp"),
                    ),
                    daemon=True,
                )
                tail_thread.start()

            # System items (cc1..cc4, est, starter kits) are provisioned natively at runtime by castalia.dll (ItemService).
            prev_chat_toml: Dict[str, Dict[str, Optional[str]]] = {}
            try:
                prev_chat_toml = self._apply_d2rloader_toml_overrides(
                    {
                        "d2rloader.developer.logs": {"chat_messages": bool(self.config.get("telemetry_enabled", True))},
                        "d2rcore.player": {"drop_mercenary_equipment_on_hire": False},
                    }
                )
            except Exception:
                pass
            pre_chars = {
                str(c.get("char_name") or ""): c
                for c in self.list_profile_chars(target)
                if c.get("char_name")
            }
            d2r_log_path = os.path.join(self.config["d2r_game_dir"], "d2rloader", "logs", "d2rloader.log")
            d2r_log_offset = os.path.getsize(d2r_log_path) if os.path.isfile(d2r_log_path) else 0
            session_t0 = time.monotonic()
            session_timeline: List[Dict[str, Any]] = []
            timeline_thread = None
            if self.config.get("telemetry_enabled", True):
                timeline_thread = threading.Thread(
                    target=self._collect_session_timeline,
                    args=(stop_evt, session_t0, d2r_log_path, d2r_log_offset, session_timeline),
                    daemon=True,
                )
                timeline_thread.start()
            try:
                d2r_mod_bin = os.path.join(REPO_ROOT, "bin", "d2r-mod")
                if sys.platform != "win32" and os.path.isfile(d2r_mod_bin):
                    cmd = ["bash", d2r_mod_bin, "--mod", self.mod_name]
                    if campaign:
                        cmd.append("--coop")
                    subprocess.run(cmd, check=False)
                else:
                    loader_exe = os.path.join(self.config["d2r_game_dir"], "D2RLoader.exe")
                    if not os.path.isfile(loader_exe):
                        raise RuntimeError(
                            f"D2RLoader.exe not found in '{self.config['d2r_game_dir']}'. "
                            "Install D2RLoader (https://d2rloader.net/) into your D2R folder "
                            "or update your D2R Game Directory in Settings."
                        )
                    subprocess.run(
                        [loader_exe, "-mod", self.mod_name, "-txt"],
                        cwd=self.config["d2r_game_dir"],
                        check=False,
                    )
                    self._wait_for_d2r_exit_windows()
            finally:
                session_seconds = max(0, int(round(time.monotonic() - session_t0)))
                stop_evt.set()
                if tail_thread:
                    tail_thread.join(timeout=2)
                if timeline_thread:
                    timeline_thread.join(timeout=2)
                if prev_chat_toml:
                    try:
                        self._apply_d2rloader_toml_overrides(prev_chat_toml, raw_literals=True)
                    except Exception:
                        pass
                self.restore_launch_rules(launch_rules_snapshot)
                self.write_launch_intent(None, False)
                self.sync_back_active_profile()
                if pid != "solo" or chosen_char:
                    self._restore_solo_to_live()
        finally:
            if tcp_guard is not None:
                tcp_guard.stop()

        # Post-exit .d2s telemetry, SHA-256 hash update & Host auto-rollover
        chars = self.list_profile_chars(target)
        latest_any = next(
            (c for c in chars if chosen_char and str(c.get("char_name") or "").lower() == chosen_char.lower()),
            chars[0] if chars else None,
        )
        local_char_name = str(latest_any.get("char_name") or "").strip() if latest_any else (chosen_char or "")
        # Count ONLY local player's own deaths in d2rloader.log (filtering by local_char_name prevents
        # double-counting party members' deaths in co-op; never prints, stores, or transmits chat text or name)
        log_deaths = 0
        if self.config.get("telemetry_enabled", True) and local_char_name and os.path.isfile(d2r_log_path):
            try:
                cur_sz = os.path.getsize(d2r_log_path)
                seek_pos = d2r_log_offset if cur_sz >= d2r_log_offset else 0
                with open(d2r_log_path, "r", encoding="utf-8", errors="ignore") as _lf:
                    _lf.seek(seek_pos)
                    _chunk = _lf.read()
                _death_re = re.compile(rf"\b{re.escape(local_char_name)}\s+was slain by\b", re.IGNORECASE)
                log_deaths = sum(1 for _ln in _chunk.splitlines() if _death_re.search(_ln))
            except Exception:
                log_deaths = 0
        pre_match = pre_chars.get(local_char_name) if local_char_name else None
        newly_died = bool(latest_any and latest_any.get("has_died") and not (pre_match and pre_match.get("has_died")))
        timeline_deaths = max((int(pt.get("deaths") or 0) for pt in session_timeline), default=0)
        zstat_deaths = sum(int(pt.get("zdeaths") or 0) for pt in session_timeline)
        session_deaths = max(log_deaths, timeline_deaths, zstat_deaths, 1 if newly_died else 0)
        try:
            _loc_status = self.detect_d2r_env()
            _mod_ver = str(_loc_status.get("installed_mod_version") or "")
            if os.environ.get("CASTALIA_LAUNCHER_DEV") == "1" and _mod_ver and not _mod_ver.endswith("-dev"):
                _mod_ver = f"{_mod_ver}-dev"
            _exp_on = bool(campaign.get("expedition_mode")) if campaign else bool(self.get_solo_expedition_enabled())
            _atm_on = bool(campaign.get("atmosphere_addon")) if campaign else bool(self.get_atmosphere_config().get("enabled", True))
            self.report_anonymous_session(
                mode="campaign" if campaign else "solo",
                session_seconds=session_seconds,
                pre_char=pre_match,
                post_char=latest_any,
                session_deaths=session_deaths,
                campaign_id=target if campaign else None,
                expedition_mode=_exp_on,
                atmosphere_addon=_atm_on,
                mod_version=_mod_ver,
                timeline=session_timeline,
            )
        except Exception:
            pass
        if campaign and chars:
            latest_char = chars[0]
            char_hash = None
            if latest_char.get("path") and os.path.isfile(latest_char["path"]):
                try:
                    char_hash = _sha256_file(latest_char["path"])
                    latest_char["char_hash"] = char_hash
                except Exception:
                    char_hash = None
            result["post_session_char"] = latest_char
            telemetry_failed = False
            end_session_failed = False
            end_session_kwargs: Optional[Dict[str, Any]] = None
            try:
                self.send_telemetry(target, latest_char)
            except Exception as e:
                result["telemetry_error"] = str(e)
                telemetry_failed = True
            if is_host and latest_char.get("char_level"):
                inval_reason = None
                locked_name = str(campaign.get("host_char_name") or "").strip()
                if str(campaign.get("campaign_mode") or "open").lower() == "pilgrimage" and locked_name:
                    swapped = next((n for n in hosted_char_names if n.lower() != locked_name.lower()), None)
                    if swapped:
                        inval_reason = f"Host launched a game with '{swapped}' instead of locked Pilgrimage character '{locked_name}'."
                end_session_kwargs = {
                    "current_level": int(latest_char["char_level"]),
                    "current_wp": str(latest_char["char_wp"]),
                    "has_cube": bool(latest_char.get("has_cube", False)),
                    "host_progress_b64": latest_char.get("host_progress_b64"),
                    "session_seconds": session_seconds,
                    "host_char_name": str(latest_char.get("char_name") or "") or None,
                    "host_char_hash": char_hash,
                    "pilgrimage_invalidated_reason": inval_reason,
                }
                try:
                    rolled = self.end_session(target, **end_session_kwargs)
                    result["host_rollover"] = rolled
                except Exception as e:
                    result["rollover_error"] = str(e)
                    end_session_failed = True
                if self.pilgrimage_victory_met(latest_char, campaign.get("pilgrimage_scope")) and not inval_reason and not campaign.get("pilgrimage_invalidated_reason"):
                    result["hell_baal_victory_prompt"] = True
            if telemetry_failed or end_session_failed:
                telemetry_snapshot = None
                if telemetry_failed:
                    telemetry_snapshot = {
                        "char_name": latest_char.get("char_name"),
                        "char_class": latest_char.get("char_class"),
                        "char_level": latest_char.get("char_level"),
                        "char_wp": latest_char.get("char_wp"),
                        "build_summary": latest_char.get("build_summary"),
                        "char_hash": char_hash,
                    }
                try:
                    self._save_json(
                        self._pending_sync_path(target),
                        {
                            "char_name": str(latest_char.get("char_name") or ""),
                            "char_hash": char_hash or "",
                            "telemetry_pending": telemetry_failed,
                            "telemetry_char": telemetry_snapshot,
                            "end_session_pending": end_session_failed,
                            "end_session_kwargs": end_session_kwargs if end_session_failed else None,
                            "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        },
                    )
                    result["pending_sync_saved"] = True
                except Exception:
                    pass
            else:
                try:
                    ps_path = self._pending_sync_path(target)
                    if os.path.isfile(ps_path):
                        os.remove(ps_path)
                except Exception:
                    pass
        elif campaign and is_host:
            try:
                result["host_rollover"] = self.end_session(target, session_seconds=session_seconds)
            except Exception as e:
                result["rollover_error"] = str(e)
                try:
                    self._save_json(
                        self._pending_sync_path(target),
                        {
                            "char_name": "",
                            "char_hash": "",
                            "telemetry_pending": False,
                            "telemetry_char": None,
                            "end_session_pending": True,
                            "end_session_kwargs": {"session_seconds": session_seconds},
                            "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        },
                    )
                    result["pending_sync_saved"] = True
                except Exception:
                    pass
        return result
