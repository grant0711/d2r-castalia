// Castalia Expedition Mode Server Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Prototype v0.4.0:
//   - Verified D2R 3.4.95032 server offsets:
//       Frame=0x406550, IterPlayers=0x490d00, UnitRoom=0x34b440, RoomLevel=0x2efc10,
//       FindUnit=0x48fe80, DetachUnit=0x4a5800, RoomForget=0x2ef4d0, RemoveUnit=0x48faa0,
//       Room::pUnitFirst=+0xa8, Unit::pRoomNext=+0x160
//   - Feature 1: Erases field Waypoint stones on non-Town levels (keeps 5 Town WPs intact).
//   - Feature 2: One-way 25-second Totem of Resurrection portals:
//       * Immediately vanishes the Field-side Object 59 portal (blocking Field -> Town escape).
//       * Tracks the linked Town-side Object 59 portal and vanishes it after 25 seconds (625 frames).

#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <D2RLPlugin/api.h>

#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {

static constexpr D2RL::PluginInfo PluginMetadata {
	.infoSize    = D2RL::PluginInfoSize,
	.abiVersion  = D2RL_PLUGIN_ABI_VERSION,
	.id          = "castalia-expedition",
	.name        = "Castalia Expedition Mode",
	.version     = "0.4.0",
	.author      = "Castalia",
	.description = "Expedition Mode server rules: one-way timed Totem of Resurrection portals & field WP removal.",
	.flags       = D2RL::PluginFlags::Server | D2RL::PluginFlags::NativeHooks,
};

// Verified D2R 3.4.95032 server RVAs
static constexpr uint32_t kRvaFrame       = 0x406550;
static constexpr uint32_t kRvaIterPlayers = 0x490d00;
static constexpr uint32_t kRvaUnitRoom    = 0x34b440;
static constexpr uint32_t kRvaRoomLevel   = 0x2efc10;
static constexpr uint32_t kRvaFindUnit    = 0x48fe80;
static constexpr uint32_t kRvaDetachUnit  = 0x4a5800;
static constexpr uint32_t kRvaRoomForget  = 0x2ef4d0;
static constexpr uint32_t kRvaRemoveUnit  = 0x48faa0;

static constexpr int32_t  kRoomUnitFirstOff = 0xa8;
static constexpr int32_t  kUnitRoomNextOff  = 0x160;
static constexpr uint32_t kPortalDurationFrames = 25 * 25; // 25 seconds @ 25 FPS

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
using FindUnitFn    = Unit* (*)(Game* game, uint32_t type, uint32_t id);
using DetachUnitFn  = void (*)(Game* game, Unit* unit, int32_t a, int32_t b, int32_t c, int32_t d);
using RoomForgetFn  = void (*)(Room* room, uint32_t type, uint32_t id);
using RemoveUnitFn  = void (*)(Game* game, Unit* unit);

struct TimedPortal {
	uint32_t townGuid;
	uint32_t expiresTick;
};

static const D2RL::PluginContext* gCtx        = nullptr;
static uintptr_t                  gBase       = 0;
static FILE*                      gLogFile    = nullptr;
static FrameFn                    gOrigFrame  = nullptr;
static Game*                      gLastGame   = nullptr;
static uint32_t                   gTickCount  = 0;
static std::vector<TimedPortal>   gTimedPortals;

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

static void VanishObject(Game* game, Unit* unit, uint32_t guid) {
	if (!game || !unit || !gBase) return;
	auto unitRoom   = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto detachUnit = reinterpret_cast<DetachUnitFn>(gBase + kRvaDetachUnit);
	auto roomForget = reinterpret_cast<RoomForgetFn>(gBase + kRvaRoomForget);
	auto removeUnit = reinterpret_cast<RemoveUnitFn>(gBase + kRvaRemoveUnit);
	Room* room = unitRoom(unit);
	if (!room) return;
	detachUnit(game, unit, -1, 1, 0, 0);
	roomForget(room, 2, guid); // 2 == UNIT_OBJECT
	removeUnit(game, unit);
}

static void TrackTownPortal(uint32_t townGuid) {
	for (const auto& tp : gTimedPortals) {
		if (tp.townGuid == townGuid) return;
	}
	gTimedPortals.push_back({ townGuid, gTickCount + kPortalDurationFrames });
	LogLine("[Expedition] Tracking Town Totem portal guid=%u (expires in 25s at tick %u)",
		townGuid, gTickCount + kPortalDurationFrames);
}

static void FindAndTrackTwinTownPortal(Game* game, uint32_t fieldGuid) {
	auto findUnit  = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	// Town twin is spawned immediately before or after the field portal (guid +/- 1..2)
	const int32_t deltas[4] = { -1, 1, -2, 2 };
	for (int32_t d : deltas) {
		if (d < 0 && fieldGuid <= static_cast<uint32_t>(-d)) continue;
		const uint32_t candGuid = static_cast<uint32_t>(static_cast<int32_t>(fieldGuid) + d);
		Unit* cand = findUnit(game, 2, candGuid);
		if (!cand) continue;
		uint32_t cType = 0xFFFFFFFF, cClass = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cand) + 0x00, &cType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cand) + 0x04, &cClass);
		if (cType == 2 && cClass == 59) {
			Room* r = unitRoom(cand);
			int32_t lvl = r ? roomLevel(r) : -1;
			if (IsTownLevel(lvl)) {
				TrackTownPortal(candGuid);
				return;
			}
		}
	}
}

static void ProcessPlayerRoom(Game* game, Unit* player, void* /*ctx*/) {
	if (!player || !gBase) return;
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	Room* room = unitRoom(player);
	if (!room) return;
	const int32_t lvl = roomLevel(room);
	const bool inTown = IsTownLevel(lvl);

	// Collect targets first so modifying the room unit list never invalidates iteration
	struct Target { Unit* unit; uint32_t cls; uint32_t guid; };
	Target targets[16];
	int targetCount = 0;

	uintptr_t cur = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + kRoomUnitFirstOff, &cur)) return;
	int guard = 0;
	while (cur > 0x10000 && guard++ < 256) {
		uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF, uGuid = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
		if (uType == 2) {
			if (!inTown && (uClass == 59 || IsWaypointClass(uClass))) {
				if (targetCount < 16) {
					targets[targetCount++] = { reinterpret_cast<Unit*>(cur), uClass, uGuid };
				}
			} else if (inTown && uClass == 59) {
				// Also track any Town-side Object 59 portal in case it wasn't caught from the field
				TrackTownPortal(uGuid);
			}
		}
		uintptr_t nxt = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt)) break;
		cur = nxt;
	}

	for (int i = 0; i < targetCount; ++i) {
		if (targets[i].cls == 59) {
			LogLine("[Expedition] Vanishing Field-side Totem portal (level=%d guid=%u) -> one-way Town->Field!",
				lvl, targets[i].guid);
			FindAndTrackTwinTownPortal(game, targets[i].guid);
			VanishObject(game, targets[i].unit, targets[i].guid);
		} else {
			LogLine("[Expedition] Erasing Field Waypoint stone (level=%d classId=%u guid=%u)",
				lvl, targets[i].cls, targets[i].guid);
			VanishObject(game, targets[i].unit, targets[i].guid);
		}
	}
}

static void ExpireTimedPortals(Game* game) {
	if (gTimedPortals.empty()) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	for (size_t i = 0; i < gTimedPortals.size(); ) {
		if (gTickCount >= gTimedPortals[i].expiresTick) {
			const uint32_t guid = gTimedPortals[i].townGuid;
			Unit* u = findUnit(game, 2, guid);
			if (u) {
				uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF;
				SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x00, &uType);
				SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x04, &uClass);
				if (uType == 2 && uClass == 59) {
					LogLine("[Expedition] 25s expired -> vanishing Town Totem portal guid=%u", guid);
					VanishObject(game, u, guid);
				}
			}
			gTimedPortals.erase(gTimedPortals.begin() + static_cast<ptrdiff_t>(i));
		} else {
			++i;
		}
	}
}

static void FrameHook(Game* game) {
	if (gOrigFrame) gOrigFrame(game);
	if (!game || !gBase) return;
	if (game != gLastGame) {
		gLastGame = game;
		gTickCount = 0;
		gTimedPortals.clear();
		LogLine("[Expedition] New server game=%p", game);
	}
	++gTickCount;
	// Check active rooms every 5 frames (~200ms) for instant field WP removal & one-way portal enforcement
	if ((gTickCount % 5) == 0) {
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &ProcessPlayerRoom, nullptr);
		ExpireTimedPortals(game);
	}
}

static bool InitPlugin(const D2RL::PluginContext* ctx) {
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	gLogFile = std::fopen("mods/castalia/d2rloader/logs/castalia-expedition.log", "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.4.0 init: D2R base=0x%llx", (unsigned long long)gBase);

	const D2RL::PluginApi* api = gCtx->GetApi();
	D2RL::InlineHookRegistration hook = D2RL::MakeInlineHook(
		kRvaFrame,
		kFrameEntry,
		sizeof(kFrameEntry),
		reinterpret_cast<void*>(&FrameHook),
		reinterpret_cast<void**>(&gOrigFrame)
	);
	if (!api || !D2RL::ApiInstallInlineHook(api) || !D2RL::ApiInstallInlineHook(api)(gCtx, &hook) || !gOrigFrame) {
		LogLine("ERROR: ApiInstallInlineHook(Frame 0x406550) failed!");
		return true;
	}
	LogLine("Expedition Mode server rules active (one-way 25s Totem portals + field WP stone removal)!");
	return true;
}

static void ShutdownPlugin() {
	gTimedPortals.clear();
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
