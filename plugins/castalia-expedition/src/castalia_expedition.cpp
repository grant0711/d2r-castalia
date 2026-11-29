// Castalia Expedition Mode Server Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Prototype v0.5.0:
//   - Feature 1: Erases field Waypoint stones on non-Town levels (keeps 5 Town WPs intact).
//   - Feature 2: One-way 25-second Totem of Resurrection portals:
//       * Keeps the Field-side Object 59 portal alive as the destination anchor for Town -> Field,
//         but zeroes its ObjectData destination level (blocking Field -> Town escape!).
//       * Leaves the Town-side Object 59 portal fully functional for Town -> Field entry.
//       * Vanishes BOTH Field and Town portals automatically after 25 seconds (625 frames).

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
	.version     = "0.5.0",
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

static constexpr int32_t  kRoomUnitFirstOff     = 0xa8;
static constexpr int32_t  kUnitRoomNextOff      = 0x160;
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
	uint32_t fieldGuid;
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

static bool SafeReadU8(const void* addr, uint8_t* out) {
	__try {
		*out = *reinterpret_cast<const uint8_t*>(addr);
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static bool SafeWriteU8(void* addr, uint8_t val) {
	__try {
		*reinterpret_cast<uint8_t*>(addr) = val;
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

static bool IsPortalTracked(uint32_t guid) {
	for (const auto& tp : gTimedPortals) {
		if (tp.fieldGuid == guid || tp.townGuid == guid) return true;
	}
	return false;
}

static uint32_t FindTwinTownPortal(Game* game, uint32_t fieldGuid) {
	auto findUnit  = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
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
			if (IsTownLevel(lvl)) return candGuid;
		}
	}
	return 0;
}

// Disable Field -> Town travel on a Field-side Object 59 portal by zeroing its ObjectData destLevel,
// while leaving the portal unit alive as the destination anchor for Town -> Field!
static void MakeFieldPortalOneWay(Unit* fieldPortal, uint32_t guid, int32_t lvl) {
	uintptr_t objData = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(fieldPortal) + 0x10, &objData) || objData < 0x10000) {
		LogLine("[Expedition] Field portal guid=%u has no pObjectData", guid);
		return;
	}
	uint8_t destLvl = 0;
	SafeReadU8(reinterpret_cast<const uint8_t*>(objData) + 0x08, &destLvl);
	uint32_t d0 = 0, d1 = 0, d2 = 0, d3 = 0;
	SafeReadU32(reinterpret_cast<const uint8_t*>(objData) + 0x08, &d0);
	SafeReadU32(reinterpret_cast<const uint8_t*>(objData) + 0x0C, &d1);
	SafeReadU32(reinterpret_cast<const uint8_t*>(objData) + 0x10, &d2);
	SafeReadU32(reinterpret_cast<const uint8_t*>(objData) + 0x14, &d3);
	LogLine("[Expedition] Field portal guid=%u (lvl=%d) ObjectData=%p [+8]=%08x [+C]=%08x [+10]=%08x [+14]=%08x (destLvl=%u)",
		guid, lvl, (void*)objData, d0, d1, d2, d3, (unsigned)destLvl);

	if (IsTownLevel(destLvl) && lvl > 0 && lvl <= 255) {
		// Point Field portal to a valid Town in a DIFFERENT Act (Act 1 -> 109, Acts 2-5 -> 1):
		// always a valid levels.txt ID (zero NULL crash), and D2R hard-blocks cross-Act TPs ("Impossible")
		// while leaving Town -> Field 100% functional!
		const uint8_t wrongActTown = (lvl < 40) ? 109 : 1;
		SafeWriteU8(reinterpret_cast<uint8_t*>(objData) + 0x08, wrongActTown);
		LogLine("[Expedition] Redirected Field->Town destLvl (%u -> cross-act %u) on field portal guid=%u",
			(unsigned)destLvl, (unsigned)wrongActTown, guid);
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

	struct Target { Unit* unit; uint32_t cls; uint32_t guid; };
	Target wpTargets[16];
	int wpCount = 0;

	uintptr_t cur = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + kRoomUnitFirstOff, &cur)) return;
	int guard = 0;
	while (cur > 0x10000 && guard++ < 256) {
		uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF, uGuid = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
		if (uType == 2) {
			if (!inTown && IsWaypointClass(uClass)) {
				if (wpCount < 16) {
					wpTargets[wpCount++] = { reinterpret_cast<Unit*>(cur), uClass, uGuid };
				}
			} else if (!inTown && uClass == 59 && !IsPortalTracked(uGuid)) {
				MakeFieldPortalOneWay(reinterpret_cast<Unit*>(cur), uGuid, lvl);
				const uint32_t townGuid = FindTwinTownPortal(game, uGuid);
				gTimedPortals.push_back({ uGuid, townGuid, gTickCount + kPortalDurationFrames });
				LogLine("[Expedition] Tracked Totem portal pair field=%u town=%u (expires in 25s at tick %u)",
					uGuid, townGuid, gTickCount + kPortalDurationFrames);
			}
		}
		uintptr_t nxt = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt)) break;
		cur = nxt;
	}

	for (int i = 0; i < wpCount; ++i) {
		LogLine("[Expedition] Erasing Field Waypoint stone (level=%d classId=%u guid=%u)",
			lvl, wpTargets[i].cls, wpTargets[i].guid);
		VanishObject(game, wpTargets[i].unit, wpTargets[i].guid);
	}
}

static void ExpireTimedPortals(Game* game) {
	if (gTimedPortals.empty()) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	for (size_t i = 0; i < gTimedPortals.size(); ) {
		if (gTickCount >= gTimedPortals[i].expiresTick) {
			const uint32_t guids[2] = { gTimedPortals[i].townGuid, gTimedPortals[i].fieldGuid };
			for (uint32_t guid : guids) {
				if (guid == 0) continue;
				Unit* u = findUnit(game, 2, guid);
				if (u) {
					uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF;
					SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x00, &uType);
					SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x04, &uClass);
					if (uType == 2 && uClass == 59) {
						LogLine("[Expedition] 25s expired -> vanishing Totem portal guid=%u", guid);
						VanishObject(game, u, guid);
					}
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
	LogLine("castalia-expedition v0.5.0 init: D2R base=0x%llx", (unsigned long long)gBase);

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
	LogLine("Expedition Mode v0.5.0 active (one-way 25s Totem portals + field WP stone removal)!");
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
