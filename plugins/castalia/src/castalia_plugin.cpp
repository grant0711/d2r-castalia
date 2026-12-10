// Castalia Unified Core Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Combines:
//   1. Always-on live zone transition logging (`[Castalia] zone=<LevelId>`) for Standard & Expedition Mode
//   2. Auto-Host & in-game Host/Join Guide (`castalia_launch_intent.json`)
//   3. Expedition Mode (field Waypoint removal + 15s one-way Summoning Stone portals),
//      toggled via `mods/castalia/d2rloader/config/castalia_plugin.json` (`{"expedition_mode": true/false}`).

#include "castalia_modules.h"

#include <D2RLPlugin/api.h>
#include <windows.h>
#include <fstream>
#include <sstream>
#include <string>

namespace castalia {

std::string GetModD2RLoaderDir() {
	static std::string cached;
	if (!cached.empty()) return cached;

	HMODULE hMod = nullptr;
	if (GetModuleHandleExA(
			GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
			reinterpret_cast<LPCSTR>(&GetModD2RLoaderDir),
			&hMod) && hMod) {
		char buf[MAX_PATH] = {};
		DWORD len = GetModuleFileNameA(hMod, buf, MAX_PATH);
		if (len > 0 && len < MAX_PATH) {
			std::string p(buf, len);
			// Strip filename (e.g. \castalia.dll) -> ...\d2rloader\plugins
			size_t slash = p.find_last_of("\\/");
			if (slash != std::string::npos) {
				p.resize(slash);
				// Strip \plugins (or \plugins_disabled) -> ...\d2rloader
				slash = p.find_last_of("\\/");
				if (slash != std::string::npos) {
					p.resize(slash);
					cached = p;
					return cached;
				}
			}
		}
	}
	cached = "mods/castalia/d2rloader";
	return cached;
}

} // namespace castalia

namespace {

static constexpr D2RL::PluginInfo PluginMetadata {
	.infoSize    = D2RL::PluginInfoSize,
	.abiVersion  = D2RL_PLUGIN_ABI_VERSION,
	.id          = "castalia",
	.name        = "Castalia Core",
	.version     = "1.1.3",
	.author      = "Castalia",
	.description = "Unified Castalia plugin: live zone telemetry, Auto-Host guide, and configurable Expedition Mode.",
	.flags       = D2RL::PluginFlags::Client | D2RL::PluginFlags::Server | D2RL::PluginFlags::NativeHooks,
};

static bool ReadExpeditionModeFlag() {
	const std::string modCfg = castalia::GetModD2RLoaderDir() + "/config/castalia_plugin.json";
	const std::string candidates[] = {
		modCfg,
		"mods/castalia/d2rloader/config/castalia_plugin.json",
		"d2rloader/config/castalia_plugin.json",
	};
	for (const std::string& path : candidates) {
		std::ifstream in(path);
		if (!in.is_open()) continue;
		std::ostringstream ss;
		ss << in.rdbuf();
		const std::string text = ss.str();
		const size_t pos = text.find("\"expedition_mode\"");
		if (pos == std::string::npos) return false;
		const size_t colon = text.find(':', pos);
		if (colon == std::string::npos) return false;
		size_t v = colon + 1;
		while (v < text.size() && (text[v] == ' ' || text[v] == '\t' || text[v] == '\r' || text[v] == '\n')) {
			++v;
		}
		return text.compare(v, 4, "true") == 0;
	}
	return false;
}

} // namespace

D2RL_PLUGIN_EXPORT auto D2RLoaderGetPluginInfo() noexcept -> const D2RL::PluginInfo* {
	return &PluginMetadata;
}

D2RL_PLUGIN_EXPORT auto D2RLoaderLoadPlugin(const D2RL::PluginContext* context) noexcept -> bool {
	if (context == nullptr) return false;
	const bool expeditionEnabled = ReadExpeditionModeFlag();
	D2RL::LogInfoF(context, "[castalia] Core v1.1.3 loading (expedition_mode=%s)", expeditionEnabled ? "true" : "false");
	castalia::AutoHost_Load(context);
	castalia::Server_Load(context, expeditionEnabled);
	return true;
}

D2RL_PLUGIN_EXPORT void D2RLoaderUnloadPlugin() noexcept {
	castalia::AutoHost_Unload();
	castalia::Server_Unload();
}
