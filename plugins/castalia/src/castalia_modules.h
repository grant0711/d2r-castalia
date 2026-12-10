#pragma once

#include <D2RLPlugin/api.h>
#include <string>

namespace castalia {

// Resolves `<D2R>/mods/<mod_name>/d2rloader` dynamically from castalia.dll's own path,
// so the same DLL works identically inside `mods/castalia/` and `mods/castalia-dev/`.
std::string GetModD2RLoaderDir();

bool AutoHost_Load(const D2RL::PluginContext* context) noexcept;
void AutoHost_Unload() noexcept;

bool Server_Load(const D2RL::PluginContext* context, bool expeditionEnabled) noexcept;
void Server_Unload() noexcept;

} // namespace castalia
