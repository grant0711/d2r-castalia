#pragma once

#include <D2RLPlugin/api.h>

namespace castalia {

bool AutoHost_Load(const D2RL::PluginContext* context) noexcept;
void AutoHost_Unload() noexcept;

bool Server_Load(const D2RL::PluginContext* context, bool expeditionEnabled) noexcept;
void Server_Unload() noexcept;

} // namespace castalia
