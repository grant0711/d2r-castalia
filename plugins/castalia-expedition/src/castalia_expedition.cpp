// Castalia Expedition Mode Server Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Prototype v0.3.0:
//   - Hooks Server Frame (RVA 0x406550) via D2RLoader InlineHook API.
//   - Uses verified D2R 3.4.95032 server functions (IterPlayers, UnitRoom, RoomLevel,
//     DetachUnit, RoomForget, RemoveUnit) to inspect active Room objects (Object 59
//     Totem portals and field Waypoint stones) on the Host server thread.

#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <D2RLPlugin/api.h>

#include <atomic>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {

static constexpr D2RL::PluginInfo PluginMetadata {
	.infoSize    = D2RL::PluginInfoSize,
	.abiVersion  = D2RL_PLUGIN_ABI_VERSION,
	.id          = "castalia-expedition",
	.name        = "Castalia Expedition Mode",
	.version     = "0.3.0",
	.author      = "Castalia",
	.description = "Expedition Mode server rules: one-way timed Totem of Resurrection portals & field WP removal.",
	.flags       = D2RL::PluginFlags::Server | D2RL::PluginFlags::NativeHooks,
};

// Verified D2R 3.4.95032 server RVAs (matching Horror-mod game_patterns.h)
static constexpr uint32_t kRvaFrame       = 0x406550;
static constexpr uint32_t kRvaIterPlayers = 0x490d00;
static constexpr uint32_t kRvaUnitRoom    = 0x34b440;
static constexpr uint32_t kRvaRoomLevel   = 0x2efc10;
static constexpr uint32_t kRvaDetachUnit  = 0x4a5800;
static constexpr uint32_t kRvaRoomForget  = 0x2ef4d0;
static constexpr uint32_t kRvaRemoveUnit  = 0x48faa0;

static constexpr uint8_t kFrameEntry[16] = {
	0x48, 0x89, 0x74, 0x24, 0x20, 0x55, 0x57, 0x41,
	0x57, 0x48, 0x8d, 0x6c, 0x24, 0xb9, 0x48, 0x81
};

struct Game;
struct Unit;
struct Room;

using FrameFn       = void (*)(Game* game);
using IterCbFn      = void (*)(Game* game, Unit* player, void* ctx);
using IterPlayersFn = void (*)(Game* game, IterCbFn cb, void* ctx);
using UnitRoomFn    = Room* (*)(Unit* unit);
using RoomLevelFn   = int32_t (*)(Room* room);
using DetachUnitFn  = void (*)(Game* game, Unit* unit, int32_t a, int32_t b, int32_t c, int32_t d);
using RoomForgetFn  = void (*)(Room* room, uint32_t type, uint32_t id);
using RemoveUnitFn  = void (*)(Game* game, Unit* unit);

static const D2RL::PluginContext* gCtx       = nullptr;
static uintptr_t                  gBase      = 0;
static FILE*                      gLogFile   = nullptr;
static FrameFn                    gOrigFrame = nullptr;
static uint32_t                   gTickCount = 0;
static int32_t                    gRoomUnitFirstOff = -1;
static int32_t                    gUnitRoomNextOff  = -1;

static void LogLine(const char* fmt, ...) {
	char buf[512];
	va_list ap;
	va_start(ap, fmt);
	std::vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	if (gCtx) {
		gCtx->LogInfo(buf);
	}
	if (gLogFile) {
		std::fputs(buf, gLogFile);
		std::fputc('\n', gLogFile);
		std::fflush(gLogFile);
	}
}

static bool SafeReadPtr(const void* addr, uintptr_t* out) {
	__try {
		*out = *reinterpret_cast<const uintptr_t*>(addr);
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static bool SafeReadU32(const void* addr, uint32_t* out) {
	__try {
		*out = *reinterpret_cast<const uint32_t*>(addr);
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static bool IsTownLevel(int32_t lvl) {
	return lvl == 1 || lvl == 40 || lvl == 75 || lvl == 103 || lvl == 109;
}

static bool IsWaypointClass(uint32_t cls) {
	switch (cls) {
		case 119: case 145: case 156: case 157: case 237: case 238:
		case 288: case 323: case 324: case 398: case 402: case 429:
		case 494: case 496: case 511: case 539:
			return true;
		default:
			return false;
	}
}

// Self-discover Room::pUnitFirst and Unit::pRoomNext by finding the player Unit* inside its own Room*
static void DiscoverRoomOffsets(Room* room, Unit* player, int32_t lvl) {
	if (!room || !player) return;
	LogLine("DiscoverRoomOffsets: room=%p player=%p lvl=%d", room, player, lvl);
	for (int32_t roff = 0; roff <= 0x180; roff += 8) {
		uintptr_t head = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + roff, &head)) continue;
		if (head < 0x10000) continue;
		if (head == reinterpret_cast<uintptr_t>(player)) {
			LogLine("  direct hit: room[+0x%x] == player!", roff);
		}
		uint32_t hType = 0xFFFFFFFF;
		if (!SafeReadU32(reinterpret_cast<const uint8_t*>(head) + 0x00, &hType) || hType > 5) continue;
		for (int32_t uoff = 0x18; uoff <= 0x200; uoff += 8) {
			uintptr_t cur = head;
			bool hitPlayer = false;
			int steps = 0;
			while (cur > 0x10000 && steps < 128) {
				if (cur == reinterpret_cast<uintptr_t>(player)) {
					hitPlayer = true;
					break;
				}
				uint32_t t = 0xFFFFFFFF;
				if (!SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &t) || t > 5) break;
				uintptr_t nxt = 0;
				if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + uoff, &nxt)) break;
				cur = nxt;
				++steps;
			}
			if (hitPlayer && (steps > 0 || roff >= 0x20)) {
				gRoomUnitFirstOff = roff;
				gUnitRoomNextOff  = uoff;
				LogLine("Discovered Room::pUnitFirst=+0x%x, Unit::pRoomNext=+0x%x (steps=%d)", roff, uoff, steps);
				return;
			}
		}
	}
	LogLine("DiscoverRoomOffsets: not found in roff<=0x180, uoff<=0x200");
}

static void InspectPlayerRoom(Game* game, Unit* player, void* /*ctx*/) {
	if (!player || !gBase) return;
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	Room* room = unitRoom(player);
	if (!room) return;
	const int32_t lvl = roomLevel(room);

	if (gRoomUnitFirstOff < 0) {
		DiscoverRoomOffsets(room, player, lvl);
		if (gRoomUnitFirstOff < 0) return;
	}

	uintptr_t cur = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + gRoomUnitFirstOff, &cur)) return;
	int guard = 0;
	while (cur > 0x10000 && guard++ < 256) {
		uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF, uGuid = 0xFFFFFFFF, uMode = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x10, &uMode);
		if (uType == 2 && (uClass == 59 || uClass == 60 || IsWaypointClass(uClass))) {
			LogLine("[RoomObj] level=%d(town=%d) classId=%u guid=%u mode=%u ptr=%p",
				lvl, IsTownLevel(lvl) ? 1 : 0, uClass, uGuid, uMode, (void*)cur);
		}
		uintptr_t nxt = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + gUnitRoomNextOff, &nxt)) break;
		cur = nxt;
	}
}

static void FrameHook(Game* game) {
	if (gOrigFrame) gOrigFrame(game);
	if (!game || !gBase) return;
	++gTickCount;
	if (gTickCount == 1) {
		LogLine("FrameHook alive! game=%p", game);
	}
	if ((gTickCount % 50) == 0) { // every ~2 seconds
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &InspectPlayerRoom, nullptr);
	}
}

static bool InitPlugin(const D2RL::PluginContext* ctx) {
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	gLogFile = std::fopen("mods/castalia/d2rloader/logs/castalia-expedition.log", "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.3.0 init: D2R base=0x%llx", (unsigned long long)gBase);

	const D2RL::PluginApi* api = gCtx->GetApi();
	D2RL::InlineHookRegistration hook = D2RL::MakeInlineHook(
		kRvaFrame,
		kFrameEntry,
		sizeof(kFrameEntry),
		reinterpret_cast<void*>(&FrameHook),
		reinterpret_cast<void**>(&gOrigFrame)
	);
	if (!api || !D2RL::ApiInstallInlineHook(api) || !D2RL::ApiInstallInlineHook(api)(gCtx, &hook) || !gOrigFrame) {
		LogLine("ERROR: ApiInstallInlineHook(Frame 0x406550) failed (conflict with another plugin?)");
		return true;
	}
	LogLine("Hooked Server Frame (0x406550) cleanly via D2RLoader InlineHook!");
	return true;
}

static void ShutdownPlugin() {
	if (gLogFile) {
		LogLine("castalia-expedition shutdown.");
		std::fclose(gLogFile);
		gLogFile = nullptr;
	}
}

} // namespace

D2RL_PLUGIN_EXPORT auto D2RLoaderGetPluginInfo() noexcept -> const D2RL::PluginInfo* {
	return &PluginMetadata;
}

D2RL_PLUGIN_EXPORT auto D2RLoaderLoadPlugin(const D2RL::PluginContext* context) noexcept -> bool {
	if (context == nullptr) return false;
	return InitPlugin(context);
}

D2RL_PLUGIN_EXPORT void D2RLoaderUnloadPlugin() noexcept {
	ShutdownPlugin();
}
