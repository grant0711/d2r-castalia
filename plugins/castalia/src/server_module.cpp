// Castalia Expedition Mode Server Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Prototype v0.5.0:
//   - Feature 1: Erases field Waypoint stones on non-Town levels (keeps 5 Town WPs intact).
//   - Feature 2: One-way 25-second Totem of Resurrection portals:
//       * Keeps the Field-side Object 59 portal alive as the destination anchor for Town -> Field,
//         but zeroes its ObjectData destination level (blocking Field -> Town escape!).
//       * Leaves the Town-side Object 59 portal fully functional for Town -> Field entry.
//       * Vanishes BOTH Field and Town portals automatically after 15 seconds (375 frames).

#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "castalia_modules.h"
#include "inventory_sorter.h"
#include "unique_archetype_table.h"
#include <D2RLPlugin/api.h>
#include <D2RLPlugin/combat.h>
#include <D2RLPlugin/encounters.h>
#include <D2RLPlugin/input.h>
#include <D2RLPlugin/inventory.h>
#include <D2RLPlugin/item.h>
#include <D2RLPlugin/lifecycle_events.h>
#include <D2RLPlugin/network.h>
#include <D2RLPlugin/overlay.h>
#include <D2RLPlugin/panels.h>
#include <D2RLPlugin/resources.h>
#include <D2RLPlugin/shared_events.h>
#include <D2RLPlugin/sounds.h>
#include <D2RLPlugin/stats.h>
#include <D2RLPlugin/threads.h>
#include <D2RLPlugin/widgets.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {

// Verified D2R 3.4.95032 server RVAs
static constexpr uint32_t kRvaFrame       = 0x406550;
static constexpr uint32_t kRvaIterPlayers = 0x490d00;
static constexpr uint32_t kRvaUnitRoom    = 0x34b440;
static constexpr uint32_t kRvaRoomLevel   = 0x2efc10;
static constexpr uint32_t kRvaFindUnit    = 0x48fe80;
static constexpr uint32_t kRvaDetachUnit  = 0x4a5800;
static constexpr uint32_t kRvaRoomForget  = 0x2ef4d0;
static constexpr uint32_t kRvaRemoveUnit  = 0x48faa0;
static constexpr uint32_t kRvaHoverData   = 0x2a41630; // D2RHoverData { uint8_t isHovered; pad[3]; uint32_t unitType; uint32_t unitId; }
// Verified D2R 3.4.95032 Mercenary Revival RVAs (all derived directly from D2Game::ResurrectMerc @ 0x53eef0 via /probemerc)
static constexpr uint32_t kRvaFindPet          = 0x4ff1a0; // Unit* (Game*, Unit* player, uint32_t petType=7, uint32_t dead=0/1)
static constexpr uint32_t kRvaSetUnitFlag      = 0x34e190; // void  (Unit*, uint32_t flag, uint32_t set)
static constexpr uint32_t kRvaSetUnitMode      = 0x34e5f0; // void  (Unit*, uint32_t mode)
static constexpr uint32_t kRvaGetMaxHp         = 0x2f4d20; // int32_t (Unit*)
static constexpr uint32_t kRvaSetUnitStat      = 0x2f7d10; // void  (Unit*, uint32_t statId, int32_t val, uint16_t layer)
static constexpr uint32_t kRvaPlaceRevivedMerc = 0x53bf30; // void  (Game*, Unit* player, Unit* deadMerc)
static constexpr uint32_t kRvaGetPlayerClient  = 0x48fde0; // void* (Unit* player)
static constexpr uint32_t kRvaSendMercRefresh  = 0x478a50; // void  (void* pClient, uint16_t arg=0xFFFF, uint32_t arg2=0)

static constexpr int32_t  kRoomUnitFirstOff     = 0xa8;
static constexpr int32_t  kUnitRoomNextOff      = 0x160;
static constexpr uint32_t kPortalDurationFrames = 15 * 25; // 15 seconds @ 25 FPS

static constexpr uint8_t kFrameEntry[16] = {
	0x48, 0x89, 0x74, 0x24, 0x20, 0x55, 0x57, 0x41,
	0x57, 0x48, 0x8d, 0x6c, 0x24, 0xb9, 0x48, 0x81
};

using Game = D2RL::Native::Game;
using Unit = D2RL::Native::Unit;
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
static bool                       gExpeditionEnabled = false;
static uint32_t                   gTickCount  = 0;
static uint32_t                   gTrackedPlayerGuid = 0;
static int32_t                    gLastLoggedLvl = -1;
static std::vector<TimedPortal>   gTimedPortals;
static std::vector<uint32_t>      gIgnoredQuestPortals;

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

static bool SafeReadU16(const void* addr, uint16_t* out) {
	__try {
		*out = *reinterpret_cast<const uint16_t*>(addr);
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

static bool SafeWriteU32(void* addr, uint32_t val) {
	__try {
		*reinterpret_cast<uint32_t*>(addr) = val;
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
	for (uint32_t ig : gIgnoredQuestPortals) {
		if (ig == guid) return true;
	}
	return false;
}

static bool IsQuestExitPortalLevel(int32_t lvl) {
	// Only Catacombs Level 4 (Andariel) and Duriel's Lair (Tyrael) spawn one-sided Object 59 quest exit portals.
	return lvl == 37 || lvl == 73;
}

static constexpr uint16_t kSummonAllySkillId          = 411;
static constexpr uint32_t kSummonAllyCastWindowFrames = 50; // 2.0s @ 25 FPS
static uint32_t           gLastSummonAllyCastTick     = 0;
static int32_t            gLastSummonAllyCastLevel    = -1;

static bool IsTownPortalAlreadyTracked(uint32_t townGuid) {
	for (const auto& tp : gTimedPortals) {
		if (tp.townGuid == townGuid) return true;
	}
	for (uint32_t ig : gIgnoredQuestPortals) {
		if (ig == townGuid) return true;
	}
	return false;
}

static bool WasSummonAllyCastRecentlyOnLevel(int32_t lvl) {
	return gLastSummonAllyCastTick != 0 &&
	       gLastSummonAllyCastLevel == lvl &&
	       (gTickCount - gLastSummonAllyCastTick) <= kSummonAllyCastWindowFrames;
}

static uint32_t FindTwinTownPortal(Game* game, uint32_t fieldGuid) {
	auto findUnit  = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);

	auto checkCand = [&](uint32_t candGuid) -> bool {
		if (candGuid == 0 || candGuid == fieldGuid || IsTownPortalAlreadyTracked(candGuid)) return false;
		Unit* cand = findUnit(game, 2, candGuid);
		if (!cand) return false;
		uint32_t cType = 0xFFFFFFFF, cClass = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cand) + 0x00, &cType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cand) + 0x04, &cClass);
		if (cType == 2 && cClass == 59) {
			Room* r = unitRoom(cand);
			int32_t lvl = r ? roomLevel(r) : -1;
			if (IsTownLevel(lvl)) return true;
		}
		return false;
	};

	// First check nearby GUIDs (+1/-1 .. +64/-64) — handles dungeon object spawns between field & town portals.
	for (uint32_t d = 1; d <= 64; ++d) {
		if (checkCand(fieldGuid + d)) return fieldGuid + d;
		if (fieldGuid > d && checkCand(fieldGuid - d)) return fieldGuid - d;
	}
	// Fallback: player may have reused an older town portal GUID from earlier in the game.
	const uint32_t minScan = (fieldGuid > 512) ? (fieldGuid - 512) : 1;
	for (uint32_t g = (fieldGuid > 65 ? fieldGuid - 65 : 0); g >= minScan; --g) {
		if (checkCand(g)) return g;
		if (g == 1) break;
	}
	return 0;
}

// Disable Field -> Town travel on a Field-side Object 59 portal WITHOUT touching destLvl
// (avoids NULL level crashes across all 5 Acts!): set dwMode = 1 (Selectable1 = 0 in objects.txt)
// so the field portal is non-clickable while staying alive as the Town -> Field anchor!
static void MakeFieldPortalOneWay(Unit* fieldPortal, uint32_t guid, int32_t lvl) {
	uint32_t curMode = 0;
	SafeReadU32(reinterpret_cast<const uint8_t*>(fieldPortal) + 0x0C, &curMode);
	if (curMode != 1) {
		SafeWriteU32(reinterpret_cast<uint8_t*>(fieldPortal) + 0x0C, 1);
		LogLine("[Expedition] Set field portal guid=%u (lvl=%d) dwMode %u -> 1 (non-clickable one-way anchor)",
			guid, lvl, curMode);
	}
}

static int32_t gNearPtrOff  = -1;
static int32_t gNearCntOff  = -1;
static bool    gNearProbed  = false;

// ── Resource Pool Telemetry (5 Hz per-zone-visit bands + dips) ──────────────
static int32_t gStatListOff    = -1;
static int32_t gBaseStatArrOff = -1;
static int32_t gFullStatArrOff = -1;
static int32_t gStatStride     = 16;
static int32_t gStatIdOff      = 4;
static int32_t gStatValOff     = 8;
static int32_t gStatIdShift    = 0;
static bool    gStatProbed     = false;

struct PoolStats {
	uint32_t band[4] = { 0, 0, 0, 0 }; // [75..100, 50..74, 25..49, 0..24]
	uint32_t dips50  = 0;
	uint32_t dips25  = 0;
	bool     armed50 = true;
	bool     armed25 = true;

	void Reset() {
		band[0] = band[1] = band[2] = band[3] = 0;
		dips50 = dips25 = 0;
		armed50 = armed25 = true;
	}

	void Sample(int pct) {
		if (pct >= 75)      ++band[0];
		else if (pct >= 50) ++band[1];
		else if (pct >= 25) ++band[2];
		else                ++band[3];

		if (armed50 && pct < 50)        { ++dips50; armed50 = false; }
		else if (!armed50 && pct >= 55) { armed50 = true; }

		if (armed25 && pct < 25)        { ++dips25; armed25 = false; }
		else if (!armed25 && pct >= 30) { armed25 = true; }
	}
};

// ── Skill-ID & Sequence Telemetry (25 Hz per-zone-visit) ────────────────────
static int32_t gInfoOff       = -1;
static bool    gInfoProbed    = false;
static int     gInfoProbeTries = 0;

struct SkillCount {
	uint16_t skillId = 0;
	uint32_t count   = 0;
};

struct SkillRun {
	uint16_t skillId = 0;
	uint16_t count   = 0;
};

static bool IsActionMode(uint32_t mode) {
	switch (mode) {
		case 7:  // ATTACK1
		case 8:  // ATTACK2
		case 10: // CAST
		case 11: // THROW
		case 12: // KICK
		case 13: // SKILL1
		case 14: // SKILL2
		case 15: // SKILL3
		case 16: // SKILL4
		case 18: // SEQUENCE
			return true;
		default:
			return false;
	}
}

static bool IsPaladinAuraSkill(uint16_t sid) {
	// Paladin offensive/defensive aura skill IDs in vanilla/Castalia skills.txt
	switch (sid) {
		case 98:  // Might
		case 99:  // Prayer
		case 100: // Resist Fire
		case 102: // Holy Fire
		case 103: // Thorns
		case 104: // Defiance
		case 105: // Resist Cold
		case 108: // Blessed Aim
		case 109: // Cleansing
		case 110: // Resist Lightning
		case 113: // Concentration
		case 114: // Holy Freeze
		case 115: // Vigor
		case 118: // Holy Shock
		case 119: // Sanctuary
		case 120: // Meditation
		case 122: // Fanaticism
		case 123: // Conviction
		case 124: // Redemption
		case 125: // Salvation
			return true;
		default:
			return false;
	}
}

struct ZoneVisit {
	int32_t   lvl          = 0;
	uint32_t  aliveSamples = 0; // 5 Hz -> sec = (aliveSamples + 2) / 5
	uint32_t  deaths       = 0;
	bool      wasAlive     = false;
	PoolStats hp, mp, st;

	// Skill sequence tracking (25 Hz)
	std::vector<SkillCount> skillCounts;
	std::vector<SkillRun>   skillSeq;
	uint32_t totalCasts      = 0;
	uint32_t skillSwitches   = 0;
	int32_t  lastCastSkill   = -1;
	bool     inActionMode    = false;
	uint32_t actionHoldTicks = 0;
	int32_t  lastActionSkill = -1;
	// Paladin right-click aura swap debounce (~0.48s = 12 ticks)
	int32_t  confirmedAura    = 0; // 0 = no aura recorded yet in this zone
	int32_t  pendingAura      = 0;
	uint32_t pendingAuraTicks = 0;

	void Reset(int32_t newLvl, bool startAlive) {
		lvl = newLvl;
		aliveSamples = 0;
		deaths = 0;
		wasAlive = startAlive;
		hp.Reset();
		mp.Reset();
		st.Reset();
		skillCounts.clear();
		skillSeq.clear();
		totalCasts = 0;
		skillSwitches = 0;
		lastCastSkill = -1;
		inActionMode = false;
		actionHoldTicks = 0;
		lastActionSkill = -1;
		confirmedAura = 0;
		pendingAura = 0;
		pendingAuraTicks = 0;
	}

	void RecordSkill(uint16_t sid) {
		++totalCasts;
		if (lastCastSkill >= 0 && lastCastSkill != static_cast<int32_t>(sid)) {
			++skillSwitches;
		}
		lastCastSkill = static_cast<int32_t>(sid);
		bool found = false;
		for (auto& sc : skillCounts) {
			if (sc.skillId == sid) {
				++sc.count;
				found = true;
				break;
			}
		}
		if (!found && skillCounts.size() < 32) {
			skillCounts.push_back({ sid, 1 });
		}
		if (!skillSeq.empty() && skillSeq.back().skillId == sid) {
			if (skillSeq.back().count < 999) ++skillSeq.back().count;
		} else if (skillSeq.size() < 24) {
			skillSeq.push_back({ sid, 1 });
		}
	}
};

static ZoneVisit              gVisit {};
static std::mutex             gVisitMutex;
static std::atomic<uint64_t>  gLastFrameTickMs { 0 };
static std::atomic<bool>      gWatchdogRunning { false };
static std::thread            gWatchdogThread;

static void FormatPoolBand(const PoolStats& ps, uint32_t total, int out[4]) {
	if (total == 0) {
		out[0] = out[1] = out[2] = out[3] = 0;
		return;
	}
	int sum = 0;
	int maxIdx = 0;
	for (int i = 0; i < 4; ++i) {
		out[i] = static_cast<int>((ps.band[i] * 100ULL + total / 2) / total);
		sum += out[i];
		if (ps.band[i] > ps.band[maxIdx]) maxIdx = i;
	}
	if (sum != 100) out[maxIdx] += (100 - sum);
	if (out[maxIdx] < 0) out[maxIdx] = 0;
}

static void FlushZoneVisitLocked() {
	if (gVisit.lvl <= 0 || IsTownLevel(gVisit.lvl)) return;
	if (gVisit.aliveSamples < 15 && gVisit.deaths == 0) return; // skip <3s doorway passes unless a death happened
	const uint32_t sec = (gVisit.aliveSamples + 2) / 5;
	int hb[4], mb[4], sb[4];
	FormatPoolBand(gVisit.hp, gVisit.aliveSamples, hb);
	FormatPoolBand(gVisit.mp, gVisit.aliveSamples, mb);
	FormatPoolBand(gVisit.st, gVisit.aliveSamples, sb);

	char skBuf[256] = "";
	if (gVisit.totalCasts > 0 && !gVisit.skillCounts.empty()) {
		std::vector<SkillCount> sorted = gVisit.skillCounts;
		std::sort(sorted.begin(), sorted.end(), [](const SkillCount& a, const SkillCount& b) {
			return a.count > b.count;
		});
		const uint32_t swPct = (gVisit.totalCasts > 1)
			? static_cast<uint32_t>((gVisit.skillSwitches * 100ULL) / (gVisit.totalCasts - 1))
			: 0;
		size_t pos = 0;
		pos += static_cast<size_t>(std::snprintf(skBuf + pos, sizeof(skBuf) - pos, " sk="));
		const size_t maxSk = sorted.size() < 8 ? sorted.size() : 8;
		for (size_t i = 0; i < maxSk && pos + 16 < sizeof(skBuf); ++i) {
			pos += static_cast<size_t>(std::snprintf(skBuf + pos, sizeof(skBuf) - pos, "%s%u:%u",
				i == 0 ? "" : ",", sorted[i].skillId, sorted[i].count));
		}
		if (pos + 24 < sizeof(skBuf)) {
			pos += static_cast<size_t>(std::snprintf(skBuf + pos, sizeof(skBuf) - pos, " sw=%u seq=", swPct));
		}
		for (size_t i = 0; i < gVisit.skillSeq.size() && pos + 14 < sizeof(skBuf); ++i) {
			pos += static_cast<size_t>(std::snprintf(skBuf + pos, sizeof(skBuf) - pos, "%s%ux%u",
				i == 0 ? "" : ",", gVisit.skillSeq[i].skillId, gVisit.skillSeq[i].count));
		}
	}

	LogLine("[Castalia] zstat=%d sec=%u deaths=%u hp=%d,%d,%d,%d,%u,%u mp=%d,%d,%d,%d,%u,%u st=%d,%d,%d,%d,%u,%u%s",
		gVisit.lvl, sec, gVisit.deaths,
		hb[0], hb[1], hb[2], hb[3], gVisit.hp.dips50, gVisit.hp.dips25,
		mb[0], mb[1], mb[2], mb[3], gVisit.mp.dips50, gVisit.mp.dips25,
		sb[0], sb[1], sb[2], sb[3], gVisit.st.dips50, gVisit.st.dips25,
		skBuf);
	gVisit.lvl = 0;
}

static void FlushZoneVisit() {
	std::lock_guard<std::mutex> lk(gVisitMutex);
	FlushZoneVisitLocked();
}

static void WriteLiveContextSnapshot();

static void IdleFlushWatchdog() {
	int liveSnapTicks = 0;
	while (gWatchdogRunning.load(std::memory_order_relaxed)) {
		std::this_thread::sleep_for(std::chrono::milliseconds(500));
		if (!gWatchdogRunning.load(std::memory_order_relaxed)) break;
		const uint64_t lastMs = gLastFrameTickMs.load(std::memory_order_relaxed);
		if (lastMs == 0) continue;
		const uint64_t nowMs = GetTickCount64();
		if (nowMs >= lastMs && (nowMs - lastMs) >= 1500) {
			std::lock_guard<std::mutex> lk(gVisitMutex);
			if (gVisit.lvl > 0) {
				FlushZoneVisitLocked();
			}
		} else if (++liveSnapTicks >= 4) {
			liveSnapTicks = 0;
			WriteLiveContextSnapshot();
		}
	}
}

static bool ReadSkillNodeId(uintptr_t skillNodePtr, uint16_t* outId) {
	if (skillNodePtr <= 0x10000 || (skillNodePtr & 0x7) != 0) return false;
	uintptr_t txtPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(skillNodePtr) + 0x00, &txtPtr)) return false;
	if (txtPtr <= 0x10000 || (txtPtr & 0x3) != 0) return false;
	uint16_t sid = 0xFFFF;
	if (!SafeReadU16(reinterpret_cast<const uint8_t*>(txtPtr) + 0x00, &sid)) return false;
	if (sid > 600) return false;
	*outId = sid;
	return true;
}

static void DiscoverSkillListLayout(Unit* player) {
	if (gInfoProbed || !player) return;
	++gInfoProbeTries;
	for (int32_t uOff = 0x80; uOff <= 0x160; uOff += 0x08) {
		if (uOff == gStatListOff) continue;
		uintptr_t infoPtr = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + uOff, &infoPtr)) continue;
		if (infoPtr <= 0x10000 || (infoPtr & 0x7) != 0) continue;

		uintptr_t pFirst = 0, pLeft = 0, pRight = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x00, &pFirst)) continue;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x08, &pLeft)) continue;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x10, &pRight)) continue;
		if (pFirst <= 0x10000 || (pFirst & 0x7) != 0) continue;
		if (pLeft <= 0x10000 || (pLeft & 0x7) != 0) continue;
		if (pRight <= 0x10000 || (pRight & 0x7) != 0) continue;

		bool seenZero = false, seenLeft = false, seenRight = false;
		int count = 0;
		uintptr_t cur = pFirst;
		bool valid = true;
		while (cur > 0x10000 && count < 96) {
			uint16_t sid = 0xFFFF;
			if (!ReadSkillNodeId(cur, &sid)) {
				valid = false;
				break;
			}
			if (sid == 0) seenZero = true;
			if (cur == pLeft) seenLeft = true;
			if (cur == pRight) seenRight = true;
			++count;
			uintptr_t nxt = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + 0x08, &nxt)) {
				valid = false;
				break;
			}
			if (nxt == cur) { valid = false; break; }
			cur = nxt;
		}
		if (valid && count >= 2 && seenZero && seenLeft && seenRight) {
			gInfoProbed = true;
			gInfoOff = uOff;
			uint16_t lId = 0, rId = 0;
			ReadSkillNodeId(pLeft, &lId);
			ReadSkillNodeId(pRight, &rId);
			LogLine("[Castalia] Discovered Unit::pInfo=+0x%X (skills=%d left=%u right=%u)", uOff, count, lId, rId);
			return;
		}
	}
	if (gInfoProbeTries >= 5) {
		gInfoProbed = true;
		LogLine("[Castalia] Note: Unit::pInfo not matched after %d tries.", gInfoProbeTries);
	}
}

static void SamplePlayerSkills25Hz(Game* game) {
	if (!game || !gBase || gTrackedPlayerGuid == 0 || gInfoOff < 0) return;
	std::lock_guard<std::mutex> lk(gVisitMutex);
	if (gVisit.lvl <= 0 || IsTownLevel(gVisit.lvl) || !gVisit.wasAlive) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(game, 0, gTrackedPlayerGuid);
	if (!player) return;

	uint32_t dwMode = 0;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x0C, &dwMode)) return;

	uintptr_t infoPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + gInfoOff, &infoPtr) || infoPtr <= 0x10000) return;

	// 1. Track active cast/attack skill transitions (25 Hz)
	if (IsActionMode(dwMode)) {
		uintptr_t pUsed = 0;
		SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x18, &pUsed);
		uint16_t usedId = 0xFFFF;
		if (!ReadSkillNodeId(pUsed, &usedId)) {
			// Fallback to left skill if pUsedSkill is null during transition
			uintptr_t pLeft = 0;
			SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x08, &pLeft);
			ReadSkillNodeId(pLeft, &usedId);
		}
		if (usedId <= 600) {
			if (!gVisit.inActionMode) {
				gVisit.inActionMode = true;
				gVisit.actionHoldTicks = 1;
				gVisit.lastActionSkill = static_cast<int32_t>(usedId);
				gVisit.RecordSkill(usedId);
			} else {
				++gVisit.actionHoldTicks;
				if (static_cast<int32_t>(usedId) != gVisit.lastActionSkill) {
					gVisit.lastActionSkill = static_cast<int32_t>(usedId);
					gVisit.actionHoldTicks = 1;
					gVisit.RecordSkill(usedId);
				} else if (gVisit.actionHoldTicks >= 20) {
					// Continuous held-button cast/attack cadence (~0.80s, avoids double-counting 15f casts)
					gVisit.actionHoldTicks = 0;
					gVisit.RecordSkill(usedId);
				}
			}
		}
	} else {
		gVisit.inActionMode = false;
		gVisit.actionHoldTicks = 0;
		gVisit.lastActionSkill = -1;
	}

	// 2. Track active Paladin right-click Aura (including initial aura on zone entry) with ~0.48s dwell debounce
	uintptr_t pRight = 0;
	if (SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x10, &pRight)) {
		uint16_t rightId = 0xFFFF;
		const int32_t curAura = (ReadSkillNodeId(pRight, &rightId) && IsPaladinAuraSkill(rightId))
			? static_cast<int32_t>(rightId)
			: 0;
		if (curAura == gVisit.pendingAura) {
			if (gVisit.pendingAuraTicks < 100) ++gVisit.pendingAuraTicks;
			if (gVisit.pendingAuraTicks == 12 && curAura != gVisit.confirmedAura) {
				if (curAura > 0) {
					gVisit.RecordSkill(static_cast<uint16_t>(curAura));
				}
				gVisit.confirmedAura = curAura;
			}
		} else {
			gVisit.pendingAura = curAura;
			gVisit.pendingAuraTicks = 1;
		}
	}
}

struct StatProbeVals {
	int32_t hp = -1, maxHp = -1;
	int32_t mp = -1, maxMp = -1;
	int32_t st = -1, maxSt = -1;
	int32_t str = 0, ene = 0, dex = 0, vit = 0;
	int32_t level = 0, def = 0;
	int32_t fres = 0, lres = 0, cres = 0, pres = 0;
	uint32_t exp = 0;
	bool hasStr = false, hasEne = false, hasDex = false, hasVit = false;
	bool hasLevel = false, hasDef = false, hasExp = false;
	bool hasFres = false, hasLres = false, hasCres = false, hasPres = false;
};

static bool ScanStatArrayEx(uintptr_t statListPtr, int32_t arrOff, int32_t stride, int32_t idOff, int32_t valOff, int32_t idShift, StatProbeVals* out) {
	uintptr_t arrPtr = 0;
	uint32_t countWord = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(statListPtr) + arrOff, &arrPtr)) return false;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(statListPtr) + arrOff + 8, &countWord)) return false;
	const uint16_t count = static_cast<uint16_t>(countWord & 0xFFFF);
	if (arrPtr <= 0x10000 || (arrPtr & 0x3) != 0 || count < 3 || count > 512) return false;

	for (uint16_t i = 0; i < count; ++i) {
		uint32_t head = 0, valU = 0;
		const uint8_t* elem = reinterpret_cast<const uint8_t*>(arrPtr) + static_cast<size_t>(i) * static_cast<size_t>(stride);
		if (!SafeReadU32(elem + idOff, &head) || !SafeReadU32(elem + valOff, &valU)) return false;
		const uint16_t statId = static_cast<uint16_t>((head >> idShift) & 0xFFFF);
		const int32_t val = static_cast<int32_t>(valU);
		switch (statId) {
			case 0:  out->str   = val; out->hasStr   = true; break;
			case 1:  out->ene   = val; out->hasEne   = true; break;
			case 2:  out->dex   = val; out->hasDex   = true; break;
			case 3:  out->vit   = val; out->hasVit   = true; break;
			case 6:  out->hp    = val; break;
			case 7:  out->maxHp = val; break;
			case 8:  out->mp    = val; break;
			case 9:  out->maxMp = val; break;
			case 10: out->st    = val; break;
			case 11: out->maxSt = val; break;
			case 12: out->level = val; out->hasLevel = true; break;
			case 13: out->exp   = valU; out->hasExp  = true; break;
			case 31: out->def   = val; out->hasDef   = true; break;
			case 39: out->fres  = val; out->hasFres  = true; break;
			case 41: out->lres  = val; out->hasLres  = true; break;
			case 43: out->cres  = val; out->hasCres  = true; break;
			case 45: out->pres  = val; out->hasPres  = true; break;
			default: break;
		}
	}
	return true;
}

static int gStatProbeTries = 0;

static bool TryStatListPtr(uintptr_t slPtr, int32_t* outBase, int32_t* outFull, int32_t* outStride, int32_t* outIdOff, int32_t* outValOff, int32_t* outShift, StatProbeVals* outVals) {
	if (slPtr <= 0x10000 || (slPtr & 0x7) != 0) return false;
	struct LayoutCand { int32_t stride; int32_t idOff; int32_t valOff; int32_t shift; };
	const LayoutCand cands[] = {
		{ 16, 4,  8,  0 },
		{ 16, 0,  8, 16 },
		{ 16, 0,  8,  0 },
		{ 24, 4,  8,  0 },
		{ 24, 0,  8, 16 },
		{ 24, 0, 16, 16 },
		{  8, 0,  4, 16 },
		{  8, 0,  4,  0 },
	};
	for (const auto& c : cands) {
		int32_t foundBase = -1;
		int32_t foundFull = -1;
		StatProbeVals bestVals {};
		for (int32_t aOff = 0x18; aOff <= 0x140; aOff += 0x08) {
			StatProbeVals v {};
			if (!ScanStatArrayEx(slPtr, aOff, c.stride, c.idOff, c.valOff, c.shift, &v)) continue;
			const bool hasHpMp = (v.hp >= 0 && v.maxHp > 0 && v.maxHp < (1 << 25) &&
				v.maxMp > 0 && v.maxMp < (1 << 25));
			if (hasHpMp && foundBase < 0) {
				foundBase = aOff;
				bestVals = v;
			} else if (foundBase >= 0 && v.maxHp > 0 && v.maxHp < (1 << 25) && v.maxMp > 0) {
				foundFull = aOff;
				if (v.maxHp > bestVals.maxHp) bestVals.maxHp = v.maxHp;
				if (v.maxMp > bestVals.maxMp) bestVals.maxMp = v.maxMp;
				if (v.maxSt > bestVals.maxSt) bestVals.maxSt = v.maxSt;
				if (bestVals.st < 0 && v.st >= 0) bestVals.st = v.st;
				break;
			}
		}
		if (foundBase >= 0) {
			*outBase   = foundBase;
			*outFull   = foundFull;
			*outStride = c.stride;
			*outIdOff  = c.idOff;
			*outValOff = c.valOff;
			*outShift  = c.shift;
			*outVals   = bestVals;
			return true;
		}
	}
	return false;
}

static void DiscoverStatListLayout(Unit* player, uint32_t pGuid) {
	if (gStatProbed || !player) return;
	++gStatProbeTries;
	int32_t ownerMatchOff = -1;
	uintptr_t ownerMatchPtr = 0;
	for (int32_t uOff = 0x40; uOff <= 0x180; uOff += 0x08) {
		uintptr_t slPtr = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + uOff, &slPtr)) continue;
		if (slPtr <= 0x10000 || (slPtr & 0x7) != 0) continue;
		uint32_t oType = 0xFFFFFFFF, oGuid = 0xFFFFFFFF;
		if (SafeReadU32(reinterpret_cast<const uint8_t*>(slPtr) + 0x08, &oType) &&
			SafeReadU32(reinterpret_cast<const uint8_t*>(slPtr) + 0x0C, &oGuid) &&
			oType == 0 && oGuid == pGuid) {
			ownerMatchOff = uOff;
			ownerMatchPtr = slPtr;
		}
		int32_t foundBase = -1, foundFull = -1, foundStride = 16, foundIdOff = 4, foundValOff = 8, foundShift = 0;
		StatProbeVals bestVals {};
		if (TryStatListPtr(slPtr, &foundBase, &foundFull, &foundStride, &foundIdOff, &foundValOff, &foundShift, &bestVals)) {
			gStatProbed     = true;
			gStatListOff    = uOff;
			gBaseStatArrOff = foundBase;
			gFullStatArrOff = foundFull;
			gStatStride     = foundStride;
			gStatIdOff      = foundIdOff;
			gStatValOff     = foundValOff;
			gStatIdShift    = foundShift;
			LogLine("[Castalia] Discovered Unit::pStatListEx=+0x%X, baseArr=+0x%X, fullArr=+0x%X, stride=%d, idOff=+%d, valOff=+%d, shift=%d (hp=%d/%d mp=%d/%d st=%d/%d)",
				uOff, foundBase, foundFull, foundStride, foundIdOff, foundValOff, foundShift,
				bestVals.hp >> 8, bestVals.maxHp >> 8,
				bestVals.mp >> 8, bestVals.maxMp >> 8,
				bestVals.st >> 8, bestVals.maxSt >> 8);
			return;
		}
	}
	if (gStatProbeTries >= 5) {
		gStatProbed = true;
		LogLine("[Castalia] Note: Unit::pStatListEx not matched after %d tries (ownerMatch=+0x%X).", gStatProbeTries, ownerMatchOff);
		if (ownerMatchPtr > 0x10000) {
			uintptr_t p = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(ownerMatchPtr) + 0x30, &p) && p > 0x10000) {
				for (int row = 0; row < 6; ++row) {
					uint32_t d0 = 0, d1 = 0, d2 = 0, d3 = 0;
					SafeReadU32(reinterpret_cast<const uint8_t*>(p) + row * 16 + 0, &d0);
					SafeReadU32(reinterpret_cast<const uint8_t*>(p) + row * 16 + 4, &d1);
					SafeReadU32(reinterpret_cast<const uint8_t*>(p) + row * 16 + 8, &d2);
					SafeReadU32(reinterpret_cast<const uint8_t*>(p) + row * 16 + 12, &d3);
					LogLine("[Castalia]   BaseStat+0x%02X: %08X %08X %08X %08X", row * 16, d0, d1, d2, d3);
				}
			}
		}
	}
}

static bool ReadPlayerPools(Unit* player, StatProbeVals* out) {
	if (gStatListOff < 0 || gBaseStatArrOff < 0 || !player) return false;
	uintptr_t slPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + gStatListOff, &slPtr) || slPtr <= 0x10000) return false;
	StatProbeVals base {};
	if (!ScanStatArrayEx(slPtr, gBaseStatArrOff, gStatStride, gStatIdOff, gStatValOff, gStatIdShift, &base)) return false;
	*out = base;
	if (gFullStatArrOff >= 0) {
		StatProbeVals full {};
		if (ScanStatArrayEx(slPtr, gFullStatArrOff, gStatStride, gStatIdOff, gStatValOff, gStatIdShift, &full)) {
			if (full.maxHp > out->maxHp) out->maxHp = full.maxHp;
			if (full.maxMp > out->maxMp) out->maxMp = full.maxMp;
			if (full.maxSt > out->maxSt) out->maxSt = full.maxSt;
			if (out->hp < 0 && full.hp >= 0) out->hp = full.hp;
			if (out->mp < 0 && full.mp >= 0) out->mp = full.mp;
			if (out->st < 0 && full.st >= 0) out->st = full.st;
			if (full.hasStr)   { out->str   = full.str;   out->hasStr   = true; }
			if (full.hasEne)   { out->ene   = full.ene;   out->hasEne   = true; }
			if (full.hasDex)   { out->dex   = full.dex;   out->hasDex   = true; }
			if (full.hasVit)   { out->vit   = full.vit;   out->hasVit   = true; }
			if (full.hasLevel && full.level > 0) { out->level = full.level; out->hasLevel = true; }
			if (full.hasDef)   { out->def   = full.def;   out->hasDef   = true; }
			if (full.hasFres)  { out->fres  = full.fres;  out->hasFres  = true; }
			if (full.hasLres)  { out->lres  = full.lres;  out->hasLres  = true; }
			if (full.hasCres)  { out->cres  = full.cres;  out->hasCres  = true; }
			if (full.hasPres)  { out->pres  = full.pres;  out->hasPres  = true; }
		}
	}
	return out->maxHp > 0;
}

static int ComputePct(int32_t cur, int32_t mx) {
	if (mx <= 0 || cur <= 0) return 0;
	if (cur >= mx) return 100;
	return static_cast<int>((static_cast<int64_t>(cur) * 100LL) / static_cast<int64_t>(mx));
}

static bool IsValidRoomPtr(uintptr_t ptr, RoomLevelFn roomLevel) {
	if (ptr <= 0x10000 || (ptr & 0x7) != 0) return false;
	uintptr_t probe = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(ptr) + kRoomUnitFirstOff, &probe)) return false;
	const int32_t lvl = roomLevel(reinterpret_cast<Room*>(ptr));
	return lvl > 0 && lvl < 256;
}

static void DiscoverRoomsNearLayout(Room* room, RoomLevelFn roomLevel) {
	if (gNearProbed || !room) return;
	gNearProbed = true;
	const uintptr_t selfPtr = reinterpret_cast<uintptr_t>(room);
	for (int32_t ptrOff = 0x00; ptrOff <= 0x40; ptrOff += 0x08) {
		uintptr_t arr = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + ptrOff, &arr)) continue;
		if (arr <= 0x10000 || (arr & 0x7) != 0) continue;
		bool foundSelf = false;
		int validRun = 0;
		for (int i = 0; i < 16; ++i) {
			uintptr_t elem = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(arr) + i * sizeof(uintptr_t), &elem)) break;
			if (!IsValidRoomPtr(elem, roomLevel)) break;
			if (elem == selfPtr) foundSelf = true;
			++validRun;
		}
		if (!foundSelf || validRun < 2) continue;
		// Find matching count field (uint32_t == validRun) on Room1
		for (int32_t cntOff = 0x08; cntOff <= 0xC0; cntOff += 0x04) {
			if (cntOff == ptrOff || cntOff == ptrOff + 4) continue;
			uint32_t cnt = 0;
			if (!SafeReadU32(reinterpret_cast<const uint8_t*>(room) + cntOff, &cnt)) continue;
			if (cnt == static_cast<uint32_t>(validRun)) {
				gNearPtrOff = ptrOff;
				gNearCntOff = cntOff;
				LogLine("[Expedition] Discovered Room1::pRoomsNear=+0x%X, dwRoomsNear=+0x%X (initial count=%u)",
					ptrOff, cntOff, cnt);
				return;
			}
		}
	}
	LogLine("[Expedition] Note: Room1::pRoomsNear layout not matched; falling back to single-room scan.");
}

static void CheckAnyPlayerSummonAllyCb(Game* /*game*/, Unit* player, void* /*ctx*/) {
	if (!player || gInfoOff < 0 || !gBase) return;
	uint32_t dwMode = 0;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x0C, &dwMode)) return;
	if (!IsActionMode(dwMode)) return;
	uintptr_t infoPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + gInfoOff, &infoPtr) || infoPtr <= 0x10000) return;
	uintptr_t pUsed = 0;
	SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x18, &pUsed);
	uint16_t usedId = 0xFFFF;
	if (ReadSkillNodeId(pUsed, &usedId) && usedId == kSummonAllySkillId) {
		auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		Room* r = unitRoom(player);
		const int32_t lvl = r ? roomLevel(r) : -1;
		if (lvl > 0) {
			gLastSummonAllyCastTick  = gTickCount;
			gLastSummonAllyCastLevel = lvl;
		}
	}
}

static void ScanSingleRoom(Game* game, Room* targetRoom, RoomLevelFn roomLevel) {
	if (!targetRoom) return;
	const int32_t lvl = roomLevel(targetRoom);
	if (lvl <= 0) return;
	const bool inTown = IsTownLevel(lvl);
	if (inTown) return;

	struct Target { Unit* unit; uint32_t cls; uint32_t guid; };
	Target wpTargets[16];
	int wpCount = 0;

	uintptr_t cur = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(targetRoom) + kRoomUnitFirstOff, &cur)) return;
	int guard = 0;
	while (cur > 0x10000 && guard++ < 256) {
		uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF, uGuid = 0xFFFFFFFF;
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
		SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
		if (uType == 2) {
			if (IsWaypointClass(uClass)) {
				if (wpCount < 16) {
					wpTargets[wpCount++] = { reinterpret_cast<Unit*>(cur), uClass, uGuid };
				}
			} else if (uClass == 59 && !IsPortalTracked(uGuid)) {
				const uint32_t townGuid = FindTwinTownPortal(game, uGuid);
				if (IsQuestExitPortalLevel(lvl) && !WasSummonAllyCastRecentlyOnLevel(lvl)) {
					// Boss quest exit portal (Andariel Catacombs 4 / Tyrael Duriel Tomb):
					// no player cast Summon Ally (411) on this level -> leave clickable & permanent!
					gIgnoredQuestPortals.push_back(uGuid);
					if (townGuid != 0) {
						gIgnoredQuestPortals.push_back(townGuid);
					}
					LogLine("[Expedition] Ignoring quest exit portal field=%u town=%u (lvl=%d, no Summon Ally cast)",
						uGuid, townGuid, lvl);
				} else {
					if (WasSummonAllyCastRecentlyOnLevel(lvl)) {
						gLastSummonAllyCastTick  = 0;
						gLastSummonAllyCastLevel = -1;
					}
					// Summoning Stone portal: lock one-way immediately and expire both ends after 15s.
					MakeFieldPortalOneWay(reinterpret_cast<Unit*>(cur), uGuid, lvl);
					gTimedPortals.push_back({ uGuid, townGuid, gTickCount + kPortalDurationFrames });
					LogLine("[Expedition] Tracked Summoning Stone portal pair field=%u town=%u (lvl=%d, expires at tick %u)",
						uGuid, townGuid, lvl, gTickCount + kPortalDurationFrames);
				}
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

// ── Playtest Notes: Rolling 3-Minute Encounter Buffer & /n Command ──────────
static const D2RL::ChatCommandService* gChatCommands = nullptr;
static const D2RL::InputService*       gInputSvc     = nullptr;
static D2RL::Input::ActionHandle       gSortAction   = 0;
static const D2RL::SharedEventService* gSharedEvents = nullptr;
static D2RL::SharedEvents::ListenerHandle gUiMsgListener = 0;
static const D2RL::WidgetService*      gWidgetSvc    = nullptr;
static D2RL::Widgets::WidgetHandle     gWiredSortBtn = D2RL::Widgets::InvalidHandle;
static std::atomic<bool>               gSortBtnNeedsRewire{true};
static std::mutex                      gPlaytestMutex;
static constexpr uint64_t              kEncounterWindowMs = 180000ULL;

struct LivePlayerSnap {
	bool     valid      = false;
	uint64_t tsMs       = 0;
	uint32_t classId    = 0;
	int32_t  zone       = 0;
	int32_t  level      = 0;
	int32_t  hp = 0, maxHp = 0, hpPct = 100;
	int32_t  mp = 0, maxMp = 0, mpPct = 100;
	int32_t  st = 0, maxSt = 0, stPct = 100;
	int32_t  str = 0, dex = 0, vit = 0, ene = 0;
	int32_t  def = 0;
	int32_t  fres = 0, lres = 0, cres = 0, pres = 0;
	uint16_t leftSkill  = 0;
	uint16_t rightSkill = 0;
};

struct SecSample {
	uint64_t tsMs   = 0;
	int32_t  zone   = 0;
	int      hpPct  = 100;
	int      mpPct  = 100;
	int      stPct  = 100;
	bool     isDead = false;
};

struct MonsterSighting {
	uint32_t guid        = 0;
	uint32_t classId     = 0;
	int32_t  zone        = 0;
	uint64_t firstSeenMs = 0;
	uint64_t lastSeenMs  = 0;
	bool     dead        = false;
};

static LivePlayerSnap               gLiveSnap {};
static std::vector<SecSample>       gSecSamples;
static std::vector<MonsterSighting> gMonsterSightings;
static uint64_t                     gLastEncounterSampleMs = 0;

static void ResetPlaytestBuffers() {
	std::lock_guard<std::mutex> lk(gPlaytestMutex);
	gLiveSnap = {};
	gSecSamples.clear();
	gMonsterSightings.clear();
	gLastEncounterSampleMs = 0;
}

static void RecordMonsterSightingLocked(uint32_t guid, uint32_t classId, int32_t zone, bool dead, uint64_t nowMs) {
	for (auto& s : gMonsterSightings) {
		if (s.guid == guid) {
			s.lastSeenMs = nowMs;
			s.zone = zone;
			if (dead) s.dead = true;
			return;
		}
	}
	if (gMonsterSightings.size() >= 512) {
		gMonsterSightings.erase(gMonsterSightings.begin());
	}
	gMonsterSightings.push_back({ guid, classId, zone, nowMs, nowMs, dead });
}

static void ScanRoomMonsters(Room* targetRoom, RoomLevelFn roomLevel, uint64_t nowMs) {
	if (!targetRoom) return;
	const int32_t lvl = roomLevel(targetRoom);
	if (lvl <= 0 || IsTownLevel(lvl)) return;

	uintptr_t cur = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(targetRoom) + kRoomUnitFirstOff, &cur)) return;
	struct SeenMob { uint32_t guid; uint32_t cls; bool dead; };
	SeenMob local[64];
	int localCount = 0;

	int guard = 0;
	while (cur > 0x10000 && guard++ < 256) {
		uint32_t uType = 0xFFFFFFFF;
		if (SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType) && uType == 1) {
			uint32_t uClass = 0xFFFFFFFF, uGuid = 0, uMode = 0;
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x0C, &uMode);
			if (uGuid != 0 && uClass < 2048 && localCount < 64) {
				// D2R MONMODE_DEATH == 0, MONMODE_DEAD == 12
				const bool dead = (uMode == 0 || uMode == 12);
				local[localCount++] = { uGuid, uClass, dead };
			}
		}
		uintptr_t nxt = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt)) break;
		cur = nxt;
	}

	if (localCount > 0) {
		std::lock_guard<std::mutex> lk(gPlaytestMutex);
		for (int i = 0; i < localCount; ++i) {
			RecordMonsterSightingLocked(local[i].guid, local[i].cls, lvl, local[i].dead, nowMs);
		}
	}
}

static std::string EscapeJsonStr(const char* s) {
	std::string out;
	if (!s) return out;
	for (const unsigned char* p = reinterpret_cast<const unsigned char*>(s); *p; ++p) {
		const unsigned char c = *p;
		if (c == '"')       out += "\\\"";
		else if (c == '\\') out += "\\\\";
		else if (c == '\n') out += "\\n";
		else if (c == '\r') out += "\\r";
		else if (c == '\t') out += "\\t";
		else if (c < 0x20)  continue;
		else                out.push_back(static_cast<char>(c));
	}
	return out;
}

static std::string FormatUtcIso8601() {
	std::time_t t = std::time(nullptr);
	std::tm utc {};
	gmtime_s(&utc, &t);
	char buf[32];
	std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02dZ",
		utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
		utc.tm_hour, utc.tm_min, utc.tm_sec);
	return std::string(buf);
}

static bool BuildPlaytestSnapshotJson(const std::string& note, std::string* outJson, std::string* outReply) {
	const uint64_t nowMs = GetTickCount64();
	const uint64_t cutoffMs = (nowMs > kEncounterWindowMs) ? (nowMs - kEncounterWindowMs) : 0;

	LivePlayerSnap snap {};
	std::vector<SecSample> samples;
	std::vector<MonsterSighting> sightings;
	{
		std::lock_guard<std::mutex> lk(gPlaytestMutex);
		snap = gLiveSnap;
		for (const auto& s : gSecSamples) {
			if (s.tsMs >= cutoffMs) samples.push_back(s);
		}
		for (const auto& m : gMonsterSightings) {
			if (m.lastSeenMs >= cutoffMs) sightings.push_back(m);
		}
	}

	std::vector<SkillCount> recentSkills;
	{
		std::lock_guard<std::mutex> lk(gVisitMutex);
		recentSkills = gVisit.skillCounts;
	}

	// Aggregate per-zone stats over the rolling 3m window
	struct ZoneAgg { int32_t id; int sec; int minHp; int minMp; int deaths; bool prevDead; };
	std::vector<ZoneAgg> zoneAggs;
	int minHpField = 101, minMpField = 101;
	int minHpAny = 101, minMpAny = 101;
	for (const auto& s : samples) {
		if (s.hpPct < minHpAny) minHpAny = s.hpPct;
		if (s.mpPct < minMpAny) minMpAny = s.mpPct;
		if (!IsTownLevel(s.zone)) {
			if (s.hpPct < minHpField) minHpField = s.hpPct;
			if (s.mpPct < minMpField) minMpField = s.mpPct;
		}
		ZoneAgg* za = nullptr;
		for (auto& z : zoneAggs) {
			if (z.id == s.zone) { za = &z; break; }
		}
		if (!za) {
			zoneAggs.push_back({ s.zone, 0, 100, 100, 0, false });
			za = &zoneAggs.back();
		}
		++za->sec;
		if (s.hpPct < za->minHp) za->minHp = s.hpPct;
		if (s.mpPct < za->minMp) za->minMp = s.mpPct;
		if (s.isDead && !za->prevDead) ++za->deaths;
		za->prevDead = s.isDead;
	}
	const int minHpOut = (minHpField <= 100) ? minHpField : (minHpAny <= 100 ? minHpAny : snap.hpPct);
	const int minMpOut = (minMpField <= 100) ? minMpField : (minMpAny <= 100 ? minMpAny : snap.mpPct);

	// Aggregate monsters by (zone, classId)
	struct MobAgg { uint32_t classId; int32_t zone; int seen; int killed; };
	std::vector<MobAgg> mobAggs;
	int totalSeen = 0, totalKilled = 0;
	for (const auto& m : sightings) {
		++totalSeen;
		if (m.dead) ++totalKilled;
		MobAgg* ma = nullptr;
		for (auto& x : mobAggs) {
			if (x.classId == m.classId && x.zone == m.zone) { ma = &x; break; }
		}
		if (!ma) {
			mobAggs.push_back({ m.classId, m.zone, 0, 0 });
			ma = &mobAggs.back();
		}
		++ma->seen;
		if (m.dead) ++ma->killed;
	}
	std::sort(mobAggs.begin(), mobAggs.end(), [](const MobAgg& a, const MobAgg& b) {
		return a.seen > b.seen;
	});
	if (mobAggs.size() > 24) mobAggs.resize(24);

	std::sort(recentSkills.begin(), recentSkills.end(), [](const SkillCount& a, const SkillCount& b) {
		return a.count > b.count;
	});
	if (recentSkills.size() > 12) recentSkills.resize(12);

	const bool hasHostTelemetry = snap.valid && (nowMs <= snap.tsMs || (nowMs - snap.tsMs) < 10000ULL);
	const std::string tsIso = FormatUtcIso8601();

	std::string json;
	json.reserve(1024);
	char tmp[512];
	json += "{\"ts\":\"";
	json += tsIso;
	json += "\",\"note\":\"";
	json += EscapeJsonStr(note.c_str());
	json += "\",\"host_telemetry\":";
	json += hasHostTelemetry ? "true" : "false";

	if (hasHostTelemetry) {
		std::snprintf(tmp, sizeof(tmp),
			",\"zone\":%d,\"window_sec\":180,\"min_hp_pct\":%d,\"min_mp_pct\":%d"
			",\"player\":{\"class_id\":%u,\"level\":%d,\"hp\":%d,\"max_hp\":%d,\"hp_pct\":%d"
			",\"mp\":%d,\"max_mp\":%d,\"mp_pct\":%d,\"st\":%d,\"max_st\":%d,\"st_pct\":%d"
			",\"str\":%d,\"dex\":%d,\"vit\":%d,\"ene\":%d,\"def\":%d"
			",\"fres\":%d,\"cres\":%d,\"lres\":%d,\"pres\":%d"
			",\"left_skill\":%u,\"right_skill\":%u}",
			snap.zone, minHpOut, minMpOut,
			snap.classId, snap.level, snap.hp, snap.maxHp, snap.hpPct,
			snap.mp, snap.maxMp, snap.mpPct, snap.st, snap.maxSt, snap.stPct,
			snap.str, snap.dex, snap.vit, snap.ene, snap.def,
			snap.fres, snap.cres, snap.lres, snap.pres,
			static_cast<unsigned>(snap.leftSkill), static_cast<unsigned>(snap.rightSkill));
		json += tmp;

		json += ",\"zones\":[";
		for (size_t i = 0; i < zoneAggs.size(); ++i) {
			if (i) json += ',';
			std::snprintf(tmp, sizeof(tmp), "{\"id\":%d,\"sec\":%d,\"min_hp\":%d,\"min_mp\":%d,\"deaths\":%d}",
				zoneAggs[i].id, zoneAggs[i].sec, zoneAggs[i].minHp, zoneAggs[i].minMp, zoneAggs[i].deaths);
			json += tmp;
		}
		json += "],\"monsters\":[";
		for (size_t i = 0; i < mobAggs.size(); ++i) {
			if (i) json += ',';
			std::snprintf(tmp, sizeof(tmp), "{\"class_id\":%u,\"zone\":%d,\"seen\":%d,\"killed\":%d}",
				mobAggs[i].classId, mobAggs[i].zone, mobAggs[i].seen, mobAggs[i].killed);
			json += tmp;
		}
		json += "],\"skills\":[";
		for (size_t i = 0; i < recentSkills.size(); ++i) {
			if (i) json += ',';
			std::snprintf(tmp, sizeof(tmp), "{\"id\":%u,\"n\":%u}",
				static_cast<unsigned>(recentSkills[i].skillId), recentSkills[i].count);
			json += tmp;
		}
		json += "]";
	}
	json += "}\n";

	if (outJson) *outJson = std::move(json);
	if (outReply) {
		char reply[255];
		if (hasHostTelemetry) {
			std::snprintf(reply, sizeof(reply),
				"[Note saved] z=%d lv=%d | 3m: %d mobs (%d dead), minHP %d%% - \"%.110s\"",
				snap.zone, snap.level, totalSeen, totalKilled, minHpOut, note.c_str());
		} else {
			std::snprintf(reply, sizeof(reply),
				"[Note saved (client-only)] \"%.160s\"", note.c_str());
		}
		*outReply = reply;
	}
	return hasHostTelemetry;
}

static void AppendPlaytestNote(const std::string& json) {
	const std::string notePath = castalia::GetModD2RLoaderDir() + "/logs/playtest-notes.jsonl";
	FILE* nf = std::fopen(notePath.c_str(), "a");
	if (!nf) nf = std::fopen("playtest-notes.jsonl", "a");
	if (nf) {
		std::fwrite(json.data(), 1, json.size(), nf);
		std::fflush(nf);
		std::fclose(nf);
	}
}

static void WriteLiveContextSnapshot() {
	std::string json;
	if (!BuildPlaytestSnapshotJson("", &json, nullptr)) return;
	const std::string baseLogs = castalia::GetModD2RLoaderDir() + "/logs";
	const std::string tmpPath = baseLogs + "/live-context.json.tmp";
	const std::string dstPath = baseLogs + "/live-context.json";
	FILE* lf = std::fopen(tmpPath.c_str(), "w");
	if (lf) {
		std::fwrite(json.data(), 1, json.size(), lf);
		std::fflush(lf);
		std::fclose(lf);
		MoveFileExA(tmpPath.c_str(), dstPath.c_str(), MOVEFILE_REPLACE_EXISTING);
	}
}

static std::string TrimNoteArgs(const char* arguments) {
	std::string note = arguments ? std::string(arguments) : std::string();
	while (!note.empty() && (note.front() == ' ' || note.front() == '\t')) note.erase(note.begin());
	while (!note.empty() && (note.back() == ' ' || note.back() == '\t' || note.back() == '\r' || note.back() == '\n')) note.pop_back();
	return note;
}

static void __cdecl OnNoteCommand(const D2RL::PluginContext* ctx, const char* arguments, void* /*userData*/) noexcept {
	const std::string note = TrimNoteArgs(arguments);
	if (note.empty()) {
		if (gChatCommands && gChatCommands->reply) {
			gChatCommands->reply(ctx, "[Castalia] Usage: /n <playtest note>  (captures last 3m encounters & live stats)");
		}
		return;
	}
	std::string json, reply;
	BuildPlaytestSnapshotJson(note, &json, &reply);
	AppendPlaytestNote(json);
	if (gChatCommands && gChatCommands->reply) {
		gChatCommands->reply(ctx, reply.c_str());
	}
}

static auto __cdecl OnConsoleNoteCommand(D2R::Game::Client* /*client*/, const D2RL::ConsoleCommandContext* cmd, void* /*userData*/) noexcept -> D2RL::ConsoleCommandResult {
	const std::string note = (cmd && cmd->args) ? TrimNoteArgs(cmd->args) : std::string();
	if (note.empty()) {
		if (gCtx) gCtx->LogInfo("[Castalia] Usage: n <playtest note>");
		return D2RL::ConsoleCommandResult::InvalidArguments;
	}
	std::string json, reply;
	BuildPlaytestSnapshotJson(note, &json, &reply);
	AppendPlaytestNote(json);
	if (gCtx) gCtx->LogInfo(reply.c_str());
	return D2RL::ConsoleCommandResult::Handled;
}

static const D2RL::InventoryService* gInvSvc = nullptr;
static const D2RL::ItemService*      gItemSvc = nullptr;
static const D2RL::ThreadService*    gThreadSvc = nullptr;
static const D2RL::NetworkService*   gNetSvc = nullptr;
static const D2RL::LifecycleService* gLifeSvc = nullptr;
static const D2RL::StatService*      gStatSvc = nullptr;
static const D2RL::CombatService*    gCombatSvc = nullptr;
static const D2RL::SoundService*     gSoundSvc  = nullptr;
static D2RL::Combat::ListenerHandle  gAmpTimedStateHandle = D2RL::Combat::InvalidHandle;
static D2RL::Combat::ListenerHandle  gAmpProcCastHandle   = D2RL::Combat::InvalidHandle;
static D2RL::Combat::ListenerHandle  gArmorBreakSfxHandles[3] = {
	D2RL::Combat::InvalidHandle,
	D2RL::Combat::InvalidHandle,
	D2RL::Combat::InvalidHandle,
};
static std::atomic<uint32_t>         gLastArmorBreakSfxTick{ 0u };
static const D2RL::EncounterService* gEncounterSvc = nullptr;
static D2RL::Encounters::ProviderHandle gEncounterProvider = D2RL::Encounters::InvalidProviderHandle;
static const D2RL::OverlayService*   gOverlaySvc = nullptr;
static D2RL::Overlay::CallbackHandle gOverlayCb  = D2RL::Overlay::InvalidCallbackHandle;
static const D2RL::ResourceService*  gResSvc     = nullptr;
static const D2RL::PanelService*     gPanelSvc   = nullptr;
static D2RL::Resources::RegistrationHandle gSublineRes   = 0;
static D2RL::Panels::RegistrationHandle    gSublinePanel = 0;
static std::string                         gSublinePanelJson;
static bool                                gSublinePanelOpen = false;
static uint32_t                            gSublineLastUnitId = 0;
static std::atomic<void*> gLastClientPlayerUnit{ nullptr };
static bool                                gSublineLastEnraged = false;
static int                                 gSublineLastSteps[6] = { 99, 99, 99, 99, 99, 99 };
static int                                 gSublineCalibStage = 0; // 0=not started, 1=batch0 set, 2=batch1 set, 3=done
static std::unordered_map<std::string, int32_t> gMeasuredTokenWidths;
static D2RL::Network::ChannelHandle  gCoreNetChan = D2RL::Network::InvalidChannelHandle;

// ── Castalia v1.2.0 Unique Archetype Director (Hot-Reloadable JSON + Minion Inheritance) ──
struct UniqueArchetypeState {
	CastaliaUnique::Archetype archetype;
	CastaliaUnique::Archetype archetype2; // None for Random Uniques; 2nd archetype for SuperUniques
	uint8_t                   diff;       // 0=Normal, 1=Nightmare, 2=Hell
	int16_t                   mlvl;
	uint32_t                  classId;
	uint8_t                   isMinion;   // 0=Unique/SuperUnique leader, 1=Minion inheriting 50% echo
	uint32_t                  spawnTick;  // Server tick when registered (guards Berserker spawn HP race)
};

struct ArchetypeBalanceConfig {
	int32_t playerScalePctPerExtra = 12;
	int32_t minionScalePct         = 50;
	int32_t superUniqueHpPct       = 120;
	int32_t speedCap[3]            = { 80, 95, 110 };
	int32_t mastery[3]             = { 25, 40, 60 };
	int32_t elemScalePct[3]        = { 125, 175, 225 };
	int32_t ltngScalePct[3]        = { 125, 175, 235 };
	int32_t poisScalePct[3]        = { 75, 112, 150 };

	// Cinderborn
	int32_t cinPhysRes = -35, cinFireRes = 105;
	// Frostbound
	int32_t froPhysRes = 35, froColdRes = 105, froColdLen = 250;
	int32_t froFrw[3] = { -15, -15, -15 }, froIas[3] = { -15, -15, -15 };
	// Stormcaller
	int32_t stoLtngRes = 105;
	int32_t stoFrw[3] = { 15, 20, 25 }, stoIas[3] = { 15, 20, 25 }, stoDef[3] = { -35, -35, -35 };
	// Plaguebearer
	int32_t bliPoisRes = 105, bliPoisLen = 175, bliSpawnHpPct = 80;
	// Juggernaut
	int32_t jugPhysRes = 105;
	int32_t jugDef[3] = { 100, 100, 100 }, jugEd[3] = { 100, 135, 175 }, jugCb[3] = { 10, 15, 25 };
	int32_t jugFhr[3] = { 50, 50, 50 }, jugFrw[3] = { -15, -15, -15 };
	// Ravager
	int32_t ravPhysRes = 35;
	int32_t ravFrw[3] = { 25, 35, 40 }, ravIas[3] = { 20, 30, 35 }, ravAnim[3] = { 15, 20, 25 };
	int32_t ravEd[3] = { 100, 125, 150 }, ravAr[3] = { 40, 50, 65 }, ravOw[3] = { 25, 25, 25 };
	int32_t ravDef[3] = { -25, -25, -25 }, ravFhr[3] = { -25, -25, -25 }, ravProc[3] = { 25, 35, 45 };
	// Hexweaver
	int32_t hexMagRes = 105, hexPhysRes = -35;
	int32_t hexFcr[3] = { 25, 35, 50 }, hexManaDrain[3] = { 3, 5, 8 }, hexProc[3] = { 25, 35, 45 };
	// Blooddrinker
	int32_t bldHealPct[3] = { 6, 8, 10 }, bldEd[3] = { 30, 50, 70 }, bldOw[3] = { 25, 35, 50 }, bldAr[3] = { 35, 50, 65 };
	// Spellbreaker
	int32_t spbAllRes = 70, spbPhysRes = -35;
	int32_t spbEd[3] = { 15, 25, 35 };
	// Berserker
	int32_t berEnrageHpPct = 50, berCalmPhysRes = 35, berRagePhysRes = -35;
	int32_t berCalmEd[3] = { 100, 125, 150 }, berRageEd[3] = { 200, 240, 280 };
	int32_t berRageFrw[3] = { 50, 65, 80 }, berRageIas[3] = { 60, 75, 90 }, berRageAr[3] = { 50, 50, 50 };
	// Marksman
	int32_t mrkPhysRes = -35;
	int32_t mrkEd[3] = { 15, 25, 35 }, mrkIas[3] = { 15, 20, 25 }, mrkFcr[3] = { 15, 20, 25 };
	int32_t mrkAr[3] = { 35, 50, 65 }, mrkDef[3] = { -25, -25, -25 };
};

static std::mutex gArchBalMutex;
static ArchetypeBalanceConfig gArchBal{};

static std::string ExtractJsonBlock(const std::string& json, const char* sectionKey) {
	const std::string needle = std::string("\"") + sectionKey + "\"";
	size_t pos = json.find(needle);
	if (pos == std::string::npos) return {};
	size_t open = json.find('{', pos + needle.size());
	if (open == std::string::npos) return {};
	int depth = 0;
	for (size_t i = open; i < json.size(); ++i) {
		if (json[i] == '{') ++depth;
		else if (json[i] == '}') {
			if (--depth == 0) return json.substr(open, i - open + 1);
		}
	}
	return {};
}

static bool ParseJsonIntInBlock(const std::string& blk, const char* key, int32_t& out) {
	if (blk.empty()) return false;
	const std::string needle = std::string("\"") + key + "\"";
	size_t pos = blk.find(needle);
	if (pos == std::string::npos) return false;
	size_t colon = blk.find(':', pos + needle.size());
	if (colon == std::string::npos) return false;
	const char* p = blk.c_str() + colon + 1;
	while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') ++p;
	char* end = nullptr;
	long v = std::strtol(p, &end, 10);
	if (end == p) return false;
	out = static_cast<int32_t>(v);
	return true;
}

static bool ParseJsonInt3InBlock(const std::string& blk, const char* key, int32_t out[3]) {
	if (blk.empty()) return false;
	const std::string needle = std::string("\"") + key + "\"";
	size_t pos = blk.find(needle);
	if (pos == std::string::npos) return false;
	size_t open = blk.find('[', pos + needle.size());
	size_t close = (open != std::string::npos) ? blk.find(']', open) : std::string::npos;
	if (open == std::string::npos || close == std::string::npos) return false;
	int32_t vals[3] = { out[0], out[1], out[2] };
	const char* p = blk.c_str() + open + 1;
	const char* lim = blk.c_str() + close;
	int idx = 0;
	while (p < lim && idx < 3) {
		while (p < lim && (*p == ' ' || *p == '\t' || *p == ',' || *p == '\r' || *p == '\n')) ++p;
		if (p >= lim) break;
		char* end = nullptr;
		long v = std::strtol(p, &end, 10);
		if (end == p) break;
		vals[idx++] = static_cast<int32_t>(v);
		p = end;
	}
	if (idx == 3) {
		out[0] = vals[0]; out[1] = vals[1]; out[2] = vals[2];
		return true;
	}
	return false;
}

static bool LoadArchetypeBalanceConfig() noexcept {
	const std::string path = castalia::GetModD2RLoaderDir() + "/config/castalia-archetypes.json";
	std::ifstream ifs(path);
	if (!ifs.is_open()) {
		LogLine("[CastaliaUnique] No external %s found; using built-in balance defaults.", path.c_str());
		return false;
	}
	std::string raw((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
	if (raw.empty()) return false;

	ArchetypeBalanceConfig c{};
	auto bG = ExtractJsonBlock(raw, "global");
	ParseJsonIntInBlock(bG, "player_scale_pct_per_extra", c.playerScalePctPerExtra);
	ParseJsonIntInBlock(bG, "minion_scale_pct", c.minionScalePct);
	ParseJsonIntInBlock(bG, "superunique_hp_pct", c.superUniqueHpPct);
	ParseJsonInt3InBlock(bG, "speed_cap", c.speedCap);
	ParseJsonInt3InBlock(bG, "mastery", c.mastery);
	ParseJsonInt3InBlock(bG, "elem_scale_pct", c.elemScalePct);
	ParseJsonInt3InBlock(bG, "ltng_scale_pct", c.ltngScalePct);
	ParseJsonInt3InBlock(bG, "pois_scale_pct", c.poisScalePct);

	auto bCin = ExtractJsonBlock(raw, "cinderborn");
	ParseJsonIntInBlock(bCin, "phys_res_delta", c.cinPhysRes);
	ParseJsonIntInBlock(bCin, "fire_res_delta", c.cinFireRes);

	auto bFro = ExtractJsonBlock(raw, "frostbound");
	ParseJsonIntInBlock(bFro, "phys_res_delta", c.froPhysRes);
	ParseJsonIntInBlock(bFro, "cold_res_delta", c.froColdRes);
	ParseJsonIntInBlock(bFro, "cold_length_frames", c.froColdLen);
	ParseJsonInt3InBlock(bFro, "frw", c.froFrw);
	ParseJsonInt3InBlock(bFro, "ias", c.froIas);

	auto bSto = ExtractJsonBlock(raw, "stormcaller");
	ParseJsonIntInBlock(bSto, "ltng_res_delta", c.stoLtngRes);
	ParseJsonInt3InBlock(bSto, "frw", c.stoFrw);
	ParseJsonInt3InBlock(bSto, "ias", c.stoIas);
	ParseJsonInt3InBlock(bSto, "def", c.stoDef);

	auto bBli = ExtractJsonBlock(raw, "plaguebearer");
	ParseJsonIntInBlock(bBli, "pois_res_delta", c.bliPoisRes);
	ParseJsonIntInBlock(bBli, "pois_length_frames", c.bliPoisLen);
	ParseJsonIntInBlock(bBli, "spawn_hp_pct", c.bliSpawnHpPct);

	auto bJug = ExtractJsonBlock(raw, "juggernaut");
	ParseJsonIntInBlock(bJug, "phys_res_delta", c.jugPhysRes);
	ParseJsonInt3InBlock(bJug, "def", c.jugDef);
	ParseJsonInt3InBlock(bJug, "ed", c.jugEd);
	ParseJsonInt3InBlock(bJug, "cb", c.jugCb);
	ParseJsonInt3InBlock(bJug, "fhr", c.jugFhr);
	ParseJsonInt3InBlock(bJug, "frw", c.jugFrw);

	auto bRav = ExtractJsonBlock(raw, "ravager");
	ParseJsonIntInBlock(bRav, "phys_res_delta", c.ravPhysRes);
	ParseJsonInt3InBlock(bRav, "frw", c.ravFrw);
	ParseJsonInt3InBlock(bRav, "ias", c.ravIas);
	ParseJsonInt3InBlock(bRav, "anim", c.ravAnim);
	ParseJsonInt3InBlock(bRav, "ed", c.ravEd);
	ParseJsonInt3InBlock(bRav, "ar", c.ravAr);
	ParseJsonInt3InBlock(bRav, "ow", c.ravOw);
	ParseJsonInt3InBlock(bRav, "def", c.ravDef);
	ParseJsonInt3InBlock(bRav, "fhr", c.ravFhr);
	ParseJsonInt3InBlock(bRav, "proc_chance", c.ravProc);

	auto bHex = ExtractJsonBlock(raw, "hexweaver");
	ParseJsonIntInBlock(bHex, "mag_res_delta", c.hexMagRes);
	ParseJsonIntInBlock(bHex, "phys_res_delta", c.hexPhysRes);
	ParseJsonInt3InBlock(bHex, "fcr", c.hexFcr);
	ParseJsonInt3InBlock(bHex, "mana_drain", c.hexManaDrain);
	ParseJsonInt3InBlock(bHex, "proc_chance", c.hexProc);

	auto bBld = ExtractJsonBlock(raw, "blooddrinker");
	ParseJsonInt3InBlock(bBld, "heal_pct", c.bldHealPct);
	ParseJsonInt3InBlock(bBld, "ed", c.bldEd);
	ParseJsonInt3InBlock(bBld, "ow", c.bldOw);
	ParseJsonInt3InBlock(bBld, "ar", c.bldAr);

	auto bSpb = ExtractJsonBlock(raw, "spellbreaker");
	ParseJsonIntInBlock(bSpb, "all_elem_res_delta", c.spbAllRes);
	ParseJsonIntInBlock(bSpb, "phys_res_delta", c.spbPhysRes);
	ParseJsonInt3InBlock(bSpb, "ed", c.spbEd);

	auto bBer = ExtractJsonBlock(raw, "berserker");
	ParseJsonIntInBlock(bBer, "enrage_hp_pct", c.berEnrageHpPct);
	ParseJsonIntInBlock(bBer, "calm_phys_res_delta", c.berCalmPhysRes);
	ParseJsonIntInBlock(bBer, "rage_phys_res_delta", c.berRagePhysRes);
	ParseJsonInt3InBlock(bBer, "calm_ed", c.berCalmEd);
	ParseJsonInt3InBlock(bBer, "rage_ed", c.berRageEd);
	ParseJsonInt3InBlock(bBer, "rage_frw", c.berRageFrw);
	ParseJsonInt3InBlock(bBer, "rage_ias", c.berRageIas);
	ParseJsonInt3InBlock(bBer, "rage_ar", c.berRageAr);

	auto bMrk = ExtractJsonBlock(raw, "marksman");
	ParseJsonIntInBlock(bMrk, "phys_res_delta", c.mrkPhysRes);
	ParseJsonInt3InBlock(bMrk, "ed", c.mrkEd);
	ParseJsonInt3InBlock(bMrk, "ias", c.mrkIas);
	ParseJsonInt3InBlock(bMrk, "fcr", c.mrkFcr);
	ParseJsonInt3InBlock(bMrk, "ar", c.mrkAr);
	ParseJsonInt3InBlock(bMrk, "def", c.mrkDef);

	{
		std::lock_guard<std::mutex> lk(gArchBalMutex);
		gArchBal = c;
	}
	LogLine("[CastaliaUnique] Loaded castalia-archetypes.json (pScale=+%d%%/p, minionScale=%d%%, jugED=%d/%d/%d)",
		c.playerScalePctPerExtra, c.minionScalePct, c.jugEd[0], c.jugEd[1], c.jugEd[2]);
	return true;
}

static ArchetypeBalanceConfig SnapshotArchBal() noexcept {
	std::lock_guard<std::mutex> lk(gArchBalMutex);
	return gArchBal;
}

struct PendingMinionLink {
	uint32_t             leaderUnitId;
	UniqueArchetypeState leaderState;
	uint32_t             dueTick;
};
static std::vector<PendingMinionLink> gPendingMinionLinks;

struct CastaliaUniqueSyncPacket {
	uint32_t unitId;
	uint32_t classId;
	int16_t  mlvl;
	uint8_t  archetype;
	uint8_t  diff;
	uint8_t  activePlayers;
	uint8_t  pad[3];
};
static_assert(sizeof(CastaliaUniqueSyncPacket) == 16);

struct CastaliaMonResSyncPacket {
	uint32_t unitId;
	uint32_t classId;
	int8_t   resSteps[6];
	uint8_t  enraged;
	uint8_t  flags; // bit0 = hasLiveSteps
};
static_assert(sizeof(CastaliaMonResSyncPacket) == 16);

struct LiveMonResEntry {
	uint32_t classId = 0;
	int8_t   resSteps[6] = { 0, 0, 0, 0, 0, 0 };
	uint8_t  enraged = 0;
	bool operator==(const LiveMonResEntry& o) const noexcept {
		return classId == o.classId && enraged == o.enraged &&
			std::memcmp(resSteps, o.resSteps, sizeof(resSteps)) == 0;
	}
};

struct D2RHoverData {
	uint8_t  isHovered;     // +0x00
	uint8_t  isItemTooltip; // +0x01
	uint8_t  pad[2];        // +0x02
	uint32_t unitType;      // +0x04 (1 == Monster)
	uint32_t unitId;        // +0x08
};
static_assert(sizeof(D2RHoverData) == 12);

static std::mutex gUniqueArchMutex;
static std::unordered_map<uint32_t, UniqueArchetypeState> gUniqueArchMap;
static std::unordered_map<uint32_t, uint8_t>              gEnragedBerserkers;
static std::unordered_map<uint32_t, LiveMonResEntry>      gLiveMonResMap;    // Joiner live HUD cache
static std::unordered_map<uint32_t, LiveMonResEntry>      gHostSyncedMonRes; // Host delta-sync cache
static std::unordered_map<uint32_t, uint8_t>              gAuditedHudUnits;  // 1-shot mismatch audit
static std::atomic<int32_t>   gActivePlayerCount{ 1 };
static std::atomic<uint8_t>   gCurrentGameDiff{ 0 };
static std::atomic<bool>      gGameDiffResolved{ false };
static std::atomic<uint32_t>  gUniqueLogCount{ 0 };

static std::mutex gFatigueBandMutex;
static std::unordered_map<uint32_t, uint8_t> gPlayerFatigueBand;

static uint8_t ComputeFatigueBand(int32_t stamPct, uint8_t prevBand, bool bloodlust) noexcept {
	if (bloodlust) return 0u;
	// 3% upward hysteresis so hovering near 50% / 25% / 10% never ping-pongs FRW/IAS/FCR.
	if (stamPct < 10) return 3u;
	if (prevBand >= 3u && stamPct < 13) return 3u;
	if (stamPct < 25) return 2u;
	if (prevBand >= 2u && stamPct < 28) return 2u;
	if (stamPct < 50) return 1u;
	if (prevBand >= 1u && stamPct < 53) return 1u;
	return 0u;
}

static uint8_t QueryPlayerFatigueBand(uint32_t guid) noexcept {
	if (guid == 0) return 0u;
	std::lock_guard<std::mutex> lk(gFatigueBandMutex);
	auto it = gPlayerFatigueBand.find(guid);
	return (it != gPlayerFatigueBand.end()) ? it->second : 0u;
}

static void ClearUniqueArchetypes() noexcept {
	{
		std::lock_guard<std::mutex> lk(gFatigueBandMutex);
		gPlayerFatigueBand.clear();
	}
	std::lock_guard<std::mutex> lk(gUniqueArchMutex);
	gUniqueArchMap.clear();
	gEnragedBerserkers.clear();
	gLiveMonResMap.clear();
	gHostSyncedMonRes.clear();
	gAuditedHudUnits.clear();
	gPendingMinionLinks.clear();
	gGameDiffResolved.store(false, std::memory_order_relaxed);
	gCurrentGameDiff.store(0, std::memory_order_relaxed);
}

static bool ReadHoverDataSafe(uintptr_t addr, D2RHoverData& out) noexcept {
	if (!addr) return false;
	__try {
		std::memcpy(&out, reinterpret_cast<const void*>(addr), sizeof(out));
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static bool LookupUniqueArchetype(uint32_t unitId, UniqueArchetypeState& out) noexcept {
	std::lock_guard<std::mutex> lk(gUniqueArchMutex);
	auto it = gUniqueArchMap.find(unitId);
	if (it == gUniqueArchMap.end()) return false;
	out = it->second;
	return true;
}

static void EraseUniqueArchetype(uint32_t unitId) noexcept {
	std::lock_guard<std::mutex> lk(gUniqueArchMutex);
	gUniqueArchMap.erase(unitId);
	gEnragedBerserkers.erase(unitId);
}

static uint8_t SafeReadGameDifficulty(const void* game, int32_t mlvl, uint8_t* outRaw = nullptr) noexcept {
	uint8_t raw = 255u;
	if (game != nullptr) {
		__try {
			raw = *(reinterpret_cast<const uint8_t*>(game) + 0x6D);
		} __except (EXCEPTION_EXECUTE_HANDLER) {
			raw = 255u;
		}
	}
	if (outRaw) *outRaw = raw;
	if (raw <= 2u) return raw;
	if (mlvl <= 42) return 0u;
	if (mlvl <= 68) return 1u;
	return 2u;
}

static int32_t ScaleForPlayers(int32_t baseVal, int32_t players, int32_t pctPerExtra = 8) noexcept {
	const int32_t p = std::clamp(players, 1, 8);
	if (p <= 1 || baseVal == 0 || pctPerExtra == 0) return baseVal;
	return (baseVal * (100 + pctPerExtra * (p - 1))) / 100;
}

static D2RL::Encounters::Result __cdecl OnCastaliaDecideHerald(
	const D2RL::PluginContext*, const D2RL::Encounters::HeraldRequest*, D2RL::Encounters::HeraldDecision*, void*
) noexcept {
	return D2RL::Encounters::Result::Unsupported;
}

static D2RL::Encounters::Result __cdecl OnCastaliaDecideBoss(
	const D2RL::PluginContext*, const D2RL::Encounters::BossRequest*, D2RL::Encounters::BossDecision*, void*
) noexcept {
	return D2RL::Encounters::Result::Unsupported;
}

static void BroadcastUniqueArchetypeToPeers(const D2RL::PluginContext* ctx, uint32_t unitId, const UniqueArchetypeState& st) noexcept;

static int gSuperUniqueIdOff = -1;

static int SafeReadSuperUniqueId(void* unit, uint32_t classId) noexcept {
	if (!unit) return -1;
	__try {
		const auto* monData = *reinterpret_cast<const uint8_t* const*>(reinterpret_cast<const uint8_t*>(unit) + 0x10);
		if (!monData) return -1;
		// MonsterData::MonsterTypeFlags (+0x1A): bit 0x02 = SuperUnique
		if ((monData[0x1A] & 0x02u) == 0u) return -1;
		if (gSuperUniqueIdOff >= 0) {
			const uint16_t idx = *reinterpret_cast<const uint16_t*>(monData + gSuperUniqueIdOff);
			if (idx < CastaliaUnique::kSuperUniqueTableCount &&
				CastaliaUnique::kSuperUniqueTable[idx].classId == static_cast<uint16_t>(classId)) {
				return static_cast<int>(idx);
			}
		}
		// Self-discover MonsterData::wUniqueNo offset (typically +0x26..+0x2E on D2R x64) by matching classId
		for (int off = 0x18; off <= 0x48; off += 2) {
			const uint16_t idx = *reinterpret_cast<const uint16_t*>(monData + off);
			if (idx < CastaliaUnique::kSuperUniqueTableCount &&
				CastaliaUnique::kSuperUniqueTable[idx].classId == static_cast<uint16_t>(classId) &&
				CastaliaUnique::kSuperUniqueTable[idx].a1 != CastaliaUnique::Archetype::None) {
				if (gSuperUniqueIdOff < 0) {
					gSuperUniqueIdOff = off;
					LogLine("[CastaliaUnique] Discovered MonsterData::wUniqueNo=+0x%x (suIdx=%u class=%u)",
						off, static_cast<unsigned>(idx), classId);
				}
				return static_cast<int>(idx);
			}
		}
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return -1;
	}
	return -1;
}

static int SafeInjectMonsterEnchant(void* unit, uint8_t modId) noexcept {
	if (!unit || modId == 0u) return -1;
	__try {
		auto* monData = *reinterpret_cast<uint8_t**>(reinterpret_cast<uint8_t*>(unit) + 0x10);
		if (!monData) return -1;
		// Locate Aura Enchanted (30 = 0x1E) inside MonsterData::anEnchants[9] (normally +0x1C),
		// then append modId (e.g. 7=Cursed, 29=Multishot) into the next empty slot.
		for (int off = 0x1B; off <= 0x26; ++off) {
			if (monData[off] == 30u) {
				for (int slot = off; slot < off + 9 && slot <= 0x29; ++slot) {
					if (monData[slot] == modId) return slot;
					if (monData[slot] == 0u) {
						monData[slot] = modId;
						return slot;
					}
				}
				return -2;
			}
		}
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return -3;
	}
	return -1;
}

static void RefreshUniqueArchetypeStats(
	const D2RL::PluginContext* ctx,
	void* unit,
	CastaliaUnique::Archetype arch
) noexcept {
	if (!ctx || !unit || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto refreshList = [&](std::initializer_list<uint32_t> sids) {
		for (uint32_t sid : sids) {
			gStatSvc->refreshUnitStat(ctx, static_cast<Unit*>(unit), sid);
		}
	};
	switch (arch) {
	case CastaliaUnique::Archetype::Cinderborn:
		refreshList({ 39, 48, 49, 329, 36 });
		break;
	case CastaliaUnique::Archetype::Frostbound:
		refreshList({ 43, 36, 54, 55, 56, 331, 67, 68 });
		break;
	case CastaliaUnique::Archetype::Stormcaller:
		refreshList({ 41, 67, 68, 50, 51, 330, 16 });
		break;
	case CastaliaUnique::Archetype::Plaguebearer:
		refreshList({ 45, 57, 58, 59, 332 });
		break;
	case CastaliaUnique::Archetype::Juggernaut:
		refreshList({ 36, 16, 25, 136, 99, 67 });
		break;
	case CastaliaUnique::Archetype::Ravager:
		refreshList({ 36, 67, 68, 69, 25, 119, 135, 16, 99 });
		break;
	case CastaliaUnique::Archetype::Hexweaver:
		refreshList({ 37, 357, 52, 53, 105, 62, 36 });
		break;
	case CastaliaUnique::Archetype::Blooddrinker:
		refreshList({ 25, 135, 119 });
		break;
	case CastaliaUnique::Archetype::Spellbreaker:
		refreshList({ 37, 39, 41, 43, 45, 35, 25, 36 });
		break;
	case CastaliaUnique::Archetype::Berserker:
		refreshList({ 25, 67, 68, 69, 119, 36 });
		break;
	case CastaliaUnique::Archetype::Marksman:
		refreshList({ 25, 68, 105, 119, 36, 16 });
		break;
	default:
		break;
	}
}

static CastaliaUnique::Archetype gRecentArchetypes[2] = {
	CastaliaUnique::Archetype::None, CastaliaUnique::Archetype::None
};

static CastaliaUnique::Archetype RollArchetypeAntiRepeat(uint32_t classId, uint32_t seed) noexcept {
	CastaliaUnique::Archetype arch = CastaliaUnique::RollArchetypeFromSeed(classId, seed);
	const uint16_t mask = (classId < CastaliaUnique::kClassArchetypePoolCount)
		? CastaliaUnique::kClassArchetypePool[classId]
		: CastaliaUnique::kDefaultArchetypeMask;
	// Count permitted archetypes; only apply anti-repeat when pool has >= 3 choices.
	int poolCount = 0;
	for (uint8_t bit = 0; bit < CastaliaUnique::kArchetypeCount; ++bit) {
		if ((mask & (1u << bit)) != 0u) ++poolCount;
	}
	std::lock_guard<std::mutex> lk(gUniqueArchMutex);
	if (poolCount >= 3 && (arch == gRecentArchetypes[0] || arch == gRecentArchetypes[1])) {
		const uint8_t startBit = static_cast<uint8_t>(arch) - 1u;
		for (uint8_t step = 1u; step < CastaliaUnique::kArchetypeCount; ++step) {
			const uint8_t b = (startBit + step) % CastaliaUnique::kArchetypeCount;
			if ((mask & (1u << b)) != 0u) {
				const auto cand = static_cast<CastaliaUnique::Archetype>(b + 1u);
				if (cand != gRecentArchetypes[0] && cand != gRecentArchetypes[1]) {
					arch = cand;
					break;
				}
			}
		}
	}
	gRecentArchetypes[1] = gRecentArchetypes[0];
	gRecentArchetypes[0] = arch;
	return arch;
}

static D2RL::Encounters::Result __cdecl OnCastaliaDecideAura(
	const D2RL::PluginContext* ctx,
	const D2RL::Encounters::AuraRequest* req,
	D2RL::Encounters::AuraDecision* dec,
	void* /*userData*/
) noexcept {
	if (!req || !dec) return D2RL::Encounters::Result::InvalidArgument;

	int32_t levelId = -1;
	if (gBase && req->unit) {
		auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		if (Room* r = unitRoom(reinterpret_cast<Unit*>(req->unit))) {
			levelId = static_cast<int32_t>(roomLevel(r));
		}
	}
	UniqueArchetypeState existing{};
	if (LookupUniqueArchetype(req->unitId, existing) && existing.archetype != CastaliaUnique::Archetype::None) {
		const bool isHex = (existing.archetype == CastaliaUnique::Archetype::Hexweaver ||
			existing.archetype2 == CastaliaUnique::Archetype::Hexweaver);
		if (isHex) {
			static constexpr int32_t kLrLevel[3] = { 1, 2, 4 };
			dec->auras[0].skillId = static_cast<int32_t>(CastaliaUnique::kMonHexweaverAuraSkillId);
			dec->auras[0].level   = kLrLevel[std::min<uint8_t>(existing.diff, 2u)];
		} else {
			dec->auras[0].skillId = -1;
			dec->auras[0].level   = 0;
		}
		dec->auras[1].skillId = -1;
		dec->auras[1].level   = 0;
		return D2RL::Encounters::Result::Success;
	}

	const uint8_t diff = CastaliaUnique::ResolveDifficulty(levelId, req->monsterLevel);
	gCurrentGameDiff.store(diff, std::memory_order_relaxed);
	gGameDiffResolved.store(true, std::memory_order_relaxed);
	const int16_t mlvl = static_cast<int16_t>(std::clamp(req->monsterLevel, 1, 110));
	const int suIdx = SafeReadSuperUniqueId(req->unit, req->classId);
	CastaliaUnique::Archetype arch  = CastaliaUnique::Archetype::None;
	CastaliaUnique::Archetype arch2 = CastaliaUnique::Archetype::None;
	if (suIdx >= 0 && static_cast<size_t>(suIdx) < CastaliaUnique::kSuperUniqueTableCount) {
		arch  = CastaliaUnique::kSuperUniqueTable[suIdx].a1;
		arch2 = CastaliaUnique::kSuperUniqueTable[suIdx].a2;
	} else {
		arch = RollArchetypeAntiRepeat(req->classId, req->seed);
	}

	// Suppress visible auras cleanly; for Hexweaver (either slot), attach MonHexweaverAura
	// (invisible caster ring, applies Lower Resist curse to players within 16 yards).
	const bool hasHex = (arch == CastaliaUnique::Archetype::Hexweaver || arch2 == CastaliaUnique::Archetype::Hexweaver);
	if (hasHex) {
		static constexpr int32_t kLrLevel[3] = { 1, 2, 4 };
		dec->auras[0].skillId = static_cast<int32_t>(CastaliaUnique::kMonHexweaverAuraSkillId);
		dec->auras[0].level   = kLrLevel[diff];
	} else {
		dec->auras[0].skillId = -1;
		dec->auras[0].level   = 0;
	}
	dec->auras[1].skillId = -1;
	dec->auras[1].level   = 0;
	const UniqueArchetypeState st{ arch, arch2, diff, mlvl, req->classId, 0u, gTickCount };
	const ArchetypeBalanceConfig bal = SnapshotArchBal();

	{
		std::lock_guard<std::mutex> lk(gUniqueArchMutex);
		gUniqueArchMap[req->unitId] = st;
		gPendingMinionLinks.push_back({ req->unitId, st, gTickCount + 2u });
	}

	const int32_t players = std::clamp(gActivePlayerCount.load(std::memory_order_relaxed), 1, 8);

	// Apply spawn-time / enchant stats for both archetype slots (SuperUniques stack both transparently).
	if (ctx && req->unit && gStatSvc && gStatSvc->setUnitStat && gStatSvc->readUnitStat) {
		const bool isSuperUnique = (suIdx >= 0 && static_cast<size_t>(suIdx) < CastaliaUnique::kSuperUniqueTableCount);
		const bool hasPlague = (arch == CastaliaUnique::Archetype::Plaguebearer || arch2 == CastaliaUnique::Archetype::Plaguebearer);
		const bool hasRav    = (arch == CastaliaUnique::Archetype::Ravager      || arch2 == CastaliaUnique::Archetype::Ravager);
		const bool hasMrk    = (arch == CastaliaUnique::Archetype::Marksman     || arch2 == CastaliaUnique::Archetype::Marksman);
		int32_t spawnHpPct = 100;
		if (isSuperUnique) {
			spawnHpPct = (spawnHpPct * std::clamp(bal.superUniqueHpPct, 50, 300)) / 100;
		}
		if (hasPlague) {
			// Poison Law (Venom's Tithe): reduced Max Life on spawn so HP bar starts cleanly full.
			spawnHpPct = (spawnHpPct * std::clamp(bal.bliSpawnHpPct, 40, 100)) / 100;
		}
		if (spawnHpPct != 100) {
			int32_t baseMaxHp = 0, baseHp = 0;
			if (gStatSvc->readUnitStat(ctx, req->unit, 7, 0, D2RL::Stats::ValueKind::Base, &baseMaxHp) == D2RL::Stats::Result::Success &&
				baseMaxHp > 256) {
				const int32_t newMaxHp = std::max<int32_t>(256, static_cast<int32_t>((static_cast<int64_t>(baseMaxHp) * spawnHpPct) / 100));
				gStatSvc->setUnitStat(ctx, req->unit, 7, 0, newMaxHp);
				if (gStatSvc->readUnitStat(ctx, req->unit, 6, 0, D2RL::Stats::ValueKind::Base, &baseHp) == D2RL::Stats::Result::Success) {
					const int32_t newHp = (spawnHpPct > 100) ? newMaxHp : std::min(baseHp, newMaxHp);
					gStatSvc->setUnitStat(ctx, req->unit, 6, 0, newHp);
				}
			}
		}
		if (hasRav) {
			const int slotOff = SafeInjectMonsterEnchant(req->unit, 7u); // monumod 7 = Cursed (Amp Damage on hit)
			LogLine("[CastaliaUnique] Ravager unit=%u cursed inject slotOff=0x%x", req->unitId, slotOff);
		}
		if (hasMrk) {
			const int slotOff = SafeInjectMonsterEnchant(req->unit, 29u); // monumod 29 = Multishot
			LogLine("[CastaliaUnique] Marksman unit=%u multishot inject slotOff=0x%x", req->unitId, slotOff);
		}
	}

	RefreshUniqueArchetypeStats(ctx, req->unit, arch);
	if (arch2 != CastaliaUnique::Archetype::None) {
		RefreshUniqueArchetypeStats(ctx, req->unit, arch2);
	}

	BroadcastUniqueArchetypeToPeers(ctx, req->unitId, st);

	if (gUniqueLogCount.fetch_add(1, std::memory_order_relaxed) < 80) {
		if (arch2 != CastaliaUnique::Archetype::None) {
			LogLine("[CastaliaUnique] SuperUnique[%d] unit=%u class=%u lvl=%d mlvl=%d diff=%u -> %s + %s (P%d)",
				suIdx, req->unitId, req->classId, levelId, static_cast<int>(mlvl),
				static_cast<unsigned>(diff),
				CastaliaUnique::ArchetypeName(arch), CastaliaUnique::ArchetypeName(arch2), players);
		} else {
			LogLine("[CastaliaUnique] unit=%u class=%u lvl=%d mlvl=%d diff=%u seed=0x%08x -> %s (P%d)",
				req->unitId, req->classId, levelId, static_cast<int>(mlvl),
				static_cast<unsigned>(diff),
				req->seed, CastaliaUnique::ArchetypeName(arch), players);
		}
	}
	return D2RL::Encounters::Result::Success;
}

static bool SafeCheckIsMinionUnit(const Unit* u, uint32_t& outUnitId, uint32_t& outClassId) noexcept {
	if (!u) return false;
	__try {
		const auto* p = reinterpret_cast<const uint32_t*>(u);
		if (p[0] != 1u) return false; // Must be Monster
		outClassId = p[1];
		outUnitId  = p[2];
		const auto* monData = *reinterpret_cast<const uint8_t* const*>(reinterpret_cast<const uint8_t*>(u) + 0x10);
		if (!monData) return false;
		// MonsterData::MonsterTypeFlags (+0x1A): bit 0x10 = Minion, bit 0x08 = Unique
		const uint8_t flags = monData[0x1A];
		return ((flags & 0x10u) != 0) && ((flags & 0x08u) == 0);
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static void LinkPendingUniqueMinions(Game* game) noexcept {
	if (!game || !gBase) return;
	std::vector<PendingMinionLink> ready;
	{
		std::lock_guard<std::mutex> lk(gUniqueArchMutex);
		if (gPendingMinionLinks.empty()) return;
		for (size_t i = 0; i < gPendingMinionLinks.size(); ) {
			if (gTickCount >= gPendingMinionLinks[i].dueTick) {
				ready.push_back(gPendingMinionLinks[i]);
				gPendingMinionLinks.erase(gPendingMinionLinks.begin() + static_cast<ptrdiff_t>(i));
			} else {
				++i;
			}
		}
	}
	if (ready.empty()) return;

	auto findUnit  = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);

	// Resolve each ready leader's exact Room* first so simultaneous multi-Unique spawns in the
	// same zone match minions by (1) same room + same classId, (2) same room, (3) near room + same classId, (4) near room.
	struct ResolvedLeader {
		PendingMinionLink link;
		Room*             room;
		std::vector<Room*> nearRooms;
	};
	std::vector<ResolvedLeader> leaders;
	leaders.reserve(ready.size());
	std::vector<Room*> allCandidateRooms;

	for (const auto& item : ready) {
		Unit* leader = findUnit(game, 1u, item.leaderUnitId);
		if (!leader) continue;
		// Re-materialize leader archetype stats after spawn finalization
		RefreshUniqueArchetypeStats(gCtx, leader, item.leaderState.archetype);
		if (item.leaderState.archetype2 != CastaliaUnique::Archetype::None) {
			RefreshUniqueArchetypeStats(gCtx, leader, item.leaderState.archetype2);
		}
		if (gStatSvc && gStatSvc->readUnitStat && item.leaderState.archetype == CastaliaUnique::Archetype::Frostbound) {
			int32_t cMin = 0, cMax = 0, cLen = 0, cRes = 0, pRes = 0;
			gStatSvc->readUnitStat(gCtx, leader, 54, 0, D2RL::Stats::ValueKind::Effective, &cMin);
			gStatSvc->readUnitStat(gCtx, leader, 55, 0, D2RL::Stats::ValueKind::Effective, &cMax);
			gStatSvc->readUnitStat(gCtx, leader, 56, 0, D2RL::Stats::ValueKind::Effective, &cLen);
			gStatSvc->readUnitStat(gCtx, leader, 43, 0, D2RL::Stats::ValueKind::Effective, &cRes);
			gStatSvc->readUnitStat(gCtx, leader, 36, 0, D2RL::Stats::ValueKind::Effective, &pRes);
			LogLine("[CastaliaUnique] Frostbound verify unit=%u coldDmg=%d-%d coldLen=%d coldRes=%d physRes=%d",
				item.leaderUnitId, cMin, cMax, cLen, cRes, pRes);
		}
		Room* centerRoom = unitRoom(leader);
		if (!centerRoom) continue;
		DiscoverRoomsNearLayout(centerRoom, roomLevel);

		ResolvedLeader rl{ item, centerRoom, {} };
		rl.nearRooms.push_back(centerRoom);
		if (std::find(allCandidateRooms.begin(), allCandidateRooms.end(), centerRoom) == allCandidateRooms.end()) {
			allCandidateRooms.push_back(centerRoom);
		}
		if (gNearPtrOff >= 0 && gNearCntOff >= 0) {
			uintptr_t arr = 0;
			uint32_t cnt = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(centerRoom) + gNearPtrOff, &arr) &&
				SafeReadU32(reinterpret_cast<const uint8_t*>(centerRoom) + gNearCntOff, &cnt) &&
				arr > 0x10000 && cnt > 0 && cnt <= 32) {
				for (uint32_t ri = 0; ri < cnt; ++ri) {
					uintptr_t rp = 0;
					if (SafeReadPtr(reinterpret_cast<const uint8_t*>(arr) + ri * sizeof(uintptr_t), &rp) && rp > 0x10000) {
						Room* r = reinterpret_cast<Room*>(rp);
						if (std::find(rl.nearRooms.begin(), rl.nearRooms.end(), r) == rl.nearRooms.end()) {
							rl.nearRooms.push_back(r);
						}
						if (std::find(allCandidateRooms.begin(), allCandidateRooms.end(), r) == allCandidateRooms.end()) {
							allCandidateRooms.push_back(r);
						}
					}
				}
			}
		}
		leaders.push_back(std::move(rl));
	}
	if (leaders.empty()) return;

	for (Room* r : allCandidateRooms) {
		uintptr_t cur = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(r) + kRoomUnitFirstOff, &cur)) continue;
		int guard = 0;
		while (cur > 0x10000 && ++guard < 256) {
			Unit* u = reinterpret_cast<Unit*>(cur);
			uint32_t mid = 0, mcid = 0;
			if (SafeCheckIsMinionUnit(u, mid, mcid) && mid != 0) {
				// Pick best-scoring leader for this minion (score: 4=sameRoom+sameClass, 3=sameRoom, 2=nearRoom+sameClass, 1=nearRoom)
				const ResolvedLeader* best = nullptr;
				int bestScore = 0;
				for (const auto& rl : leaders) {
					const bool sameRoom = (rl.room == r);
					const bool nearRoom = sameRoom || (std::find(rl.nearRooms.begin(), rl.nearRooms.end(), r) != rl.nearRooms.end());
					if (!nearRoom) continue;
					const bool sameClass = (rl.link.leaderState.classId == mcid);
					const int score = (sameRoom ? 3 : 1) + (sameClass ? 1 : 0);
					if (score > bestScore) {
						bestScore = score;
						best = &rl;
					}
				}
				if (best) {
					bool inserted = false;
					UniqueArchetypeState mst{
						best->link.leaderState.archetype,
						best->link.leaderState.archetype2,
						best->link.leaderState.diff,
						best->link.leaderState.mlvl,
						mcid,
						1u, // isMinion
						gTickCount
					};
					{
						std::lock_guard<std::mutex> lk(gUniqueArchMutex);
						if (gUniqueArchMap.find(mid) == gUniqueArchMap.end()) {
							gUniqueArchMap[mid] = mst;
							inserted = true;
						}
					}
					if (inserted) {
						if (mst.archetype == CastaliaUnique::Archetype::Ravager ||
							mst.archetype2 == CastaliaUnique::Archetype::Ravager) {
							SafeInjectMonsterEnchant(u, 7u); // monumod 7 = Cursed (Amp Damage on hit)
						}
						RefreshUniqueArchetypeStats(gCtx, u, mst.archetype);
						if (mst.archetype2 != CastaliaUnique::Archetype::None) {
							RefreshUniqueArchetypeStats(gCtx, u, mst.archetype2);
						}
						BroadcastUniqueArchetypeToPeers(gCtx, mid, mst);
					}
				}
			}
			uintptr_t nxt = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt) || nxt == cur) break;
			cur = nxt;
		}
	}
}

static std::string BuildUniqueSublinePanelJson() {
	struct SlotDef { const char* name; const char* color; const char* fontFace; };
	static constexpr SlotDef kSlots[] = {
		{ "G0", "$FontColorWhite",      nullptr },
		{ "G1", "$FontColorWhite",      nullptr },
		{ "G2", "$FontColorWhite",      nullptr },
		{ "G3", "$FontColorWhite",      nullptr },
		{ "G4", "$FontColorWhite",      nullptr },
		{ "S0", "$FontColorWhite",      "Formal" },
		{ "S1", "$FontColorWhite",      "Formal" },
		{ "S2", "$FontColorWhite",      "Formal" },
		{ "S3", "$FontColorWhite",      "Formal" },
		{ "C0", "$FontColorWhite",      nullptr },
		{ "C1", "$FontColorWhite",      nullptr },
		{ "C2", "$FontColorWhite",      nullptr },
		{ "C3", "$FontColorWhite",      nullptr },
		{ "C4", "$FontColorWhite",      nullptr },
		{ "E0", "{ \"r\": 200, \"g\": 216, \"b\": 232, \"a\": 255 }", nullptr }, // Phys (Diamond Silver-White)
		{ "E1", "$FontColorLightPurple", nullptr }, // Mag (Amethyst Purple)
		{ "E2", "$FontColorRed",        nullptr }, // Fire
		{ "E3", "$FontColorYellow",     nullptr }, // Ltng
		{ "E4", "$FontColorBlue",       nullptr }, // Cold
		{ "E5", "$FontColorGreen",      nullptr }, // Pois
		{ "R0", "$FontColorRed",        nullptr }, // [Enraged]
		{ "P0", "$FontColorWhite",      nullptr }, // '+' between dual archetypes
		{ "A1",  "$FontColorRed",                             nullptr }, // Cinderborn
		{ "A2",  "$FontColorBlue",                            nullptr }, // Frostbound
		{ "A3",  "$FontColorYellow",                          nullptr }, // Stormcaller
		{ "A4",  "$FontColorGreen",                           nullptr }, // Plaguebearer
		{ "A5",  "{ \"r\": 200, \"g\": 216, \"b\": 232, \"a\": 255 }", nullptr }, // Juggernaut (Diamond Silver-White)
		{ "A6",  "$FontColorOrange",                          nullptr }, // Ravager
		{ "A7",  "$FontColorLightPurple",                     nullptr }, // Hexweaver
		{ "A8",  "{ \"r\": 232, \"g\": 80, \"b\": 138, \"a\": 255 }", nullptr }, // Blooddrinker
		{ "A9",  "$FontColorLightTeal",                       nullptr }, // Spellbreaker
		{ "A10", "$FontColorLightRed",                        nullptr }, // Berserker
		{ "A11", "{ \"r\": 148, \"g\": 200, \"b\": 88, \"a\": 255 }", nullptr }, // Marksman
	};
	std::string j = R"json({
	"type": "Panel", "name": "castalia/UniqueSublinePanel",
	"fields": {
		"priority": -90,
		"anchor": { "x": 0.5, "y": 0.0 },
		"rect": { "x": -750, "y": 148, "width": 1500, "height": 54 },
		"focusOnShow": false,
		"canStealFocus": false,
		"eatAllInput": false
	},
	"children": [
)json";
	for (size_t i = 0; i < sizeof(kSlots) / sizeof(kSlots[0]); ++i) {
		if (i > 0) j += ",\n";
		j += "\t\t{\n\t\t\t\"type\": \"TextBoxWidget\", \"name\": \"";
		j += kSlots[i].name;
		j += "\",\n\t\t\t\"fields\": {\n\t\t\t\t\"rect\": { \"x\": 0, \"y\": 0, \"width\": 100, \"height\": 54 },\n\t\t\t\t\"text\": \"\",\n\t\t\t\t\"fitToText\": true,\n\t\t\t\t\"style\": {\n\t\t\t\t\t\"fontColor\": ";
		if (kSlots[i].color[0] == '{') {
			j += kSlots[i].color;
		} else {
			j += "\"";
			j += kSlots[i].color;
			j += "\"";
		}
		j += ",\n\t\t\t\t\t\"pointSize\": \"$MediumFontSize\",\n";
		if (kSlots[i].fontFace) {
			j += "\t\t\t\t\t\"fontFace\": \"";
			j += kSlots[i].fontFace;
			j += "\",\n";
		}
		j += "\t\t\t\t\t\"alignment\": { \"h\": \"left\", \"v\": \"top\" },\n\t\t\t\t\t\"dropShadow\": \"$DefaultDropShadow\"\n\t\t\t\t}\n\t\t\t}\n\t\t}";
	}
	j += "\n\t]\n}";
	return j;
}

static int32_t EstimateExocetWidth(const std::string& s) noexcept {
	int32_t w = 0;
	for (unsigned char ch : s) {
		if (ch == ' ') w += 12;
		else if (ch == '|' || ch == 'I' || ch == 'i' || ch == 'l' || ch == ':' || ch == ',' || ch == '.') w += 12;
		else if (ch == '+' || ch == '[' || ch == ']') w += 18;
		else if (ch == 'W' || ch == 'M' || ch == 'm' || ch == 'w') w += 28;
		else if (ch >= 'A' && ch <= 'Z') w += 23;
		else w += 19;
	}
	return std::max(14, w + 8);
}

static bool SafeReadUnitClassId(const Unit* u, uint32_t& outClassId) noexcept {
	if (!u) return false;
	__try {
		const auto* p = reinterpret_cast<const uint32_t*>(u);
		if (p[0] != 1u) return false;
		outClassId = p[1];
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static int32_t LookupTokenWidth(const std::string& s) noexcept {
	auto it = gMeasuredTokenWidths.find(s);
	if (it != gMeasuredTokenWidths.end() && it->second > 0) {
		return it->second;
	}
	return EstimateExocetWidth(s);
}

static bool StepSublineTokenCalibration(const D2RL::PluginContext* ctx) noexcept {
	if (gSublineCalibStage >= 3) return true;
	if (!ctx || !gPanelSvc || !gWidgetSvc || gSublinePanel == 0) return false;
	if (!gPanelSvc->openPanel || !gPanelSvc->closePanel ||
		!gWidgetSvc->findPanel || !gWidgetSvc->findWidget ||
		!gWidgetSvc->setText || !gWidgetSvc->getWidgetRect || !gWidgetSvc->setWidgetVisible) {
		gSublineCalibStage = 3;
		return true;
	}

	// Batch 0 (17 Exocet + 1 Formal '|'): fits in our 19 widget slots in one hidden frame
	struct CalibItem { const char* slot; const char* text; };
	static constexpr CalibItem kBatch0[] = {
		{ "G0", "Cinderborn" },   { "G1", "Frostbound" },  { "G2", "Stormcaller" }, { "G3", "Plaguebearer" },
		{ "C0", "Juggernaut" },   { "C1", "Ravager" },     { "C2", "Hexweaver" },   { "C3", "Blooddrinker" },
		{ "C4", "Spellbreaker" }, { "E0", "Berserker" },   { "E1", "[Enraged]" },   { "E2", "Demon" },
		{ "E3", "Undead" },       { "E4", "Weak:" },       { "E5", "Res:" },        { "R0", "," },
		{ "S0", "|" },
	};
	// Batch 1 (all 18 element labels [base, ++, --] + Marksman + minion + Immune: + '+')
	static constexpr CalibItem kBatch1[] = {
		{ "G0", "Phys" },   { "G1", "Phys++" }, { "G2", "Mag" },    { "G3", "Mag++" },
		{ "C0", "Fire" },   { "C1", "Fire++" }, { "C2", "Ltng" },   { "C3", "Ltng++" },
		{ "C4", "Cold" },   { "E0", "Cold++" }, { "E1", "Pois" },   { "E2", "Pois++" },
		{ "E3", "Marksman" }, { "E4", "minion" }, { "E5", "Immune:" }, { "R0", "+" },
		{ "A1", "Phys--" }, { "A2", "Mag--" },  { "A3", "Fire--" }, { "A4", "Ltng--" },
		{ "A5", "Cold--" }, { "A6", "Pois--" },
	};
	static const char* kAllSlots[] = {
		"G0","G1","G2","G3","G4","S0","S1","S2","S3","C0","C1","C2","C3","C4",
		"E0","E1","E2","E3","E4","E5","R0","P0",
		"A1","A2","A3","A4","A5","A6","A7","A8","A9","A10","A11"
	};

	if (gSublineCalibStage == 0) {
		gPanelSvc->openPanel(ctx, gSublinePanel);
		D2RL::Widgets::WidgetHandle panelH = D2RL::Widgets::InvalidHandle;
		if (gWidgetSvc->findPanel(ctx, "castalia/UniqueSublinePanel", &panelH) != D2RL::Widgets::Result::Success ||
			panelH == D2RL::Widgets::InvalidHandle) {
			return false;
		}
		for (const char* sname : kAllSlots) {
			D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
			if (gWidgetSvc->findWidget(ctx, panelH, sname, &wh) == D2RL::Widgets::Result::Success && wh != D2RL::Widgets::InvalidHandle) {
				gWidgetSvc->setWidgetVisible(ctx, wh, false);
				if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
			}
		}
		// Keep widgets on-screen (y=0) during 2-frame town calibration so D2R does not cull fitToText!
		for (const auto& it : kBatch0) {
			D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
			if (gWidgetSvc->findWidget(ctx, panelH, it.slot, &wh) == D2RL::Widgets::Result::Success && wh != D2RL::Widgets::InvalidHandle) {
				gWidgetSvc->setText(ctx, wh, it.text);
				gWidgetSvc->setWidgetVisible(ctx, wh, true);
				if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
			}
		}
		if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
		gSublineCalibStage = 1;
		return false;
	}

	D2RL::Widgets::WidgetHandle panelH = D2RL::Widgets::InvalidHandle;
	if (gWidgetSvc->findPanel(ctx, "castalia/UniqueSublinePanel", &panelH) != D2RL::Widgets::Result::Success ||
		panelH == D2RL::Widgets::InvalidHandle) {
		return false;
	}

	if (gSublineCalibStage == 1) {
		// Wait until D2R has actually run fitToText on G0 ("Cinderborn" != initial 100px)
		D2RL::Widgets::WidgetHandle probeH = D2RL::Widgets::InvalidHandle;
		int32_t probeW = 100;
		if (gWidgetSvc->findWidget(ctx, panelH, "G0", &probeH) == D2RL::Widgets::Result::Success && probeH != D2RL::Widgets::InvalidHandle) {
			D2RL::Widgets::Rect pr{};
			if (gWidgetSvc->getWidgetRect(ctx, probeH, &pr) == D2RL::Widgets::Result::Success) probeW = pr.width;
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, probeH);
		}
		if (probeW == 100) {
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
			return false;
		}
		for (const auto& it : kBatch0) {
			D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
			if (gWidgetSvc->findWidget(ctx, panelH, it.slot, &wh) == D2RL::Widgets::Result::Success && wh != D2RL::Widgets::InvalidHandle) {
				D2RL::Widgets::Rect r{};
				if (gWidgetSvc->getWidgetRect(ctx, wh, &r) == D2RL::Widgets::Result::Success && r.width > 0 && r.width < 1200) {
					gMeasuredTokenWidths[it.text] = r.width;
				}
				gWidgetSvc->setWidgetVisible(ctx, wh, false);
				if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
			}
		}
		for (const auto& it : kBatch1) {
			D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
			if (gWidgetSvc->findWidget(ctx, panelH, it.slot, &wh) == D2RL::Widgets::Result::Success && wh != D2RL::Widgets::InvalidHandle) {
				gWidgetSvc->setText(ctx, wh, it.text);
				gWidgetSvc->setWidgetVisible(ctx, wh, true);
				if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
			}
		}
		if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
		gSublineCalibStage = 2;
		return false;
	}

	if (gSublineCalibStage == 2) {
		// Wait until D2R has actually run fitToText on G0 ("Phys" != "Cinderborn" width)
		const int32_t prevG0 = LookupTokenWidth("Cinderborn");
		D2RL::Widgets::WidgetHandle probeH = D2RL::Widgets::InvalidHandle;
		int32_t probeW = prevG0;
		if (gWidgetSvc->findWidget(ctx, panelH, "G0", &probeH) == D2RL::Widgets::Result::Success && probeH != D2RL::Widgets::InvalidHandle) {
			D2RL::Widgets::Rect pr{};
			if (gWidgetSvc->getWidgetRect(ctx, probeH, &pr) == D2RL::Widgets::Result::Success) probeW = pr.width;
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, probeH);
		}
		if (probeW == prevG0) {
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
			return false;
		}
		for (const auto& it : kBatch1) {
			D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
			if (gWidgetSvc->findWidget(ctx, panelH, it.slot, &wh) == D2RL::Widgets::Result::Success && wh != D2RL::Widgets::InvalidHandle) {
				D2RL::Widgets::Rect r{};
				if (gWidgetSvc->getWidgetRect(ctx, wh, &r) == D2RL::Widgets::Result::Success && r.width > 0 && r.width < 1200) {
					gMeasuredTokenWidths[it.text] = r.width;
				}
				gWidgetSvc->setWidgetVisible(ctx, wh, false);
				if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
			}
		}
		if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
		gPanelSvc->closePanel(ctx, gSublinePanel);
		gSublinePanelOpen = false;
		gSublineCalibStage = 3;
		LogLine("[CastaliaUnique] Pre-measured %zu exact D2R token widths (Demon=%d Undead=%d |= %d ,=%d Res:=%d Weak:=%d Phys=%d Fire++=%d Pois++=%d Cinderborn=%d)",
			gMeasuredTokenWidths.size(),
			LookupTokenWidth("Demon"), LookupTokenWidth("Undead"), LookupTokenWidth("|"), LookupTokenWidth(","),
			LookupTokenWidth("Res:"), LookupTokenWidth("Weak:"), LookupTokenWidth("Phys"),
			LookupTokenWidth("Fire++"), LookupTokenWidth("Pois++"), LookupTokenWidth("Cinderborn"));
		return true;
	}
	if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
	return true;
}

static uint8_t ResolveMonsterDiff(const D2RL::PluginContext* ctx, void* monUnit) noexcept {
	if (gGameDiffResolved.load(std::memory_order_relaxed)) {
		return std::min<uint8_t>(gCurrentGameDiff.load(std::memory_order_relaxed), 2u);
	}
	int32_t mlvl = 0;
	if (ctx && monUnit && gStatSvc && gStatSvc->readUnitStat) {
		gStatSvc->readUnitStat(ctx, static_cast<Unit*>(monUnit), 12, 0, D2RL::Stats::ValueKind::Base, &mlvl);
	}
	int32_t lvlId = 0;
	if (monUnit && gBase) {
		auto unitRoom = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		if (Room* r = unitRoom(reinterpret_cast<Unit*>(monUnit))) {
			lvlId = roomLevel(r);
		}
	}
	uint8_t d = 0;
	if (lvlId > 0 && mlvl > 0) {
		d = CastaliaUnique::ResolveDifficulty(lvlId, mlvl);
		gCurrentGameDiff.store(d, std::memory_order_relaxed);
		gGameDiffResolved.store(true, std::memory_order_relaxed);
		return d;
	}
	return SafeReadGameDifficulty(gLastGame, mlvl);
}

static void ComputeExpectedResSteps(const UniqueArchetypeState& st, bool enraged, int outSteps[6]) noexcept {
	CastaliaUnique::MonsterHudMeta meta{};
	if (st.classId < CastaliaUnique::kClassArchetypePoolCount) {
		meta = CastaliaUnique::kMonsterHudMeta[st.classId];
	}
	const ArchetypeBalanceConfig bal = SnapshotArchBal();
	auto toStep = [](int32_t d) noexcept -> int {
		return (d >= 0) ? ((d + 17) / 35) : -((-d + 17) / 35);
	};
	// Minions tone down major (+2 / +3) positive resistance tiers by 1 step (+3->+2, +2->+1)
	// across Cinderborn (Fire), Frostbound (Cold), Stormcaller (Ltng), Plaguebearer (Pois),
	// Juggernaut (Phys), Hexweaver (Mag), and Spellbreaker (All Elem), while leaving +1 resists
	// (Ravager/Berserker/Frostbound Phys) and all -1 weakness busts intact.
	auto mStep = [&](int32_t d) noexcept -> int {
		const int s = toStep(d);
		if (st.isMinion != 0 && s >= 2) return s - 1;
		return s;
	};
	for (int i = 0; i < 6; ++i) outSteps[i] = meta.resSteps[i];
	auto applyResSteps = [&](CastaliaUnique::Archetype a) {
		switch (a) {
		case CastaliaUnique::Archetype::Cinderborn:
			outSteps[2] += mStep(bal.cinFireRes);
			outSteps[0] += toStep(bal.cinPhysRes);
			break;
		case CastaliaUnique::Archetype::Frostbound:
			outSteps[4] += mStep(bal.froColdRes);
			outSteps[0] += toStep(bal.froPhysRes);
			break;
		case CastaliaUnique::Archetype::Stormcaller:
			outSteps[3] += mStep(bal.stoLtngRes);
			break;
		case CastaliaUnique::Archetype::Plaguebearer:
			outSteps[5] += mStep(bal.bliPoisRes);
			break;
		case CastaliaUnique::Archetype::Juggernaut:
			outSteps[0] += mStep(bal.jugPhysRes);
			break;
		case CastaliaUnique::Archetype::Ravager:
			outSteps[0] += toStep(bal.ravPhysRes);
			break;
		case CastaliaUnique::Archetype::Hexweaver:
			outSteps[1] += mStep(bal.hexMagRes);
			outSteps[0] += toStep(bal.hexPhysRes);
			break;
		case CastaliaUnique::Archetype::Spellbreaker:
			for (int i = 1; i < 6; ++i) outSteps[i] += mStep(bal.spbAllRes);
			outSteps[0] += toStep(bal.spbPhysRes);
			break;
		case CastaliaUnique::Archetype::Berserker:
			if (!enraged) outSteps[0] += toStep(bal.berCalmPhysRes);
			break;
		case CastaliaUnique::Archetype::Marksman:
			outSteps[0] += toStep(bal.mrkPhysRes);
			break;
		default: break;
		}
	};
	applyResSteps(st.archetype);
	if (st.archetype2 != CastaliaUnique::Archetype::None && st.archetype2 != st.archetype) {
		applyResSteps(st.archetype2);
	}
	if (enraged && (st.archetype == CastaliaUnique::Archetype::Berserker ||
		st.archetype2 == CastaliaUnique::Archetype::Berserker)) {
		outSteps[0] += toStep(bal.berRagePhysRes);
	}
	if ((meta.flags & 4u) != 0) {
		outSteps[0] = 0;
	}
	// Cap Physical weakness at -1 tier (-35% delta) so dual-archetype busts (e.g. Cinderborn + Berserker Rage)
	// never drop a monster to Weak: Phys-- (-70%). Elemental/Magic/Poison retain full [-2..+2].
	outSteps[0] = std::clamp(outSteps[0], -1, 2);
	for (int i = 1; i < 6; ++i) outSteps[i] = std::clamp(outSteps[i], -2, 2);
}

static bool ComputeLiveStepsFromUnit(
	const D2RL::PluginContext* ctx,
	void* monUnit,
	uint32_t classId,
	uint8_t diff,
	int outSteps[6],
	int outRaw[6]
) noexcept {
	if (!ctx || !monUnit || !gStatSvc || !gStatSvc->readUnitStat) return false;
	static constexpr uint16_t kResStatIds[6] = { 36, 37, 39, 41, 43, 45 };
	const int32_t diffBase = 5 + 10 * static_cast<int32_t>(std::min<uint8_t>(diff, 2u));
	const bool isPhysImmune = (classId < CastaliaUnique::kClassArchetypePoolCount) &&
		((CastaliaUnique::kMonsterHudMeta[classId].flags & 4u) != 0);
	for (int i = 0; i < 6; ++i) {
		int32_t v = diffBase;
		if (gStatSvc->readUnitStat(ctx, static_cast<Unit*>(monUnit), kResStatIds[i], 0, D2RL::Stats::ValueKind::Effective, &v) != D2RL::Stats::Result::Success) {
			return false;
		}
		outRaw[i] = v;
		if (i == 0 && (isPhysImmune || v >= 100)) {
			outSteps[0] = 0;
		} else {
			const int32_t delta = v - diffBase;
			const int32_t s = (delta >= 0) ? ((delta + 17) / 35) : ((delta - 17) / 35);
			outSteps[i] = std::clamp(s, -2, 2);
		}
	}
	return true;
}

static void RenderUniqueSublineWidgets(
	const D2RL::PluginContext* ctx,
	D2RL::Widgets::WidgetHandle panelH,
	const UniqueArchetypeState& st,
	bool enraged,
	const int* liveStepsOverride
) noexcept {
	if (!ctx || !gWidgetSvc || !gWidgetSvc->findWidget || !gWidgetSvc->setText ||
		!gWidgetSvc->setWidgetRect || !gWidgetSvc->setWidgetVisible) return;

	static const char* kAllSlots[] = {
		"G0","G1","G2","G3","G4","S0","S1","S2","S3","C0","C1","C2","C3","C4",
		"E0","E1","E2","E3","E4","E5","R0","P0",
		"A1","A2","A3","A4","A5","A6","A7","A8","A9","A10","A11"
	};
	static const char* kElemName[6] = { "Phys", "Mag", "Fire", "Ltng", "Cold", "Pois" };
	static const char* kElemSlot[6] = { "E0", "E1", "E2", "E3", "E4", "E5" };

	struct Seg { const char* slot; std::string text; int32_t w; int32_t padBefore; };
	std::vector<Seg> segs;
	int gIdx = 0, sIdx = 0, cIdx = 0;
	auto addGold = [&](const std::string& t, int32_t padBefore = 0) {
		static const char* kG[5] = { "G0", "G1", "G2", "G3", "G4" };
		if (gIdx < 5) segs.push_back({ kG[gIdx++], t, LookupTokenWidth(t), padBefore });
	};
	auto addSep = [&]() {
		static const char* kS[4] = { "S0", "S1", "S2", "S3" };
		if (sIdx < 4) segs.push_back({ kS[sIdx++], "|", LookupTokenWidth("|"), 12 });
	};
	auto addComma = [&]() {
		static const char* kC[5] = { "C0", "C1", "C2", "C3", "C4" };
		if (cIdx < 5) segs.push_back({ kC[cIdx++], ",", LookupTokenWidth(","), 0 });
	};

	const bool hasArch = (st.archetype != CastaliaUnique::Archetype::None);
	if (hasArch) {
		static const char* kArchSlot[12] = {
			"G0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11"
		};
		auto firstArch  = st.archetype;
		auto secondArch = st.archetype2;
		if (secondArch != CastaliaUnique::Archetype::None && secondArch != firstArch &&
			static_cast<uint8_t>(firstArch) > static_cast<uint8_t>(secondArch)) {
			std::swap(firstArch, secondArch);
		}
		const uint8_t aIdx = static_cast<uint8_t>(firstArch);
		const char* aSlot = (aIdx >= 1u && aIdx <= 11u) ? kArchSlot[aIdx] : "G0";
		const std::string aName = CastaliaUnique::ArchetypeName(firstArch);
		segs.push_back({ aSlot, aName, LookupTokenWidth(aName), 0 });
		if (secondArch != CastaliaUnique::Archetype::None && secondArch != firstArch) {
			segs.push_back({ "P0", "+", LookupTokenWidth("+"), 8 });
			const uint8_t a2Idx = static_cast<uint8_t>(secondArch);
			const char* a2Slot = (a2Idx >= 1u && a2Idx <= 11u) ? kArchSlot[a2Idx] : "G0";
			const std::string a2Name = CastaliaUnique::ArchetypeName(secondArch);
			segs.push_back({ a2Slot, a2Name, LookupTokenWidth(a2Name), 8 });
		}
		if (st.isMinion != 0) {
			addGold("minion", 10);
		}
		if (enraged && (st.archetype == CastaliaUnique::Archetype::Berserker ||
			st.archetype2 == CastaliaUnique::Archetype::Berserker)) {
			segs.push_back({ "R0", "[Enraged]", LookupTokenWidth("[Enraged]"), 10 });
		}
	}

	CastaliaUnique::MonsterHudMeta meta{};
	if (st.classId < CastaliaUnique::kClassArchetypePoolCount) {
		meta = CastaliaUnique::kMonsterHudMeta[st.classId];
	}
	if ((meta.flags & 1u) != 0) {
		if (!segs.empty()) addSep();
		addGold("Demon", segs.empty() ? 0 : 12);
	} else if ((meta.flags & 2u) != 0) {
		if (!segs.empty()) addSep();
		addGold("Undead", segs.empty() ? 0 : 12);
	}

	int steps[6];
	if (liveStepsOverride != nullptr) {
		for (int i = 0; i < 6; ++i) steps[i] = std::clamp(liveStepsOverride[i], -2, 2);
	} else {
		ComputeExpectedResSteps(st, enraged, steps);
	}
	if ((meta.flags & 4u) != 0) {
		steps[0] = 0; // Rendered explicitly as "Immune: Phys" below
		if (!segs.empty()) addSep();
		addGold("Immune:", segs.empty() ? 0 : 12);
		segs.push_back({ kElemSlot[0], "Phys", LookupTokenWidth("Phys"), 10 });
	}

	// Display order: Fire (2) -> Cold (4) -> Ltng (3) -> Pois (5) -> Phys (0) -> Mag (1)
	static constexpr int kElemDispOrder[6] = { 2, 4, 3, 5, 0, 1 };
	std::vector<int> weakIdx, resIdx;
	for (int ord = 0; ord < 6; ++ord) {
		const int i = kElemDispOrder[ord];
		const int s = std::clamp(steps[i], -2, 2);
		if (s < 0) weakIdx.push_back(i);
		else if (s > 0) resIdx.push_back(i);
	}
	if (!weakIdx.empty()) {
		if (!segs.empty()) addSep();
		addGold("Weak:", segs.empty() ? 0 : 12);
		for (size_t k = 0; k < weakIdx.size(); ++k) {
			if (k > 0) addComma();
			const int ei = weakIdx[k];
			std::string lbl = kElemName[ei];
			if (steps[ei] <= -2) lbl += "--";
			segs.push_back({ kElemSlot[ei], lbl, LookupTokenWidth(lbl), 10 });
		}
	}
	if (!resIdx.empty()) {
		if (!segs.empty()) addSep();
		addGold("Res:", segs.empty() ? 0 : 12);
		for (size_t k = 0; k < resIdx.size(); ++k) {
			if (k > 0) addComma();
			const int ei = resIdx[k];
			std::string lbl = kElemName[ei];
			if (steps[ei] >= 2) lbl += "++";
			segs.push_back({ kElemSlot[ei], lbl, LookupTokenWidth(lbl), 10 });
		}
	}

	while (!segs.empty() && segs.back().text == "|") {
		segs.pop_back();
	}

	// Clear & hide all slots first, then place every active segment at its exact pre-measured coordinates in 1 frame (zero snap!)
	for (const char* sname : kAllSlots) {
		D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
		if (gWidgetSvc->findWidget(ctx, panelH, sname, &wh) == D2RL::Widgets::Result::Success &&
			wh != D2RL::Widgets::InvalidHandle) {
			gWidgetSvc->setText(ctx, wh, "");
			gWidgetSvc->setWidgetVisible(ctx, wh, false);
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
		}
	}

	int32_t totalW = 0;
	for (size_t i = 0; i < segs.size(); ++i) {
		if (i > 0) totalW += segs[i].padBefore;
		totalW += segs[i].w;
	}
	int32_t curX = 750 - (totalW / 2);
	for (size_t i = 0; i < segs.size(); ++i) {
		if (i > 0) curX += segs[i].padBefore;
		const auto& sg = segs[i];
		D2RL::Widgets::WidgetHandle wh = D2RL::Widgets::InvalidHandle;
		if (gWidgetSvc->findWidget(ctx, panelH, sg.slot, &wh) == D2RL::Widgets::Result::Success &&
			wh != D2RL::Widgets::InvalidHandle) {
			const D2RL::Widgets::Rect r{ curX, 0, sg.w, 54 };
			gWidgetSvc->setText(ctx, wh, sg.text.c_str());
			gWidgetSvc->setWidgetRect(ctx, wh, &r);
			gWidgetSvc->setWidgetVisible(ctx, wh, true);
			if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, wh);
		}
		curX += sg.w;
	}
}

static void CloseUniqueSublinePanel(const D2RL::PluginContext* ctx) noexcept {
	if (!gSublinePanelOpen) return;
	if (ctx && gPanelSvc && gPanelSvc->closePanel && gSublinePanel != 0) {
		gPanelSvc->closePanel(ctx, gSublinePanel);
	}
	gSublinePanelOpen   = false;
	gSublineLastUnitId  = 0;
	gSublineLastEnraged = false;
	for (int i = 0; i < 6; ++i) gSublineLastSteps[i] = 99;
}

static void MaybeSendJoinerPingProbe(const D2RL::PluginContext* ctx) noexcept;

static void __cdecl OnCastaliaOverlayFrame(
	const D2RL::PluginContext* ctx,
	const D2RL::Overlay::Frame* /*frame*/,
	void* /*userData*/
) noexcept {
	// Pure UI-thread change detector driving our native D2R TextBoxWidget panel (zero ImGui text!)
	MaybeSendJoinerPingProbe(ctx);
	if (!ctx || !gBase || !gPanelSvc || !gWidgetSvc || gSublinePanel == 0) return;

	// Silently pre-measure all exact D2R token widths once on game entry (~50ms, invisible)
	if (gSublineCalibStage < 3) {
		if (gLastGame != nullptr || gLastClientPlayerUnit.load(std::memory_order_relaxed) != nullptr) {
			StepSublineTokenCalibration(ctx);
		}
		return;
	}

	D2RHoverData hd{};
	if (!ReadHoverDataSafe(gBase + kRvaHoverData, hd) || hd.isHovered == 0 || hd.unitType != 1u || hd.unitId == 0) {
		CloseUniqueSublinePanel(ctx);
		return;
	}

	UniqueArchetypeState st{};
	bool enraged = false;
	bool found = false;
	bool hasLiveSteps = false;
	int  liveSteps[6] = { 0, 0, 0, 0, 0, 0 };
	{
		std::lock_guard<std::mutex> lk(gUniqueArchMutex);
		auto it = gUniqueArchMap.find(hd.unitId);
		if (it != gUniqueArchMap.end() && it->second.archetype != CastaliaUnique::Archetype::None) {
			st = it->second;
			found = true;
			if (st.archetype == CastaliaUnique::Archetype::Berserker ||
				st.archetype2 == CastaliaUnique::Archetype::Berserker) {
				auto eit = gEnragedBerserkers.find(hd.unitId);
				enraged = (eit != gEnragedBerserkers.end() && eit->second != 0);
			}
		}
		if (gLastGame == nullptr) {
			// Joiner client: apply live synced resistance steps & enraged state from Host
			auto lit = gLiveMonResMap.find(hd.unitId);
			if (lit != gLiveMonResMap.end()) {
				for (int i = 0; i < 6; ++i) liveSteps[i] = lit->second.resSteps[i];
				hasLiveSteps = true;
				if (lit->second.enraged != 0) enraged = true;
				if (!found && lit->second.classId < CastaliaUnique::kClassArchetypePoolCount) {
					const auto& meta = CastaliaUnique::kMonsterHudMeta[lit->second.classId];
					bool hasAny = (meta.flags & 7u) != 0;
					for (int i = 0; i < 6; ++i) if (liveSteps[i] != 0) hasAny = true;
					if (hasAny) {
						st.archetype = CastaliaUnique::Archetype::None;
						st.classId   = lit->second.classId;
						found = true;
					}
				}
			}
		}
	}
	// Host/Solo: read authoritative live Effective resistance stats (includes Amp/Decrep/Taunt/WarCry/LowerRes/Enrage)
	if (gLastGame != nullptr) {
		auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
		uint32_t cid = st.classId;
		if (Unit* u = findUnit(gLastGame, 1u, hd.unitId)) {
			if (!found) {
				if (SafeReadUnitClassId(u, cid) && cid < CastaliaUnique::kClassArchetypePoolCount) {
					st.archetype = CastaliaUnique::Archetype::None;
					st.classId   = cid;
				}
			}
			// Never display monster HUD on Town/Quest NPCs, Hirelings, Summons, or non-killable props
			if (st.classId < CastaliaUnique::kClassArchetypePoolCount &&
				(CastaliaUnique::kMonsterHudMeta[st.classId].flags & 8u) != 0) {
				CloseUniqueSublinePanel(ctx);
				return;
			}
			const uint8_t d = (found && st.archetype != CastaliaUnique::Archetype::None)
				? std::min<uint8_t>(st.diff, 2u)
				: ResolveMonsterDiff(ctx, u);
			int rawRes[6] = { 0, 0, 0, 0, 0, 0 };
			if (ComputeLiveStepsFromUnit(ctx, u, st.classId, d, liveSteps, rawRes)) {
				hasLiveSteps = true;
				if (!found && st.classId < CastaliaUnique::kClassArchetypePoolCount) {
					const auto& meta = CastaliaUnique::kMonsterHudMeta[st.classId];
					bool hasAny = (meta.flags & 7u) != 0;
					for (int i = 0; i < 6; ++i) if (liveSteps[i] != 0) hasAny = true;
					if (hasAny) found = true;
				}
				// 1-shot per-unit audit comparing live stats vs expected metadata+archetype grid
				bool doAudit = false;
				{
					std::lock_guard<std::mutex> lk(gUniqueArchMutex);
					if (gAuditedHudUnits.find(hd.unitId) == gAuditedHudUnits.end()) {
						gAuditedHudUnits[hd.unitId] = 1u;
						doAudit = true;
					}
				}
				if (doAudit && st.classId < CastaliaUnique::kClassArchetypePoolCount) {
					int expSteps[6] = { 0, 0, 0, 0, 0, 0 };
					ComputeExpectedResSteps(st, enraged, expSteps);
					bool mismatch = false;
					for (int i = 0; i < 6; ++i) {
						if (liveSteps[i] != expSteps[i]) mismatch = true;
					}
					if (mismatch) {
						LogLine("[CastaliaHudAudit] MISMATCH unit=%u class=%u diff=%u arch=%s+%s enraged=%u raw=[%d,%d,%d,%d,%d,%d] live=[%d,%d,%d,%d,%d,%d] exp=[%d,%d,%d,%d,%d,%d]",
							hd.unitId, st.classId, static_cast<unsigned>(d),
							CastaliaUnique::ArchetypeName(st.archetype),
							CastaliaUnique::ArchetypeName(st.archetype2),
							enraged ? 1u : 0u,
							rawRes[0], rawRes[1], rawRes[2], rawRes[3], rawRes[4], rawRes[5],
							liveSteps[0], liveSteps[1], liveSteps[2], liveSteps[3], liveSteps[4], liveSteps[5],
							expSteps[0], expSteps[1], expSteps[2], expSteps[3], expSteps[4], expSteps[5]);
					}
				}
			} else if (!found && st.classId < CastaliaUnique::kClassArchetypePoolCount) {
				const auto& meta = CastaliaUnique::kMonsterHudMeta[st.classId];
				bool hasAny = (meta.flags & 7u) != 0;
				for (int i = 0; i < 6; ++i) if (meta.resSteps[i] != 0) hasAny = true;
				if (hasAny) found = true;
			}
		}
	}
	if (!found) {
		CloseUniqueSublinePanel(ctx);
		return;
	}

	int curSteps[6];
	if (hasLiveSteps) {
		for (int i = 0; i < 6; ++i) curSteps[i] = liveSteps[i];
	} else {
		ComputeExpectedResSteps(st, enraged, curSteps);
	}
	bool stepsSame = true;
	for (int i = 0; i < 6; ++i) {
		if (gSublineLastSteps[i] != curSteps[i]) { stepsSame = false; break; }
	}
	if (gSublinePanelOpen && gSublineLastUnitId == hd.unitId && gSublineLastEnraged == enraged && stepsSame) {
		return;
	}

	if (!gSublinePanelOpen && gPanelSvc->openPanel) {
		gPanelSvc->openPanel(ctx, gSublinePanel);
		gSublinePanelOpen = true;
	}

	D2RL::Widgets::WidgetHandle panelH = D2RL::Widgets::InvalidHandle;
	if (gWidgetSvc->findPanel &&
		gWidgetSvc->findPanel(ctx, "castalia/UniqueSublinePanel", &panelH) == D2RL::Widgets::Result::Success &&
		panelH != D2RL::Widgets::InvalidHandle) {
		RenderUniqueSublineWidgets(ctx, panelH, st, enraged, hasLiveSteps ? liveSteps : nullptr);
		if (gWidgetSvc->releaseHandle) gWidgetSvc->releaseHandle(ctx, panelH);
	}
	gSublineLastUnitId  = hd.unitId;
	gSublineLastEnraged = enraged;
	for (int i = 0; i < 6; ++i) gSublineLastSteps[i] = curSteps[i];
}
static std::atomic<bool>             gCoreNetConnected{ false };
static std::atomic<bool>             gCorePendingNetSend{ false };
static bool                          gCorePlayerWasDead = false;
static uint32_t                      gPendingCoreRearmTick = 0;

struct PendingPeerRearm {
	D2RL::Network::PeerHandle peer;
	uint32_t                  dueTick;
};
static std::mutex                       gPeerRearmMutex;
static std::vector<PendingPeerRearm>    gPendingPeerRearms;
static std::unordered_map<uint64_t, uint64_t> gLastRearmMsByPlayer;

// ── Unified ItemService Starter-Kit & System-Item Provisioning ──────────────
struct PendingPeerStarter {
	D2RL::Network::PeerHandle peer;
	std::string               json;
	uint32_t                  playerGuid;
	uint32_t                  dueTick;
};
static std::mutex                        gStarterMutex;
static std::vector<PendingPeerStarter>   gPendingPeerStarters;
static std::unordered_map<uint32_t, bool> gPlayerExpZeroByGuid;
static uint32_t                          gLocalJoinerPlayerId = 0;
static uint32_t                          gPendingLocalStarterTick = 0;
static bool                              gLocalStarterCheckedThisGame = false;
static std::string                       gLocalPlayerName;
static bool                              gLocalPlayerExpZero = false;
static std::string                       gPendingJoinerSidecarPath;
static std::atomic<bool>                 gPendingJoinerStarterSend { false };

static std::string ToLowerAscii(const std::string& s) {
	std::string out = s;
	for (char& c : out) {
		if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
	}
	return out;
}

static void SetActiveMercOwnerName(const std::string& pName);

static std::string ReadPlayerNameSafe(Unit* player) {
	if (!player) return {};
	uintptr_t pData = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + 0x10, &pData) || pData <= 0x10000 || (pData & 0x7) != 0) {
		return {};
	}
	char buf[20] = {};
	const uint8_t* pd = reinterpret_cast<const uint8_t*>(pData);
	for (int i = 0; i < 16; i += 4) {
		uint32_t w = 0;
		if (!SafeReadU32(pd + i, &w)) return {};
		std::memcpy(buf + i, &w, 4);
	}
	buf[16] = '\0';
	std::string name;
	for (int i = 0; i < 16 && buf[i] != '\0'; ++i) {
		const char c = buf[i];
		if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-') {
			name.push_back(c);
		} else {
			return {};
		}
	}
	return (name.size() >= 2 && name.size() <= 15) ? name : std::string();
}

static std::string ReadTextFileSmall(const std::string& path) {
	std::ifstream ifs(path, std::ios::binary);
	if (!ifs.is_open()) return {};
	std::string content((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
	return content;
}

static std::string ReadLaunchIntentSelectedChar() {
	const std::string p = castalia::GetModD2RLoaderDir() + "/config/castalia_launch_intent.json";
	const std::string raw = ReadTextFileSmall(p);
	if (raw.empty()) return {};
	const std::string key = "\"selected_char\"";
	size_t pos = raw.find(key);
	if (pos == std::string::npos) return {};
	pos = raw.find(':', pos + key.size());
	if (pos == std::string::npos) return {};
	pos = raw.find('"', pos + 1);
	if (pos == std::string::npos) return {};
	size_t end = raw.find('"', pos + 1);
	if (end == std::string::npos || end <= pos + 1) return {};
	return raw.substr(pos + 1, end - pos - 1);
}

static std::string StarterSidecarPathFor(const std::string& charName) {
	if (charName.empty()) return {};
	return castalia::GetModD2RLoaderDir() + "/config/starter_kits/" + ToLowerAscii(charName) + ".json";
}

struct StarterItemSpec {
	uint32_t                   code      = 0;
	D2RL::Items::ItemContainer container = D2RL::Items::ItemContainer::Inventory;
	int32_t                    x         = -1;
	int32_t                    y         = -1;
	D2RL::Items::Quality       quality   = D2RL::Items::Quality::Normal;
};

static bool ExtractJsonStrField(const std::string& obj, const char* key, std::string* out) {
	const std::string needle = std::string("\"") + key + "\"";
	size_t pos = obj.find(needle);
	if (pos == std::string::npos) return false;
	pos = obj.find(':', pos + needle.size());
	if (pos == std::string::npos) return false;
	pos = obj.find('"', pos + 1);
	if (pos == std::string::npos) return false;
	size_t end = obj.find('"', pos + 1);
	if (end == std::string::npos) return false;
	*out = obj.substr(pos + 1, end - pos - 1);
	return true;
}

static bool ExtractJsonIntField(const std::string& obj, const char* key, int32_t* out) {
	const std::string needle = std::string("\"") + key + "\"";
	size_t pos = obj.find(needle);
	if (pos == std::string::npos) return false;
	pos = obj.find(':', pos + needle.size());
	if (pos == std::string::npos) return false;
	++pos;
	while (pos < obj.size() && (obj[pos] == ' ' || obj[pos] == '\t')) ++pos;
	if (pos >= obj.size()) return false;
	char* endPtr = nullptr;
	long v = std::strtol(obj.c_str() + pos, &endPtr, 10);
	if (endPtr == obj.c_str() + pos) return false;
	*out = static_cast<int32_t>(v);
	return true;
}

static void ParseStarterKitJson(const std::string& json, std::vector<StarterItemSpec>& out) {
	const size_t arrKey = json.find("\"items\"");
	if (arrKey == std::string::npos) return;
	const size_t arrStart = json.find('[', arrKey);
	if (arrStart == std::string::npos) return;
	size_t pos = arrStart + 1;
	while (pos < json.size()) {
		const size_t objStart = json.find('{', pos);
		const size_t arrEnd = json.find(']', pos);
		if (objStart == std::string::npos || (arrEnd != std::string::npos && arrEnd < objStart)) break;
		const size_t objEnd = json.find('}', objStart + 1);
		if (objEnd == std::string::npos) break;
		const std::string obj = json.substr(objStart, objEnd - objStart + 1);
		pos = objEnd + 1;

		std::string codeStr, contStr, qualStr;
		if (!ExtractJsonStrField(obj, "code", &codeStr) || codeStr.size() < 3 || codeStr.size() > 4) continue;
		char code4[4] = { ' ', ' ', ' ', ' ' };
		for (size_t i = 0; i < codeStr.size() && i < 4; ++i) code4[i] = codeStr[i];

		StarterItemSpec spec{};
		spec.code = D2RL::Items::MakeItemCode(code4[0], code4[1], code4[2], code4[3]);
		if (ExtractJsonStrField(obj, "container", &contStr)) {
			if (contStr == "belt")       spec.container = D2RL::Items::ItemContainer::Belt;
			else if (contStr == "stash") spec.container = D2RL::Items::ItemContainer::PersonalStash;
			else if (contStr == "cube")  spec.container = D2RL::Items::ItemContainer::Cube;
			else                         spec.container = D2RL::Items::ItemContainer::Inventory;
		}
		int32_t vx = -1, vy = -1;
		if (ExtractJsonIntField(obj, "x", &vx)) spec.x = vx;
		if (ExtractJsonIntField(obj, "y", &vy)) spec.y = vy;
		if (ExtractJsonStrField(obj, "quality", &qualStr) && qualStr == "unique") {
			spec.quality = D2RL::Items::Quality::Unique;
		}
		out.push_back(spec);
	}
}

struct StarterPresence {
	bool hasCc[4]       = { false, false, false, false };
	bool anyCcMisplaced = false;
	bool hasCwg         = false;
	bool hasEst         = false;
	bool hasBox         = false;
};

static D2RL::Inventory::IterationAction __cdecl CollectStarterPresenceCb(
	const D2RL::PluginContext* /*ctx*/,
	const D2RL::Items::ItemInfo* info,
	void* userData
) noexcept {
	if (!info || !userData) return D2RL::Inventory::IterationAction::Continue;
	auto* p = static_cast<StarterPresence*>(userData);
	static constexpr uint32_t kCc[4] = {
		D2RL::Items::MakeItemCode("cc1"),
		D2RL::Items::MakeItemCode("cc2"),
		D2RL::Items::MakeItemCode("cc3"),
		D2RL::Items::MakeItemCode("cc4"),
	};
	for (int i = 0; i < 4; ++i) {
		if (info->code == kCc[i]) {
			p->hasCc[i] = true;
			if (info->container != D2RL::Items::ItemContainer::Inventory || info->x != 10) {
				p->anyCcMisplaced = true;
			}
		}
	}
	if (info->code == D2RL::Items::MakeItemCode("cwg")) p->hasCwg = true;
	if (info->code == D2RL::Items::MakeItemCode("est")) p->hasEst = true;
	if (info->code == D2RL::Items::MakeItemCode("box")) p->hasBox = true;
	return D2RL::Inventory::IterationAction::Continue;
}

static void RearmCastaliaCoreCharmsForPlayer(D2RL::PlayerHandle player, const char* source);
static void FillItemChargesToMax(D2RL::ItemHandle hItem) noexcept;

static bool SpawnOneStarterItem(D2RL::PlayerHandle player, const StarterItemSpec& s, D2RL::ItemHandle* outCreated = nullptr) {
	if (!gCtx || !gItemSvc || !gItemSvc->createItem) return false;
	const uint32_t estCode = D2RL::Items::MakeItemCode("est");
	auto tryCreate = [&](D2RL::Items::ItemContainer cont, D2RL::Items::Placement plc, uint32_t x, uint32_t y, D2RL::ItemHandle* hOut) -> D2RL::Items::Result {
		D2RL::Items::ItemCreateSpec spec{};
		spec.structSize      = D2RL::Items::ItemCreateSpecSize;
		// CRITICAL: NEVER set ItemCreateFlag::StartItem (IFLAG_STARTITEM) on Summoning Stone (`est`)!
		// D2R's ITEMS_CalculateTransactionCost hardcodes BOTH sell value AND charge repair cost to 1 gold
		// for any item carrying IFLAG_STARTITEM.
		spec.flags           = (s.code == estCode)
			? 0u
			: D2RL::Items::ItemCreateFlagBit(D2RL::Items::ItemCreateFlag::StartItem);
		if (s.quality == D2RL::Items::Quality::Unique) {
			spec.flags |= D2RL::Items::ItemCreateFlagBit(D2RL::Items::ItemCreateFlag::AllowDuplicateUnique);
		}
		spec.code            = s.code;
		spec.quality         = s.quality;
		spec.qualityRecordId = D2RL::Items::RandomQualityRecord;
		spec.itemLevel       = 1;
		spec.seedMode        = D2RL::Items::SeedMode::Random;
		spec.quantity        = D2RL::Items::DefaultValue;
		spec.durability      = D2RL::Items::DefaultValue;
		spec.socketCount     = 0;
		spec.stateFlags      = D2RL::Items::ItemStateIdentified;
		spec.propertyCount   = 0;
		spec.properties      = nullptr;
		spec.destination.structSize = D2RL::Items::ItemDestinationSize;
		spec.destination.flags      = 0;
		spec.destination.container  = cont;
		spec.destination.placement  = plc;
		spec.destination.x          = x;
		spec.destination.y          = y;
		D2RL::ItemHandle outHandle = D2RL::InvalidItemHandle;
		auto res = gItemSvc->createItem(gCtx, player, &spec, &outHandle);
		if (res == D2RL::Items::Result::Success && hOut) *hOut = outHandle;
		return res;
	};

	auto syncEstToClient = [&](D2RL::ItemHandle hEst, D2RL::Items::ItemContainer targetCont, bool wantExact, uint32_t tx, uint32_t ty) {
		FillItemChargesToMax(hEst);
		if (!gItemSvc->executeExistingItemTransaction) return;
		// Move `est` via ExistingItemTransaction so D2R sends a fresh item packet with 7/7 charges to the client.
		D2RL::Items::ExistingItemOperation op{};
		op.structSize                   = D2RL::Items::ExistingItemOperationSize;
		op.kind                         = D2RL::Items::ExistingItemOperationKind::Move;
		op.flags                        = 0;
		op.item                         = hEst;
		op.move.destination.structSize  = D2RL::Items::ItemDestinationSize;
		op.move.destination.flags       = 0;
		op.move.destination.container   = targetCont;
		op.move.destination.placement   = wantExact ? D2RL::Items::Placement::Exact : D2RL::Items::Placement::Automatic;
		op.move.destination.x           = wantExact ? tx : 0u;
		op.move.destination.y           = wantExact ? ty : 0u;
		D2RL::Items::ExistingItemTransaction txReq{};
		txReq.structSize     = D2RL::Items::ExistingItemTransactionSize;
		txReq.flags          = 0;
		txReq.player         = player;
		txReq.operationCount = 1;
		txReq.operations     = &op;
		D2RL::Items::ExistingItemTransactionResult txRes{};
		txRes.structSize = D2RL::Items::ExistingItemTransactionResultSize;
		gItemSvc->executeExistingItemTransaction(gCtx, &txReq, &txRes);
	};

	D2RL::ItemHandle created = D2RL::InvalidItemHandle;
	const bool hasExact = (s.x >= 0 && s.y >= 0);
	// For `est` with an exact target slot, spawn Automatic first then Move to Exact after topping up 7/7
	// so the client immediately receives the 7/7 tooltip packet.
	const auto initPlc = (s.code == estCode && hasExact)
		? D2RL::Items::Placement::Automatic
		: (hasExact ? D2RL::Items::Placement::Exact : D2RL::Items::Placement::Automatic);
	auto rc = tryCreate(
		s.container,
		initPlc,
		(initPlc == D2RL::Items::Placement::Exact) ? static_cast<uint32_t>(s.x) : 0u,
		(initPlc == D2RL::Items::Placement::Exact) ? static_cast<uint32_t>(s.y) : 0u,
		&created
	);
	if (rc == D2RL::Items::Result::Success) {
		if (s.code == estCode) {
			syncEstToClient(created, s.container, hasExact, hasExact ? static_cast<uint32_t>(s.x) : 0u, hasExact ? static_cast<uint32_t>(s.y) : 0u);
		}
		if (outCreated) *outCreated = created;
		return true;
	}

	// If Belt or Exact placement failed (e.g. Belt unsupported by SDK or cell occupied), fall back to Inventory Automatic.
	if (s.container == D2RL::Items::ItemContainer::Belt || hasExact) {
		const auto fbCont = (s.container == D2RL::Items::ItemContainer::PersonalStash)
			? D2RL::Items::ItemContainer::PersonalStash
			: D2RL::Items::ItemContainer::Inventory;
		auto rc2 = tryCreate(fbCont, D2RL::Items::Placement::Automatic, 0u, 0u, &created);
		if (rc2 == D2RL::Items::Result::Success) {
			if (s.code == estCode) syncEstToClient(created, fbCont, false, 0u, 0u);
			if (outCreated) *outCreated = created;
			return true;
		}
		LogLine("[CastaliaStarter] createItem code=0x%08X cont=%u failed rc=%u fb_rc=%u",
			s.code, static_cast<unsigned>(s.container), static_cast<unsigned>(rc), static_cast<unsigned>(rc2));
		return false;
	}
	LogLine("[CastaliaStarter] createItem code=0x%08X cont=%u failed rc=%u",
		s.code, static_cast<unsigned>(s.container), static_cast<unsigned>(rc));
	return false;
}

static bool ProvisionPlayerOnJoin(
	D2RL::PlayerHandle player,
	const char* source,
	const std::string& starterJson,
	bool isExpZero
) {
	if (!gCtx || !gInvSvc || !gItemSvc || player == D2RL::InvalidPlayerHandle) return false;
	if (!gInvSvc->forEachInventoryItem || !gItemSvc->createItem) return false;

	StarterPresence pres{};
	gInvSvc->forEachInventoryItem(gCtx, player, nullptr, &CollectStarterPresenceCb, &pres);

	// 1. Always ensure all 4 hidden Castalia Core charms sit cleanly in Column 10 (x=10, y=3..0).
	// If any core charm is missing OR misplaced outside x=10, re-arm all 4 via RearmCastaliaCoreCharmsForPlayer
	// (never falling back to Placement::Automatic, which could drop a hidden core charm into visible x=0..9).
	uint32_t coresCreated = 0;
	const bool anyCoreMissing = !pres.hasCc[0] || !pres.hasCc[1] || !pres.hasCc[2] || !pres.hasCc[3];
	if (anyCoreMissing || pres.anyCcMisplaced) {
		RearmCastaliaCoreCharmsForPlayer(player, source);
		coresCreated = 4;
	}

	uint32_t kitCreated = 0;
	bool usedSidecar = false;
	if (!starterJson.empty()) {
		// 2A. One-shot Launcher / d2r-char starter kit JSON sidecar (any level 1..99).
		std::vector<StarterItemSpec> items;
		ParseStarterKitJson(starterJson, items);
		usedSidecar = true;
		for (const auto& it : items) {
			if (it.code == D2RL::Items::MakeItemCode("cwg") && pres.hasCwg) continue;
			if (it.code == D2RL::Items::MakeItemCode("est") && (pres.hasEst || !gExpeditionEnabled)) continue;
			if (it.code == D2RL::Items::MakeItemCode("box") && pres.hasBox) continue;
			if (SpawnOneStarterItem(player, it)) {
				++kitCreated;
				if (it.code == D2RL::Items::MakeItemCode("cwg")) pres.hasCwg = true;
				if (it.code == D2RL::Items::MakeItemCode("est")) pres.hasEst = true;
				if (it.code == D2RL::Items::MakeItemCode("box")) pres.hasBox = true;
			}
		}
	} else if (isExpZero) {
		// 2B. Fresh in-game Level 1 character (exp == 0, no sidecar): spawn exact Tier-0 parity kit.
		if (!pres.hasCwg) {
			const uint32_t cHp1 = D2RL::Items::MakeItemCode("hp1");
			const uint32_t cMp1 = D2RL::Items::MakeItemCode("mp1");
			const uint32_t cVps = D2RL::Items::MakeItemCode("vps");
			const uint32_t cIsc = D2RL::Items::MakeItemCode("isc");
			const uint32_t cCwg = D2RL::Items::MakeItemCode("cwg");
			const StarterItemSpec kTier0[] = {
				// Col 1 bottom (x=0, y=2..3): 2x Stamina Elixirs (leaving x=0..1, y=0..1 free for Horadric Cube)
				{ cVps, D2RL::Items::ItemContainer::Inventory, 0, 2, D2RL::Items::Quality::Normal },
				{ cVps, D2RL::Items::ItemContainer::Inventory, 0, 3, D2RL::Items::Quality::Normal },
				// Col 2 bottom (x=1, y=2..3): 2x Mana Potions
				{ cMp1, D2RL::Items::ItemContainer::Inventory, 1, 2, D2RL::Items::Quality::Normal },
				{ cMp1, D2RL::Items::ItemContainer::Inventory, 1, 3, D2RL::Items::Quality::Normal },
				// Col 3 (x=2, y=0..3): vertical stack of 4x Healing Potions
				{ cHp1, D2RL::Items::ItemContainer::Inventory, 2, 0, D2RL::Items::Quality::Normal },
				{ cHp1, D2RL::Items::ItemContainer::Inventory, 2, 1, D2RL::Items::Quality::Normal },
				{ cHp1, D2RL::Items::ItemContainer::Inventory, 2, 2, D2RL::Items::Quality::Normal },
				{ cHp1, D2RL::Items::ItemContainer::Inventory, 2, 3, D2RL::Items::Quality::Normal },
				// Col 4 (x=3, y=0..3): vertical stack of 4x Identify Scrolls
				{ cIsc, D2RL::Items::ItemContainer::Inventory, 3, 0, D2RL::Items::Quality::Normal },
				{ cIsc, D2RL::Items::ItemContainer::Inventory, 3, 1, D2RL::Items::Quality::Normal },
				{ cIsc, D2RL::Items::ItemContainer::Inventory, 3, 2, D2RL::Items::Quality::Normal },
				{ cIsc, D2RL::Items::ItemContainer::Inventory, 3, 3, D2RL::Items::Quality::Normal },
				// Upper-left (x=0..1, y=0..1): 2x2 Letter of the Departed Magister (fresh Lvl 1 has no Cube)
				{ cCwg, D2RL::Items::ItemContainer::Inventory, 0, 0, D2RL::Items::Quality::Normal },
			};
			for (const auto& it : kTier0) {
				if (SpawnOneStarterItem(player, it)) ++kitCreated;
			}
			pres.hasCwg = true;
		}
		if (gExpeditionEnabled && !pres.hasEst) {
			StarterItemSpec estSpec{
				D2RL::Items::MakeItemCode("est"),
				D2RL::Items::ItemContainer::Inventory,
				4, 2,
				D2RL::Items::Quality::Unique
			};
			if (SpawnOneStarterItem(player, estSpec)) {
				++kitCreated;
				pres.hasEst = true;
			}
		}
	}

	if (coresCreated > 0 || kitCreated > 0 || usedSidecar) {
		LogLine("[CastaliaStarter] Provision (%s) sidecar=%d exp0=%d cores=%u kit=%u",
			source, usedSidecar ? 1 : 0, isExpZero ? 1 : 0, coresCreated, kitCreated);
	}
	return true;
}

static void __cdecl ProvisionLocalPlayerCb(const D2RL::PluginContext* /*ctx*/, void* /*userData*/) noexcept {
	if (!gCtx || !gInvSvc || !gInvSvc->getLocalPlayer) return;
	D2RL::PlayerHandle player = D2RL::InvalidPlayerHandle;
	if (gInvSvc->getLocalPlayer(gCtx, &player) != D2RL::Inventory::Result::Success || player == D2RL::InvalidPlayerHandle) {
		return;
	}
	std::string nameCopy;
	bool expZero = false;
	{
		std::lock_guard<std::mutex> lk(gStarterMutex);
		nameCopy = gLocalPlayerName;
		expZero = gLocalPlayerExpZero;
	}
	const std::string sidecarPath = StarterSidecarPathFor(nameCopy);
	const std::string sidecarJson = sidecarPath.empty() ? std::string() : ReadTextFileSmall(sidecarPath);
	if (ProvisionPlayerOnJoin(player, "local", sidecarJson, expZero) && !sidecarJson.empty()) {
		std::remove(sidecarPath.c_str());
		LogLine("[CastaliaStarter] Consumed & deleted starter sidecar: %s", sidecarPath.c_str());
	}
}

struct PeerStarterTask {
	D2RL::Network::PeerHandle peer;
	std::string               json;
	uint32_t                  playerGuid;
};

static void __cdecl ProvisionPeerPlayerCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<PeerStarterTask> task(static_cast<PeerStarterTask*>(userData));
	if (!ctx || !task || !gNetSvc || !gNetSvc->getPeerPlayer || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	D2RL::PlayerHandle player = D2RL::InvalidPlayerHandle;
	if (gNetSvc->getPeerPlayer(ctx, gCoreNetChan, task->peer, &player) != D2RL::Network::Result::Success || player == D2RL::InvalidPlayerHandle) {
		return;
	}
	bool isExpZero = false;
	if (task->json.empty() && task->playerGuid != 0) {
		std::lock_guard<std::mutex> lk(gStarterMutex);
		auto it = gPlayerExpZeroByGuid.find(task->playerGuid);
		if (it != gPlayerExpZeroByGuid.end()) isExpZero = it->second;
	}
	const bool ok = ProvisionPlayerOnJoin(player, "peer", task->json, isExpZero);
	if (ok && !task->json.empty() && gNetSvc->sendToClient) {
		gNetSvc->sendToClient(ctx, gCoreNetChan, task->peer, 3, nullptr, 0);
	}
}

static void ProcessPlayerRoom(Game* game, Unit* player, void* /*ctx*/) {
	if (!player || !gBase) return;
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	Room* room = unitRoom(player);
	if (!room) return;
	const int32_t lvl = roomLevel(room);
	uint32_t pGuid = 0;
	if (SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x08, &pGuid) && pGuid != 0) {
		if (gTrackedPlayerGuid == 0) gTrackedPlayerGuid = pGuid;
		if (pGuid != gTrackedPlayerGuid && gStatProbed) {
			StatProbeVals pPools {};
			if (ReadPlayerPools(player, &pPools)) {
				const bool peerExpZero = (!pPools.hasExp && pPools.level <= 1) || (pPools.hasExp && pPools.exp == 0);
				std::lock_guard<std::mutex> slk(gStarterMutex);
				gPlayerExpZeroByGuid[pGuid] = peerExpZero;
			}
		}
		if (pGuid == gTrackedPlayerGuid && lvl > 0) {
			if (!gStatProbed) DiscoverStatListLayout(player, pGuid);
			if (!gInfoProbed) DiscoverSkillListLayout(player);
			StatProbeVals pools {};
			const bool hasPools = ReadPlayerPools(player, &pools);
			{
				std::lock_guard<std::mutex> lk(gVisitMutex);
				if (lvl != gLastLoggedLvl) {
					FlushZoneVisitLocked();
					gLastLoggedLvl = lvl;
					gVisit.Reset(lvl, !hasPools || pools.hp > 0);
					LogLine("[Castalia] zone=%d", lvl);
				}
				if (hasPools) {
					if (!gLocalStarterCheckedThisGame) {
						gLocalStarterCheckedThisGame = true;
						const std::string pName = ReadPlayerNameSafe(player);
						if (!pName.empty()) SetActiveMercOwnerName(pName);
						const bool isExpZero = (!pools.hasExp && pools.level <= 1) || (pools.hasExp && pools.exp == 0);
						{
							std::lock_guard<std::mutex> slk(gStarterMutex);
							gLocalPlayerName = pName;
							gLocalPlayerExpZero = isExpZero;
							gPendingLocalStarterTick = gTickCount + 12;
						}
						LogLine("[CastaliaStarter] Scheduled local provision for '%s' (lvl=%d exp0=%d)",
							pName.c_str(), pools.level, isExpZero ? 1 : 0);
					}
					if (pools.hp <= 0) {
						gCorePlayerWasDead = true;
					} else if (gCorePlayerWasDead && IsTownLevel(lvl)) {
						gCorePlayerWasDead = false;
						gPendingCoreRearmTick = gTickCount + 10;
						LogLine("[CastaliaCore] Respawn detected in town (lvl=%d) -> scheduling charm rearm", lvl);
					}
				}
				if (hasPools && !IsTownLevel(lvl)) {
					if (pools.hp <= 0) {
						if (gVisit.wasAlive) {
							++gVisit.deaths;
							gVisit.wasAlive = false;
						}
					} else {
						gVisit.wasAlive = true;
						++gVisit.aliveSamples;
						gVisit.hp.Sample(ComputePct(pools.hp, pools.maxHp));
						gVisit.mp.Sample(ComputePct(pools.mp, pools.maxMp));
						gVisit.st.Sample(ComputePct(pools.st, pools.maxSt));
					}
				}
			}

			// Update live point-in-time snapshot + 1 Hz rolling 3-minute encounter buffer
			const uint64_t nowMs = GetTickCount64();
			uint32_t pClass = 0;
			SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x04, &pClass);
			uint16_t curLeft = 0, curRight = 0;
			if (gInfoOff >= 0) {
				uintptr_t infoPtr = 0;
				if (SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + gInfoOff, &infoPtr) && infoPtr > 0x10000) {
					uintptr_t pL = 0, pR = 0;
					if (SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x08, &pL)) ReadSkillNodeId(pL, &curLeft);
					if (SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x10, &pR)) ReadSkillNodeId(pR, &curRight);
				}
			}
			const int hpPct = hasPools ? ComputePct(pools.hp, pools.maxHp) : 100;
			const int mpPct = hasPools ? ComputePct(pools.mp, pools.maxMp) : 100;
			const int stPct = hasPools ? ComputePct(pools.st, pools.maxSt) : 100;
			const bool do1HzSample = (nowMs - gLastEncounterSampleMs) >= 1000ULL;
			{
				std::lock_guard<std::mutex> lk(gPlaytestMutex);
				gLiveSnap.valid      = true;
				gLiveSnap.tsMs       = nowMs;
				gLiveSnap.classId    = pClass;
				gLiveSnap.zone       = lvl;
				if (hasPools) {
					if (pools.hasLevel && pools.level > 0) gLiveSnap.level = pools.level;
					gLiveSnap.hp    = pools.hp >> 8;
					gLiveSnap.maxHp = pools.maxHp >> 8;
					gLiveSnap.hpPct = hpPct;
					gLiveSnap.mp    = pools.mp >> 8;
					gLiveSnap.maxMp = pools.maxMp >> 8;
					gLiveSnap.mpPct = mpPct;
					gLiveSnap.st    = pools.st >> 8;
					gLiveSnap.maxSt = pools.maxSt >> 8;
					gLiveSnap.stPct = stPct;
					gLiveSnap.str   = pools.str;
					gLiveSnap.dex   = pools.dex;
					gLiveSnap.vit   = pools.vit;
					gLiveSnap.ene   = pools.ene;
					gLiveSnap.def   = pools.def;
					gLiveSnap.fres  = pools.fres;
					gLiveSnap.lres  = pools.lres;
					gLiveSnap.cres  = pools.cres;
					gLiveSnap.pres  = pools.pres;
				}
				gLiveSnap.leftSkill  = curLeft;
				gLiveSnap.rightSkill = curRight;

				if (do1HzSample) {
					gLastEncounterSampleMs = nowMs;
					const uint64_t cutoff = (nowMs > kEncounterWindowMs) ? (nowMs - kEncounterWindowMs) : 0;
					gSecSamples.push_back({ nowMs, lvl, hpPct, mpPct, stPct, hasPools && pools.hp <= 0 });
					if (gSecSamples.size() > 210) {
						gSecSamples.erase(
							std::remove_if(gSecSamples.begin(), gSecSamples.end(),
								[cutoff](const SecSample& s) { return s.tsMs < cutoff; }),
							gSecSamples.end());
					}
					if (!gMonsterSightings.empty() && gMonsterSightings.size() > 128) {
						gMonsterSightings.erase(
							std::remove_if(gMonsterSightings.begin(), gMonsterSightings.end(),
								[cutoff](const MonsterSighting& m) { return m.lastSeenMs < cutoff; }),
							gMonsterSightings.end());
					}
				}
			}

			if (!gNearProbed) {
				DiscoverRoomsNearLayout(room, roomLevel);
			}
			if (do1HzSample && !IsTownLevel(lvl)) {
				ScanRoomMonsters(room, roomLevel, nowMs);
				if (gNearPtrOff >= 0 && gNearCntOff >= 0) {
					uintptr_t arr = 0;
					uint32_t cnt = 0;
					if (SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + gNearPtrOff, &arr) &&
						SafeReadU32(reinterpret_cast<const uint8_t*>(room) + gNearCntOff, &cnt) &&
						arr > 0x10000 && cnt > 0 && cnt <= 25) {
						for (uint32_t i = 0; i < cnt; ++i) {
							uintptr_t nearPtr = 0;
							if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(arr) + i * sizeof(uintptr_t), &nearPtr)) break;
							Room* nearRoom = reinterpret_cast<Room*>(nearPtr);
							if (!nearRoom || nearRoom == room) continue;
							if (IsValidRoomPtr(nearPtr, roomLevel)) {
								ScanRoomMonsters(nearRoom, roomLevel, nowMs);
							}
						}
					}
				}
			}
		}
	}
	if (!gExpeditionEnabled) return;

	if (!gNearProbed) {
		DiscoverRoomsNearLayout(room, roomLevel);
	}

	ScanSingleRoom(game, room, roomLevel);

	if (gNearPtrOff >= 0 && gNearCntOff >= 0) {
		uintptr_t arr = 0;
		uint32_t cnt = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(room) + gNearPtrOff, &arr) &&
			SafeReadU32(reinterpret_cast<const uint8_t*>(room) + gNearCntOff, &cnt) &&
			arr > 0x10000 && cnt > 0 && cnt <= 25) {
			for (uint32_t i = 0; i < cnt; ++i) {
				uintptr_t nearPtr = 0;
				if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(arr) + i * sizeof(uintptr_t), &nearPtr)) break;
				Room* nearRoom = reinterpret_cast<Room*>(nearPtr);
				if (!nearRoom || nearRoom == room) continue;
				if (IsValidRoomPtr(nearPtr, roomLevel)) {
					ScanSingleRoom(game, nearRoom, roomLevel);
				}
			}
		}
	}
}

struct CoreCharmMatch {
	D2RL::ItemHandle handle;
	uint32_t         code;
	int32_t          y;
};

static D2RL::Inventory::IterationAction __cdecl CollectCoreCharmsCb(
	const D2RL::PluginContext* /*context*/,
	const D2RL::Items::ItemInfo* item,
	void* userData
) noexcept {
	if (!item || !userData) return D2RL::Inventory::IterationAction::Continue;
	static constexpr uint32_t kCC1 = D2RL::Items::MakeItemCode("cc1");
	static constexpr uint32_t kCC2 = D2RL::Items::MakeItemCode("cc2");
	static constexpr uint32_t kCC3 = D2RL::Items::MakeItemCode("cc3");
	static constexpr uint32_t kCC4 = D2RL::Items::MakeItemCode("cc4");
	if (item->container == D2RL::Items::ItemContainer::Inventory &&
		(item->code == kCC1 || item->code == kCC2 || item->code == kCC3 || item->code == kCC4)) {
		auto* out = static_cast<std::vector<CoreCharmMatch>*>(userData);
		out->push_back({ item->handle, item->code, item->y });
	}
	return D2RL::Inventory::IterationAction::Continue;
}

static void RearmCastaliaCoreCharmsForPlayer(D2RL::PlayerHandle player, const char* source) {
	if (!gCtx || !gInvSvc || !gItemSvc) return;
	if (player == D2RL::InvalidPlayerHandle) return;
	if (!gInvSvc->forEachInventoryItem || !gItemSvc->destroyItem || !gItemSvc->createItem) return;

	const uint64_t nowMs = GetTickCount64();
	auto it = gLastRearmMsByPlayer.find(static_cast<uint64_t>(player));
	if (it != gLastRearmMsByPlayer.end() && (nowMs - it->second) < 1500ULL) {
		LogLine("[CastaliaCore] Rearm deduped (%s, player=0x%llx)", source, (unsigned long long)player);
		return;
	}
	gLastRearmMsByPlayer[static_cast<uint64_t>(player)] = nowMs;

	std::vector<CoreCharmMatch> found;
	auto iterRc = gInvSvc->forEachInventoryItem(gCtx, player, nullptr, &CollectCoreCharmsCb, &found);
	LogLine("[CastaliaCore] forEachInventoryItem (%s) rc=%u found=%zu", source, static_cast<uint32_t>(iterRc), found.size());

	uint32_t destroyed = 0;
	for (const auto& m : found) {
		if (gItemSvc->destroyItem(gCtx, player, m.handle, D2RL::Items::SocketedItemPolicy::DestroyContents) == D2RL::Items::Result::Success) {
			++destroyed;
		}
	}

	struct CoreDef { uint32_t code; uint32_t y; };
	static constexpr CoreDef kCores[4] = {
		{ D2RL::Items::MakeItemCode("cc1"), 3 },
		{ D2RL::Items::MakeItemCode("cc2"), 2 },
		{ D2RL::Items::MakeItemCode("cc3"), 1 },
		{ D2RL::Items::MakeItemCode("cc4"), 0 },
	};

	uint32_t created = 0;
	for (const auto& c : kCores) {
		D2RL::Items::ItemCreateSpec spec{};
		spec.structSize      = D2RL::Items::ItemCreateSpecSize;
		spec.flags           = static_cast<uint32_t>(D2RL::Items::ItemCreateFlag::AllowDuplicateUnique);
		spec.code            = c.code;
		spec.quality         = D2RL::Items::Quality::Unique;
		spec.qualityRecordId = D2RL::Items::RandomQualityRecord;
		spec.itemLevel       = 1;
		spec.seedMode        = D2RL::Items::SeedMode::Random;
		spec.quantity        = D2RL::Items::DefaultValue;
		spec.durability      = D2RL::Items::DefaultValue;
		spec.socketCount     = 0;
		spec.stateFlags      = D2RL::Items::ItemStateIdentified;
		spec.propertyCount   = 0;
		spec.properties      = nullptr;
		spec.destination.structSize = D2RL::Items::ItemDestinationSize;
		spec.destination.flags      = 0;
		spec.destination.container  = D2RL::Items::ItemContainer::Inventory;
		spec.destination.placement  = D2RL::Items::Placement::Exact;
		spec.destination.x          = 10;
		spec.destination.y          = c.y;

		D2RL::ItemHandle newItem = D2RL::InvalidItemHandle;
		auto res = gItemSvc->createItem(gCtx, player, &spec, &newItem);
		if (res == D2RL::Items::Result::Success) {
			++created;
		} else {
			LogLine("[CastaliaCore] createItem (%s) y=%u failed rc=%u", source, c.y, static_cast<uint32_t>(res));
		}
	}
	LogLine("[CastaliaCore] Respawn rearm complete (%s): destroyed=%u created=%u/4", source, destroyed, created);
}

static void __cdecl RearmCastaliaCoreCharmsCb(const D2RL::PluginContext* /*ctx*/, void* /*userData*/) noexcept {
	if (!gCtx || !gInvSvc || !gInvSvc->getLocalPlayer) return;
	D2RL::PlayerHandle player = D2RL::InvalidPlayerHandle;
	if (gInvSvc->getLocalPlayer(gCtx, &player) != D2RL::Inventory::Result::Success || player == D2RL::InvalidPlayerHandle) {
		LogLine("[CastaliaCore] Rearm skipped: getLocalPlayer unavailable");
		return;
	}
	RearmCastaliaCoreCharmsForPlayer(player, "local");
}

static void __cdecl RearmPeerCoreCharmsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	if (!ctx || !gNetSvc || !gNetSvc->getPeerPlayer || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	const auto peer = static_cast<D2RL::Network::PeerHandle>(reinterpret_cast<uintptr_t>(userData));
	D2RL::PlayerHandle player = D2RL::InvalidPlayerHandle;
	auto rc = gNetSvc->getPeerPlayer(ctx, gCoreNetChan, peer, &player);
	if (rc != D2RL::Network::Result::Success || player == D2RL::InvalidPlayerHandle) {
		LogLine("[CastaliaCore] getPeerPlayer(peer=%llu) failed rc=%u", (unsigned long long)peer, static_cast<uint32_t>(rc));
		return;
	}
	RearmCastaliaCoreCharmsForPlayer(player, "peer");
}

struct CastaliaBuffSyncPacket {
	uint32_t guid;
	uint8_t  planted;
	uint8_t  guarded;
	uint16_t reserved;
	uint32_t rem4sMs;
	uint32_t rem3sMs;
	int32_t  dmgPct;
	int32_t  firePct;
	int32_t  ltngPct;
	int32_t  coldPct;
	int32_t  fcr;
	int32_t  frw;
};

struct CastaliaFatigueSyncPacket {
	uint32_t guid;
	uint8_t  band; // 0=Fresh (50-100%), 1=Winded (25-49%), 2=Fatigued (10-24%), 3=Exhausted (0-9%)
	uint8_t  pad[3];
};

struct CastaliaPingPacket {
	uint64_t clientSendMs;
};

struct CastaliaPingStats {
	uint32_t lastRttMs     = 0;
	uint32_t lastAvgMs     = 0;
	uint32_t lastMinMs     = 0;
	uint32_t lastMaxMs     = 0;
	uint32_t lastJitterMs  = 0;
	uint32_t winMinMs      = 0xFFFFFFFFu;
	uint32_t winMaxMs      = 0;
	uint64_t winSumMs      = 0;
	uint64_t winJitterSum  = 0;
	uint32_t winSamples    = 0;
	uint32_t prevRttMs     = 0;
	bool     hasPrev       = false;
	uint64_t lastProbeMs   = 0;
	uint64_t lastLogMs     = 0;
};

static std::mutex        gPingMutex;
static CastaliaPingStats gPingStats{};

static void ResetPingStats() noexcept {
	std::lock_guard<std::mutex> lk(gPingMutex);
	gPingStats = CastaliaPingStats{};
}

static void MaybeSendJoinerPingProbe(const D2RL::PluginContext* ctx) noexcept {
	if (!ctx || !gCoreNetConnected.load(std::memory_order_relaxed)) return;
	if (gLastGame != nullptr) return; // Host is local (0ms); only Joiners probe
	if (!gNetSvc || !gNetSvc->sendToHost || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	const uint64_t nowMs = GetTickCount64();
	{
		std::lock_guard<std::mutex> lk(gPingMutex);
		if (gPingStats.lastProbeMs != 0 && (nowMs - gPingStats.lastProbeMs) < 2000u) return;
		gPingStats.lastProbeMs = nowMs;
	}
	CastaliaPingPacket pkt{ nowMs };
	gNetSvc->sendToHost(ctx, gCoreNetChan, 11u, &pkt, static_cast<uint32_t>(sizeof(pkt)));
}

static void HandleJoinerPingReply(const CastaliaPingPacket& pkt) noexcept {
	const uint64_t nowMs = GetTickCount64();
	const uint32_t rtt = static_cast<uint32_t>(std::min<uint64_t>(9999u, (nowMs >= pkt.clientSendMs) ? (nowMs - pkt.clientSendMs) : 0u));
	bool shouldLog = false;
	uint32_t logCur = rtt, logAvg = rtt, logMin = rtt, logMax = rtt, logJit = 0, logN = 0;
	{
		std::lock_guard<std::mutex> lk(gPingMutex);
		if (gPingStats.hasPrev) {
			const uint32_t j = (rtt >= gPingStats.prevRttMs) ? (rtt - gPingStats.prevRttMs) : (gPingStats.prevRttMs - rtt);
			gPingStats.winJitterSum += j;
		}
		gPingStats.prevRttMs = rtt;
		gPingStats.hasPrev   = true;
		gPingStats.lastRttMs = rtt;
		if (rtt < gPingStats.winMinMs) gPingStats.winMinMs = rtt;
		if (rtt > gPingStats.winMaxMs) gPingStats.winMaxMs = rtt;
		gPingStats.winSumMs += rtt;
		gPingStats.winSamples++;
		gPingStats.lastAvgMs    = static_cast<uint32_t>(gPingStats.winSumMs / gPingStats.winSamples);
		gPingStats.lastMinMs    = gPingStats.winMinMs;
		gPingStats.lastMaxMs    = gPingStats.winMaxMs;
		gPingStats.lastJitterMs = (gPingStats.winSamples > 1)
			? static_cast<uint32_t>(gPingStats.winJitterSum / (gPingStats.winSamples - 1)) : 0u;
		if (gPingStats.lastLogMs == 0) {
			gPingStats.lastLogMs = nowMs;
		} else if ((nowMs - gPingStats.lastLogMs) >= 30000u && gPingStats.winSamples > 0) {
			shouldLog = true;
			logCur = gPingStats.lastRttMs;
			logAvg = gPingStats.lastAvgMs;
			logMin = gPingStats.lastMinMs;
			logMax = gPingStats.lastMaxMs;
			logJit = gPingStats.lastJitterMs;
			logN   = gPingStats.winSamples;
			gPingStats.winMinMs     = 0xFFFFFFFFu;
			gPingStats.winMaxMs     = 0;
			gPingStats.winSumMs     = 0;
			gPingStats.winJitterSum = 0;
			gPingStats.winSamples   = 0;
			gPingStats.lastLogMs    = nowMs;
		}
	}
	if (shouldLog) {
		LogLine("[CastaliaPing] 30s RTT: cur=%ums avg=%ums min=%ums max=%ums jitter=%ums (n=%u)",
			logCur, logAvg, logMin, logMax, logJit, logN);
	}
}

static void BroadcastFatigueBandToPeers(const D2RL::PluginContext* ctx, uint32_t guid, uint8_t band) noexcept;
static void ApplyJoinerFatigueSync(const D2RL::PluginContext* ctx, const CastaliaFatigueSyncPacket& pkt) noexcept;

static std::mutex gPeerTrackMutex;
static std::unordered_map<D2RL::Network::PeerHandle, uint32_t> gConnectedPeers;
static std::unordered_map<uint32_t, D2RL::Network::PeerHandle> gGuidToPeer;

static void RegisterConnectedPeer(D2RL::Network::PeerHandle peer, uint32_t guid) noexcept {
	std::lock_guard<std::mutex> lk(gPeerTrackMutex);
	auto& slot = gConnectedPeers[peer];
	if (guid != 0) {
		slot = guid;
		gGuidToPeer[guid] = peer;
	}
}

static void BroadcastUniqueArchetypeToPeers(
	const D2RL::PluginContext* ctx,
	uint32_t unitId,
	const UniqueArchetypeState& st
) noexcept {
	if (!ctx || !gNetSvc || !gNetSvc->sendToClient || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	std::vector<D2RL::Network::PeerHandle> peers;
	{
		std::lock_guard<std::mutex> lk(gPeerTrackMutex);
		if (gConnectedPeers.empty()) return;
		peers.reserve(gConnectedPeers.size());
		for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
	}
	CastaliaUniqueSyncPacket pkt{};
	pkt.unitId        = unitId;
	pkt.classId       = st.classId;
	pkt.mlvl          = st.mlvl;
	pkt.archetype     = static_cast<uint8_t>(st.archetype);
	pkt.diff          = st.diff;
	pkt.activePlayers = static_cast<uint8_t>(std::clamp(gActivePlayerCount.load(std::memory_order_relaxed), 1, 8));
	pkt.pad[0]        = st.isMinion;
	pkt.pad[1]        = static_cast<uint8_t>(st.archetype2);
	for (auto peer : peers) {
		gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 7, &pkt, static_cast<uint32_t>(sizeof(pkt)));
	}
}

static void SyncNearbyMonsterResistsToPeers(Game* game) noexcept {
	if (!game || !gBase || !gCtx || !gNetSvc || !gNetSvc->sendToClient ||
		gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	std::vector<D2RL::Network::PeerHandle> peers;
	{
		std::lock_guard<std::mutex> lk(gPeerTrackMutex);
		if (gConnectedPeers.empty()) return;
		peers.reserve(gConnectedPeers.size());
		for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
	}

	struct CollectRoomsCtx {
		std::vector<Room*> rooms;
	} rctx{};
	auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
	iterPlayers(game, [](Game*, Unit* player, void* ud) {
		if (!player || !gBase) return;
		auto* c = static_cast<CollectRoomsCtx*>(ud);
		auto unitRoom = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		Room* r = unitRoom(player);
		if (!r) return;
		auto pushRoom = [&](Room* rm) {
			if (!rm) return;
			for (Room* ex : c->rooms) if (ex == rm) return;
			c->rooms.push_back(rm);
		};
		pushRoom(r);
		DiscoverRoomsNearLayout(r, roomLevel);
		if (gNearPtrOff >= 0 && gNearCntOff >= 0) {
			uintptr_t arrPtr = 0;
			uint32_t cnt = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(r) + gNearPtrOff, &arrPtr) &&
				SafeReadU32(reinterpret_cast<const uint8_t*>(r) + gNearCntOff, &cnt) &&
				arrPtr > 0x10000 && cnt > 0 && cnt <= 32) {
				for (uint32_t i = 0; i < cnt; ++i) {
					uintptr_t nr = 0;
					if (SafeReadPtr(reinterpret_cast<const uint8_t*>(arrPtr) + i * sizeof(uintptr_t), &nr) && nr > 0x10000) {
						pushRoom(reinterpret_cast<Room*>(nr));
					}
				}
			}
		}
	}, &rctx);

	std::vector<CastaliaMonResSyncPacket> toSend;
	for (Room* rm : rctx.rooms) {
		uintptr_t cur = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(rm) + kRoomUnitFirstOff, &cur)) continue;
		int guard = 0;
		while (cur > 0x10000 && guard++ < 256) {
			uint32_t uType = 0xFFFFFFFF, uClass = 0xFFFFFFFF, uGuid = 0xFFFFFFFF;
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x00, &uType);
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x04, &uClass);
			SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid);
			if (uType == 1u && uGuid != 0 && uClass < CastaliaUnique::kClassArchetypePoolCount &&
				(CastaliaUnique::kMonsterHudMeta[uClass].flags & 8u) == 0) {
				void* monPtr = reinterpret_cast<void*>(cur);
				const uint8_t d = ResolveMonsterDiff(gCtx, monPtr);
				int lSteps[6] = { 0, 0, 0, 0, 0, 0 };
				int lRaw[6]   = { 0, 0, 0, 0, 0, 0 };
				if (ComputeLiveStepsFromUnit(gCtx, monPtr, uClass, d, lSteps, lRaw)) {
					LiveMonResEntry entry{};
					entry.classId = uClass;
					for (int i = 0; i < 6; ++i) entry.resSteps[i] = static_cast<int8_t>(lSteps[i]);
					bool changed = false;
					{
						std::lock_guard<std::mutex> lk(gUniqueArchMutex);
						auto eit = gEnragedBerserkers.find(uGuid);
						entry.enraged = (eit != gEnragedBerserkers.end() && eit->second != 0) ? 1u : 0u;
						auto sit = gHostSyncedMonRes.find(uGuid);
						if (sit == gHostSyncedMonRes.end() || !(sit->second == entry)) {
							gHostSyncedMonRes[uGuid] = entry;
							changed = true;
						}
					}
					if (changed) {
						CastaliaMonResSyncPacket pkt{};
						pkt.unitId  = uGuid;
						pkt.classId = uClass;
						for (int i = 0; i < 6; ++i) pkt.resSteps[i] = entry.resSteps[i];
						pkt.enraged = entry.enraged;
						pkt.flags   = 1u;
						toSend.push_back(pkt);
					}
				}
			}
			uintptr_t nxt = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt) || nxt == cur) break;
			cur = nxt;
		}
	}
	for (const auto& pkt : toSend) {
		for (auto peer : peers) {
			gNetSvc->sendToClient(gCtx, gCoreNetChan, peer, 8, &pkt, static_cast<uint32_t>(sizeof(pkt)));
		}
	}
}

static void ApplyJoinerBuffSync(const D2RL::PluginContext* ctx, const CastaliaBuffSyncPacket& pkt) noexcept;

static std::string ReadCastaliaSortConfigText() {
	const std::string path = castalia::GetModD2RLoaderDir() + "/config/castalia-sort.ini";
	std::ifstream ifs(path);
	if (!ifs.is_open()) return {};
	std::string content((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
	return content;
}

struct SortCollectCtx {
	std::vector<CastaliaSort::SortInputItem> items;
	bool hasCube = false;
};

static D2RL::Inventory::IterationAction __cdecl CollectSortItemsCb(
	const D2RL::PluginContext* /*ctx*/,
	const D2RL::Items::ItemInfo* info,
	void* userData
) noexcept {
	auto* out = static_cast<SortCollectCtx*>(userData);
	if (!out || !info || info->handle == D2RL::InvalidItemHandle) {
		return D2RL::Inventory::IterationAction::Continue;
	}
	if (info->container != D2RL::Items::ItemContainer::Inventory) {
		return D2RL::Inventory::IterationAction::Continue;
	}
	CastaliaSort::SortInputItem item{};
	item.handle    = info->handle;
	item.code      = info->code;
	item.container = CastaliaSort::SortContainer::Inventory;
	item.x         = info->x;
	item.y         = info->y;
	item.quality   = static_cast<uint8_t>(info->quality);
	item.itemLevel = info->itemLevel;
	out->items.push_back(item);
	return D2RL::Inventory::IterationAction::Continue;
}

static void ExecuteInventorySortForPlayer(const D2RL::PluginContext* ctx,
                                          D2RL::PlayerHandle player,
                                          const std::string& iniText,
                                          const char* tag) noexcept {
	if (!ctx || !gInvSvc || !gItemSvc || player == D2RL::InvalidPlayerHandle) return;
	if (!gInvSvc->forEachInventoryItem || !gItemSvc->executeExistingItemTransaction) return;

	// Refuse cleanly if the player currently holds an item on the cursor
	if (gInvSvc->getCursorItem) {
		D2RL::ItemHandle curItem = D2RL::InvalidItemHandle;
		if (gInvSvc->getCursorItem(ctx, player, &curItem) == D2RL::Inventory::Result::Success &&
			curItem != D2RL::InvalidItemHandle) {
			LogLine("[CastaliaSort] (%s) Skipped: cursor holds an item", tag);
			return;
		}
	}

	SortCollectCtx collected{};
	auto iterRc = gInvSvc->forEachInventoryItem(ctx, player, nullptr, &CollectSortItemsCb, &collected);
	if (iterRc != D2RL::Inventory::Result::Success) {
		LogLine("[CastaliaSort] (%s) forEachInventoryItem failed rc=%u", tag, static_cast<uint32_t>(iterRc));
		return;
	}
	if (collected.items.empty()) {
		LogLine("[CastaliaSort] (%s) Nothing to sort", tag);
		return;
	}

	const CastaliaSort::SortConfig cfg = CastaliaSort::ParseSortConfig(iniText);
	const CastaliaSort::SortPlan plan = CastaliaSort::ComputeSortPlan(collected.items, cfg, false);
	if (!plan.success) {
		LogLine("[CastaliaSort] (%s) Plan failed: %s", tag, plan.error.c_str());
		return;
	}

	std::vector<D2RL::Items::ExistingItemOperation> ops;
	ops.reserve(plan.placements.size());
	for (const auto& p : plan.placements) {
		if (!p.changed) continue;
		D2RL::Items::ExistingItemOperation op{};
		op.structSize = D2RL::Items::ExistingItemOperationSize;
		op.flags      = 0;
		op.kind       = D2RL::Items::ExistingItemOperationKind::Move;
		op.reserved   = 0;
		op.item       = p.handle;
		op.move.destination.structSize       = D2RL::Items::ItemDestinationSize;
		op.move.destination.flags            = 0;
		op.move.destination.container        = (p.container == CastaliaSort::SortContainer::Cube)
		                                           ? D2RL::Items::ItemContainer::Cube
		                                           : D2RL::Items::ItemContainer::Inventory;
		op.move.destination.placement        = D2RL::Items::Placement::Exact;
		op.move.destination.customPageHandle = 0;
		op.move.destination.x                = static_cast<uint32_t>(p.x);
		op.move.destination.y                = static_cast<uint32_t>(p.y);
		op.move.destination.sharedStashPage  = 0;
		op.move.destination.reserved         = 0;
		ops.push_back(op);
	}

	if (ops.empty()) {
		LogLine("[CastaliaSort] (%s) Already sorted (%zu items)", tag, plan.placements.size());
		return;
	}

	D2RL::Items::ExistingItemTransaction tx{};
	tx.structSize     = D2RL::Items::ExistingItemTransactionSize;
	tx.flags          = 0;
	tx.player         = player;
	tx.operationCount = static_cast<uint32_t>(ops.size());
	tx.reserved       = 0;
	tx.operations     = ops.data();

	D2RL::Items::ExistingItemTransactionResult res{};
	res.structSize = D2RL::Items::ExistingItemTransactionResultSize;
	res.flags      = 0;

	const auto txRc = gItemSvc->executeExistingItemTransaction(ctx, &tx, &res);
	LogLine("[CastaliaSort] (%s) executeExistingItemTransaction rc=%u moved=%u/%zu failIdx=%u fallback=%d",
		tag, static_cast<uint32_t>(txRc), res.committedOperationCount, ops.size(),
		res.failureIndex, plan.usedFallbackPack ? 1 : 0);
}

static void TriggerLocalInventorySort(const D2RL::PluginContext* ctx) noexcept {
	if (!ctx) return;
	const std::string iniText = ReadCastaliaSortConfigText();

	// Co-Op Joiner: relay sort request + personal config to Host
	if (gCoreNetConnected.load(std::memory_order_relaxed) &&
		gCoreNetChan != D2RL::Network::InvalidChannelHandle &&
		gNetSvc && gNetSvc->sendToHost && !gLastGame) {
		auto sr = gNetSvc->sendToHost(ctx, gCoreNetChan, 6, iniText.data(), static_cast<uint32_t>(iniText.size()));
		LogLine("[CastaliaSort] Joiner sent sort request to Host rc=%u", static_cast<uint32_t>(sr));
		return;
	}

	// Solo or Host: execute atomically on the game thread
	if (!gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* payload = new std::string(iniText);
	auto rc = gThreadSvc->runOnGameThread(ctx, [](const D2RL::PluginContext* c, void* ud) noexcept {
		std::unique_ptr<std::string> text(static_cast<std::string*>(ud));
		if (!c || !gInvSvc || !gInvSvc->getLocalPlayer) return;
		D2RL::PlayerHandle player = D2RL::InvalidPlayerHandle;
		if (gInvSvc->getLocalPlayer(c, &player) != D2RL::Inventory::Result::Success ||
			player == D2RL::InvalidPlayerHandle) {
			LogLine("[CastaliaSort] (local) getLocalPlayer failed");
			return;
		}
		ExecuteInventorySortForPlayer(c, player, text ? *text : std::string(), "local");
	}, payload);
	if (rc != D2RL::Threads::Result::Success) delete payload;
}

static void __cdecl OnSortCommand(const D2RL::PluginContext* ctx, const char* /*arguments*/, void* /*userData*/) noexcept {
	TriggerLocalInventorySort(ctx);
	if (gChatCommands && gChatCommands->reply) {
		gChatCommands->reply(ctx, "[Castalia] Sorting inventory...");
	}
}

static void __cdecl OnUniquesCommand(const D2RL::PluginContext* ctx, const char* /*arguments*/, void* /*userData*/) noexcept {
	if (!gChatCommands || !gChatCommands->reply) return;
	std::vector<std::pair<uint32_t, UniqueArchetypeState>> snap;
	{
		std::lock_guard<std::mutex> lk(gUniqueArchMutex);
		snap.assign(gUniqueArchMap.begin(), gUniqueArchMap.end());
	}
	if (snap.empty()) {
		gChatCommands->reply(ctx, "[Castalia] No active Uniques tracked yet.");
		return;
	}
	std::string msg = "[Castalia] Active Uniques (" + std::to_string(snap.size()) + "): ";
	size_t shown = 0;
	for (const auto& kv : snap) {
		if (shown > 0) msg += ", ";
		msg += "#" + std::to_string(kv.first) + "=" + CastaliaUnique::ArchetypeName(kv.second.archetype);
		if (++shown >= 8) break;
	}
	gChatCommands->reply(ctx, msg.c_str());
}

static void __cdecl RefreshAllActiveArchetypeUnitsCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	struct SnapItem { uint32_t id; CastaliaUnique::Archetype a1; CastaliaUnique::Archetype a2; };
	std::vector<SnapItem> snap;
	{
		std::lock_guard<std::mutex> lk(gUniqueArchMutex);
		snap.reserve(gUniqueArchMap.size());
		for (const auto& kv : gUniqueArchMap) {
			if (kv.second.archetype != CastaliaUnique::Archetype::None) {
				snap.push_back({ kv.first, kv.second.archetype, kv.second.archetype2 });
			}
		}
	}
	for (const auto& it : snap) {
		if (Unit* mon = findUnit(gLastGame, 1u, it.id)) {
			RefreshUniqueArchetypeStats(ctx, mon, it.a1);
			if (it.a2 != CastaliaUnique::Archetype::None) {
				RefreshUniqueArchetypeStats(ctx, mon, it.a2);
			}
		}
	}
}

static void __cdecl OnPingCommand(const D2RL::PluginContext* ctx, const char* /*arguments*/, void* /*userData*/) noexcept {
	if (!gChatCommands || !gChatCommands->reply) return;
	if (gLastGame != nullptr) {
		size_t peerCount = 0;
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			peerCount = gConnectedPeers.size();
		}
		char buf[160]{};
		std::snprintf(buf, sizeof(buf), "[Castalia] You are the Host (0ms local). Connected Co-Op peers: %u",
			static_cast<unsigned>(peerCount));
		gChatCommands->reply(ctx, buf);
		return;
	}
	if (!gCoreNetConnected.load(std::memory_order_relaxed)) {
		gChatCommands->reply(ctx, "[Castalia] Not connected to a Co-Op host.");
		return;
	}
	CastaliaPingStats snap{};
	{
		std::lock_guard<std::mutex> lk(gPingMutex);
		snap = gPingStats;
	}
	if (!snap.hasPrev) {
		gChatCommands->reply(ctx, "[Castalia] Measuring ping to host... try /ping again in 2s.");
		return;
	}
	char buf[192]{};
	std::snprintf(buf, sizeof(buf), "[Castalia] Ping: %ums (avg %ums, min %ums, max %ums, jitter %ums)",
		snap.lastRttMs, snap.lastAvgMs, snap.lastMinMs, snap.lastMaxMs, snap.lastJitterMs);
	gChatCommands->reply(ctx, buf);
}

// ── Castalia Mercenary Veteran Bond (Name-Keyed, Zero New RVAs) ─────────────
struct MercBondEntry {
	int32_t bond    = 0; // 0..60 levels raised together
	int32_t lastLvl = 0;
};

struct ActiveMercBondSnapshot {
	std::string key;
	uint32_t    classId  = 0;
	uint16_t    nameSeed = 0;
	int32_t     level    = 0;
	int32_t     bond     = 0;
};

static std::mutex                                     gMercBondMutex;
static std::unordered_map<std::string, MercBondEntry> gMercBondMap;
static bool                                           gMercBondsLoaded = false;
static std::string                                    gActiveCharNameLower;
static ActiveMercBondSnapshot                         gLastActiveMercBond;

static void SetActiveMercOwnerName(const std::string& pName) {
	std::string low = pName;
	for (char& ch : low) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
	std::lock_guard<std::mutex> lk(gMercBondMutex);
	gActiveCharNameLower = low;
}

static bool IsHirelingClassId(uint32_t classId) noexcept {
	return classId == 271u || classId == 338u || classId == 359u || classId == 560u || classId == 561u;
}

static std::string MercBondsPath() {
	return castalia::GetModD2RLoaderDir() + "/config/merc_bonds.json";
}

static void LoadMercBondsLocked() {
	if (gMercBondsLoaded) return;
	gMercBondsLoaded = true;
	gMercBondMap.clear();
	std::ifstream ifs(MercBondsPath());
	if (!ifs.is_open()) return;
	std::string text((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
	// Parse entries of form: "key": {"bond": 14, "last_lvl": 28}
	size_t pos = 0;
	while ((pos = text.find('"', pos)) != std::string::npos) {
		size_t endK = text.find('"', pos + 1);
		if (endK == std::string::npos) break;
		std::string key = text.substr(pos + 1, endK - pos - 1);
		size_t brace = text.find('{', endK);
		if (brace == std::string::npos) break;
		size_t closeB = text.find('}', brace);
		if (closeB == std::string::npos) break;
		std::string obj = text.substr(brace, closeB - brace + 1);
		auto extractInt = [&](const char* field, int32_t defVal) -> int32_t {
			size_t fp = obj.find(field);
			if (fp == std::string::npos) return defVal;
			size_t col = obj.find(':', fp);
			if (col == std::string::npos) return defVal;
			return static_cast<int32_t>(std::strtol(obj.c_str() + col + 1, nullptr, 10));
		};
		if (key.find(':') != std::string::npos) {
			MercBondEntry e{};
			e.bond    = std::clamp(extractInt("\"bond\"", 0), 0, 60);
			e.lastLvl = std::clamp(extractInt("\"last_lvl\"", 0), 0, 99);
			gMercBondMap[key] = e;
		}
		pos = closeB + 1;
	}
	LogLine("[CastaliaMercBond] Loaded %zu merc bond records from merc_bonds.json", gMercBondMap.size());
}

static void SaveMercBondsLocked() {
	const std::string path = MercBondsPath();
	std::ofstream ofs(path, std::ios::trunc);
	if (!ofs.is_open()) return;
	ofs << "{\n";
	size_t idx = 0;
	for (const auto& kv : gMercBondMap) {
		ofs << "  \"" << kv.first << "\": {\"bond\": " << kv.second.bond
		    << ", \"last_lvl\": " << kv.second.lastLvl << "}";
		if (++idx < gMercBondMap.size()) ofs << ",";
		ofs << "\n";
	}
	ofs << "}\n";
}

static int32_t QueryAndUpdateMercBond(
	const D2RL::PluginContext* ctx,
	void* mercUnit,
	uint32_t classId
) noexcept {
	if (!ctx || !mercUnit || !gStatSvc || !gStatSvc->readUnitStat || !IsHirelingClassId(classId)) return 0;

	int32_t mercLvl = 0;
	if (gStatSvc->readUnitStat(ctx, static_cast<Unit*>(mercUnit), 12, 0, D2RL::Stats::ValueKind::Effective, &mercLvl) != D2RL::Stats::Result::Success ||
		mercLvl <= 0 || mercLvl > 99) {
		return 0;
	}

	uintptr_t monData = 0;
	uint16_t nameSeed = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(mercUnit) + 0x10, &monData) || monData <= 0x10000) return 0;
	// Verified in D2R x64: D2MonsterDataStrc hireling identifier/name slot sits at +0x20 (not +0x18).
	if (!SafeReadU16(reinterpret_cast<const uint8_t*>(monData) + 0x20, &nameSeed)) return 0;

	std::lock_guard<std::mutex> lk(gMercBondMutex);
	// Wait until the local player's character name has been discovered (never create a bogus "default" key)
	// and ignore transient lvl=1 initialization frames before the merc's real level loads.
	if (gActiveCharNameLower.empty() || mercLvl <= 1) return 0;

	LoadMercBondsLocked();
	const std::string& owner = gActiveCharNameLower;
	char keyBuf[128];
	std::snprintf(keyBuf, sizeof(keyBuf), "%s:%u:%u", owner.c_str(), classId, static_cast<unsigned>(nameSeed));
	const std::string key(keyBuf);

	auto it = gMercBondMap.find(key);
	bool dirty = false;
	if (it == gMercBondMap.end()) {
		MercBondEntry e{};
		e.bond    = 0;
		e.lastLvl = mercLvl;
		it = gMercBondMap.emplace(key, e).first;
		dirty = true;
		LogLine("[CastaliaMercBond] Registered merc %s at lvl=%d (bond=0/60)", key.c_str(), mercLvl);
	} else if (mercLvl == it->second.lastLvl + 1) {
		// Strict +1 level-up guard prevents transient spawn jumps (e.g. 1 -> 79) from awarding fake bond levels.
		it->second.bond    = std::min<int32_t>(60, it->second.bond + 1);
		it->second.lastLvl = mercLvl;
		dirty = true;
		LogLine("[CastaliaMercBond] Level-up! %s lvl=%d -> bond=%d/60 (+%d%% Life, +%d%% Def, +%d%% ED, +%d%% Elem, +%d AllSkills)",
			key.c_str(), mercLvl, it->second.bond,
			it->second.bond / 2, it->second.bond * 2, it->second.bond * 2, it->second.bond / 2, it->second.bond / 10);
	} else if (mercLvl != it->second.lastLvl) {
		// Re-hired at a different level (or jumped >1 lvl outside normal XP): preserve existing bond, resync lastLvl.
		it->second.lastLvl = mercLvl;
		dirty = true;
	}
	if (dirty) SaveMercBondsLocked();

	gLastActiveMercBond.key      = key;
	gLastActiveMercBond.classId  = classId;
	gLastActiveMercBond.nameSeed = nameSeed;
	gLastActiveMercBond.level    = mercLvl;
	gLastActiveMercBond.bond     = it->second.bond;
	return it->second.bond;
}

static void __cdecl OnMercCommand(
	const D2RL::PluginContext* ctx,
	const char* /*args*/,
	void* /*userData*/
) noexcept {
	if (!ctx || !gChatCommands || !gChatCommands->reply) return;
	ActiveMercBondSnapshot snap{};
	{
		std::lock_guard<std::mutex> lk(gMercBondMutex);
		snap = gLastActiveMercBond;
	}
	if (snap.level <= 0) {
		gChatCommands->reply(ctx, "[Castalia] No active mercenary detected yet.");
		return;
	}
	char buf[224];
	std::snprintf(buf, sizeof(buf),
		"[Castalia] Veteran Bond %d/60 (Lvl %d, id=%u:%u): +%d%% Life, +%d%% Def, +%d%% ED, +%d%% Elem Dmg, +%d All Skills",
		snap.bond, snap.level, snap.classId, static_cast<unsigned>(snap.nameSeed),
		snap.bond / 2, snap.bond * 2, snap.bond * 2, snap.bond / 2, snap.bond / 10);
	gChatCommands->reply(ctx, buf);
}

// ── Guided Mercenary Revive RVA Probe (/probemerc) ──────────────────────────
// Dormant until the user types /probemerc (for RVA discovery & post-patch verification).
// Wraps C2S 0x52 (ResurrectMerc) and captures live D2R.exe call stacks from synchronous
// StatService callbacks fired inside C2S_0x52 -> ResurrectMerc during req->callNext(req).
static D2RL::Network::ClientCommandWrapperHandle gMercProbe0x52Handle = D2RL::Network::InvalidClientCommandWrapperHandle;
static std::atomic<bool>     gMercProbe0x52Active{ false };
static std::atomic<uint32_t> gMercProbeStacksLogged{ 0 };
static std::mutex            gMercProbeRvaMutex;
static std::vector<uint32_t> gMercProbeCapturedRvas;

static void MercProbeDumpHexRva(const char* label, uint32_t startRva, uint32_t len) {
	if (!gBase) return;
	const uint8_t* p = reinterpret_cast<const uint8_t*>(gBase);
	for (uint32_t off = 0; off < len; off += 32) {
		char line[160] = {};
		size_t pos = 0;
		const uint32_t n = std::min<uint32_t>(32u, len - off);
		for (uint32_t i = 0; i < n; ++i) {
			uint8_t b = 0;
			SafeReadU8(p + startRva + off + i, &b);
			pos += static_cast<size_t>(std::snprintf(line + pos, sizeof(line) - pos, "%02x ", b));
		}
		LogLine("[MercProbe] %s +0x%06x: %s", label, startRva + off, line);
	}
}

static uint32_t MercProbeFindFuncStart(uint32_t retRva) {
	if (!gBase || retRva < 0x1000u) return retRva;
	const uint8_t* p = reinterpret_cast<const uint8_t*>(gBase);
	for (uint32_t back = 1; back <= 0x240u && retRva > back + 2; ++back) {
		uint8_t c0 = 0, c1 = 0;
		if (SafeReadU8(p + retRva - back - 1, &c0) && SafeReadU8(p + retRva - back - 2, &c1) &&
			c0 == 0xCCu && c1 == 0xCCu) {
			return retRva - back;
		}
	}
	return (retRva > 0x60u) ? (retRva - 0x60u) : retRva;
}

static void CaptureMerc0x52Backtrace(uint32_t statId, uint32_t unitType, uint32_t unitId) noexcept {
	const uint32_t seq = gMercProbeStacksLogged.fetch_add(1, std::memory_order_relaxed);
	if (seq >= 6u || !gBase) return;
	void* frames[24] = {};
	const USHORT cnt = CaptureStackBackTrace(0, 24, frames, nullptr);
	char stk[512] = {};
	size_t sp = 0;
	std::vector<uint32_t> d2rRvas;
	for (USHORT i = 0; i < cnt && sp + 24 < sizeof(stk); ++i) {
		const uintptr_t addr = reinterpret_cast<uintptr_t>(frames[i]);
		if (addr >= gBase && addr < gBase + 0x2800000ULL) {
			const uint32_t rva = static_cast<uint32_t>(addr - gBase);
			sp += static_cast<size_t>(std::snprintf(stk + sp, sizeof(stk) - sp, "D2R+0x%x ", rva));
			if (rva >= 0x100000u && rva < 0x15db000u) d2rRvas.push_back(rva);
		} else {
			sp += static_cast<size_t>(std::snprintf(stk + sp, sizeof(stk) - sp, "0x%llx ", (unsigned long long)addr));
		}
	}
	LogLine("[MercProbe] Stack #%u (stat=%u type=%u id=%u): %s", seq, statId, unitType, unitId, stk);
	if (!d2rRvas.empty()) {
		std::lock_guard<std::mutex> lk(gMercProbeRvaMutex);
		for (uint32_t r : d2rRvas) {
			if (std::find(gMercProbeCapturedRvas.begin(), gMercProbeCapturedRvas.end(), r) == gMercProbeCapturedRvas.end()) {
				gMercProbeCapturedRvas.push_back(r);
			}
		}
	}
}

static D2RL::Network::ClientCommandOutcome __cdecl OnWrapMercProbe0x52(
	const D2RL::PluginContext* ctx,
	const D2RL::Network::ClientCommandRequest* req,
	void*) noexcept
{
	if (req && req->bytes && req->size >= 1) {
		char hex[96] = {};
		size_t pos = 0;
		const uint32_t n = std::min<uint32_t>(req->size, 24u);
		for (uint32_t i = 0; i < n && pos + 4 < sizeof(hex); ++i) {
			pos += static_cast<size_t>(std::snprintf(hex + pos, sizeof(hex) - pos, "%02x ", req->bytes[i]));
		}
		uint32_t npcGuid = 0, mercId = 0, mercSeed = 0;
		if (req->size >= 5)  std::memcpy(&npcGuid,  req->bytes + 1, 4);
		if (req->size >= 9)  std::memcpy(&mercId,   req->bytes + 5, 4);
		if (req->size >= 13) std::memcpy(&mercSeed, req->bytes + 9, 4);
		uint32_t npcClass = 0;
		if (gLastGame && gBase && npcGuid != 0) {
			auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
			void* npc = findUnit(gLastGame, 1u, npcGuid);
			if (npc) SafeReadU32(reinterpret_cast<const uint8_t*>(npc) + 0x04, &npcClass);
		}
		LogLine("[MercProbe] LIVE C2S 0x52 size=%u npcGuid=%u(class=%u) mercId=%u mercSeed=0x%08x bytes=[%s]",
			req->size, npcGuid, npcClass, mercId, mercSeed, hex);
	}
	{
		std::lock_guard<std::mutex> lk(gMercProbeRvaMutex);
		gMercProbeCapturedRvas.clear();
	}
	gMercProbeStacksLogged.store(0, std::memory_order_relaxed);
	gMercProbe0x52Active.store(true, std::memory_order_release);
	if (req && req->callNext) (void)req->callNext(req);
	gMercProbe0x52Active.store(false, std::memory_order_release);

	// Dump function starts & hex for up to 5 unique D2Game return RVAs captured inside 0x52
	std::vector<uint32_t> rvas;
	{
		std::lock_guard<std::mutex> lk(gMercProbeRvaMutex);
		rvas = gMercProbeCapturedRvas;
	}
	uint32_t dumped = 0;
	for (uint32_t retRva : rvas) {
		if (retRva == 0x51a1c8u) continue; // known outer packet dispatcher
		const uint32_t fStart = MercProbeFindFuncStart(retRva);
		LogLine("[MercProbe] Frame#%u ret=D2R+0x%06x -> funcStart=D2R+0x%06x", dumped, retRva, fStart);
		char lbl[32];
		std::snprintf(lbl, sizeof(lbl), "Fn%u", dumped);
		MercProbeDumpHexRva(lbl, fStart, 0x160u);
		if (++dumped >= 5u) break;
	}
	if (gChatCommands && gChatCommands->postLocalLine) {
		char msg[180];
		std::snprintf(msg, sizeof(msg),
			"[Castalia Probe] Captured C2S 0x52 (%u stat stacks, %u D2Game funcs dumped)! Ready to read log.",
			gMercProbeStacksLogged.load(std::memory_order_relaxed), dumped);
		gChatCommands->postLocalLine(ctx, msg);
	}
	return D2RL::Network::ClientCommandOutcome::PassThrough;
}

static void __cdecl OnProbeMercCommand(const D2RL::PluginContext* ctx, const char* /*arguments*/, void* /*userData*/) noexcept {
	// Dump tail of verified D2Game::ResurrectMerc (0x53eef0) covering 0x53f040..0x53f180
	MercProbeDumpHexRva("ResMercTail", 0x53f040u, 0x140u);
	bool armed = false;
	if (gNetSvc && gNetSvc->wrapClientCommand && gMercProbe0x52Handle == D2RL::Network::InvalidClientCommandWrapperHandle) {
		D2RL::Network::ClientCommandWrapperRegistration wreg{};
		wreg.structSize = sizeof(wreg);
		wreg.opcode     = 0x52u;
		wreg.callback   = &OnWrapMercProbe0x52;
		const auto wr = gNetSvc->wrapClientCommand(ctx, &wreg, &gMercProbe0x52Handle);
		armed = (wr == D2RL::Network::Result::Success);
		LogLine("[MercProbe] wrapClientCommand(0x52) res=%u handle=%llu",
			static_cast<unsigned>(wr), static_cast<unsigned long long>(gMercProbe0x52Handle));
	} else if (gMercProbe0x52Handle != D2RL::Network::InvalidClientCommandWrapperHandle) {
		armed = true;
	}
	if (gChatCommands && gChatCommands->reply) {
		char msg[200];
		std::snprintf(msg, sizeof(msg),
			"[Castalia Probe] C2S 0x52 call-stack trap %s. Click RESURRECT on your merc at Kashya/Greiz now!",
			armed ? "ARMED" : "UNAVAILABLE");
		gChatCommands->reply(ctx, msg);
	}
}

enum class MercReviveResult {
	Success,
	AlreadyAlive,
	NoMerc,
	TooWeak,
	InvalidState,
};

static uint32_t gTotemTxtFileNo[3] = { 0u, 0u, 0u }; // me1, me2, me3
static D2RL::Network::ClientCommandWrapperHandle gUseItem0x26Handle = D2RL::Network::InvalidClientCommandWrapperHandle;

static uint32_t CountCodedTsvRows(const std::string& path, const char* findCode, uint32_t* outIndex) {
	std::ifstream ifs(path);
	if (!ifs.is_open()) return 0u;
	std::string header;
	if (!std::getline(ifs, header)) return 0u;
	// Locate the "code" column index
	int codeCol = -1;
	{
		size_t start = 0;
		int col = 0;
		while (start <= header.size()) {
			size_t tab = header.find('\t', start);
			std::string field = (tab == std::string::npos) ? header.substr(start) : header.substr(start, tab - start);
			while (!field.empty() && (field.back() == '\r' || field.back() == '\n' || field.back() == ' ')) field.pop_back();
			if (field == "code") { codeCol = col; break; }
			if (tab == std::string::npos) break;
			start = tab + 1;
			++col;
		}
	}
	if (codeCol < 0) return 0u;
	uint32_t count = 0u;
	std::string line;
	while (std::getline(ifs, line)) {
		if (line.empty()) continue;
		size_t start = 0;
		int col = 0;
		std::string codeVal;
		while (start <= line.size()) {
			size_t tab = line.find('\t', start);
			if (col == codeCol) {
				codeVal = (tab == std::string::npos) ? line.substr(start) : line.substr(start, tab - start);
				while (!codeVal.empty() && (codeVal.back() == '\r' || codeVal.back() == '\n' || codeVal.back() == ' ')) codeVal.pop_back();
				break;
			}
			if (tab == std::string::npos) break;
			start = tab + 1;
			++col;
		}
		if (codeVal.empty()) continue;
		if (findCode && outIndex && codeVal == findCode) {
			*outIndex = count;
		}
		++count;
	}
	return count;
}

static void ResolveSoulTotemTxtFileNos() {
	// Derive mods/<modName>/<modName>.mpq/data/global/excel/ from GetModD2RLoaderDir()
	std::string dir = castalia::GetModD2RLoaderDir();
	for (char& ch : dir) if (ch == '\\') ch = '/';
	while (!dir.empty() && dir.back() == '/') dir.pop_back();
	const size_t slash = dir.rfind('/');
	if (slash == std::string::npos) return;
	const std::string modDir = dir.substr(0, slash); // .../mods/<modName>
	const size_t slash2 = modDir.rfind('/');
	if (slash2 == std::string::npos) return;
	const std::string modName = modDir.substr(slash2 + 1);
	const std::string excelDir = modDir + "/" + modName + ".mpq/data/global/excel/";

	const uint32_t wCnt = CountCodedTsvRows(excelDir + "weapons.txt", nullptr, nullptr);
	const uint32_t aCnt = CountCodedTsvRows(excelDir + "armor.txt", nullptr, nullptr);
	uint32_t i1 = 0xFFFFFFFFu, i2 = 0xFFFFFFFFu, i3 = 0xFFFFFFFFu;
	CountCodedTsvRows(excelDir + "misc.txt", "me1", &i1);
	CountCodedTsvRows(excelDir + "misc.txt", "me2", &i2);
	CountCodedTsvRows(excelDir + "misc.txt", "me3", &i3);
	const uint32_t base = wCnt + aCnt;
	gTotemTxtFileNo[0] = (i1 != 0xFFFFFFFFu) ? (base + i1) : 0u;
	gTotemTxtFileNo[1] = (i2 != 0xFFFFFFFFu) ? (base + i2) : 0u;
	gTotemTxtFileNo[2] = (i3 != 0xFFFFFFFFu) ? (base + i3) : 0u;
	LogLine("[MercRevive] Resolved Soul Totem txtFileNo: me1=%u me2=%u me3=%u (w=%u a=%u)",
		gTotemTxtFileNo[0], gTotemTxtFileNo[1], gTotemTxtFileNo[2], wCnt, aCnt);
}

static MercReviveResult ReviveMercInField(Game* game, Unit* player, int maxMercLvl, int* outMercLvl = nullptr) noexcept {
	if (!game || !player || !gBase) return MercReviveResult::InvalidState;
	using FindPetFn          = Unit*   (__fastcall*)(Game*, Unit*, uint32_t, uint32_t);
	using SetUnitFlagFn      = void    (__fastcall*)(Unit*, uint32_t, uint32_t);
	using SetUnitModeFn      = void    (__fastcall*)(Unit*, uint32_t);
	using GetMaxHpFn         = int32_t (__fastcall*)(Unit*);
	using SetUnitStatFn      = void    (__fastcall*)(Unit*, uint32_t, int32_t, uint16_t);
	using PlaceRevivedMercFn = void    (__fastcall*)(Game*, Unit*, Unit*);
	using GetPlayerClientFn  = void*   (__fastcall*)(Unit*);
	using SendMercRefreshFn  = void    (__fastcall*)(void*, uint16_t, uint32_t);

	auto findPet          = reinterpret_cast<FindPetFn>(gBase + kRvaFindPet);
	auto setUnitFlag      = reinterpret_cast<SetUnitFlagFn>(gBase + kRvaSetUnitFlag);
	auto setUnitMode      = reinterpret_cast<SetUnitModeFn>(gBase + kRvaSetUnitMode);
	auto getMaxHp         = reinterpret_cast<GetMaxHpFn>(gBase + kRvaGetMaxHp);
	auto setUnitStat      = reinterpret_cast<SetUnitStatFn>(gBase + kRvaSetUnitStat);
	auto placeRevivedMerc = reinterpret_cast<PlaceRevivedMercFn>(gBase + kRvaPlaceRevivedMerc);
	auto getPlayerClient  = reinterpret_cast<GetPlayerClientFn>(gBase + kRvaGetPlayerClient);
	auto sendMercRefresh  = reinterpret_cast<SendMercRefreshFn>(gBase + kRvaSendMercRefresh);

	if (findPet(game, player, 7u, 0u) != nullptr) return MercReviveResult::AlreadyAlive;
	Unit* deadMerc = findPet(game, player, 7u, 1u);
	if (!deadMerc) return MercReviveResult::NoMerc;

	int mercLvl = 1;
	if (gStatSvc && gStatSvc->readUnitStat && gCtx) {
		int32_t lvl = 0;
		if (gStatSvc->readUnitStat(gCtx, deadMerc, 12u, 0u, D2RL::Stats::ValueKind::Base, &lvl) == D2RL::Stats::Result::Success && lvl > 0) {
			mercLvl = static_cast<int>(lvl);
		}
	}
	if (outMercLvl) *outMercLvl = mercLvl;
	if (maxMercLvl > 0 && mercLvl > maxMercLvl) {
		return MercReviveResult::TooWeak;
	}

	setUnitFlag(deadMerc, 0x10000u, 0u);              // clear UNITFLAG_DEAD
	setUnitMode(deadMerc, 1u);                        // MONMODE_NEUTRAL
	const int32_t maxHp = getMaxHp(deadMerc);
	setUnitStat(deadMerc, 6u, maxHp, 0u);             // STAT_HITPOINTS = maxHp
	placeRevivedMerc(game, player, deadMerc);         // spawn at player's room & attach pet
	if (void* pClient = getPlayerClient(player)) {
		sendMercRefresh(pClient, 0xFFFFu, 0u);        // refresh client merc portrait/UI
	}
	LogLine("[MercRevive] Revived deadMerc=%p (lvl=%d) for player=%p (maxHp=%d)", deadMerc, mercLvl, player, maxHp);
	return MercReviveResult::Success;
}

static void __cdecl PlayTotemSoulChimeUiCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gSoundSvc || !gSoundSvc->playSound) return;
	D2RL::Sounds::SoundRequest req{};
	req.structSize = D2RL::Sounds::SoundRequestSize;
	req.kind       = D2RL::Sounds::SoundKind::Name;
	req.soundId    = 0u;
	req.voice      = D2RL::Sounds::ClassVoice::Impossible;
	req.name       = "paladin_redeemed_soul";
	req.source     = 0u;
	req.volume     = 1.0f;
	req.reserved   = 0u;
	(void)gSoundSvc->playSound(ctx, &req, nullptr);
}

static void __cdecl PlayTotemBreakSfxUiCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gSoundSvc || !gSoundSvc->playSound) return;
	D2RL::Sounds::SoundRequest req{};
	req.structSize = D2RL::Sounds::SoundRequestSize;
	req.kind       = D2RL::Sounds::SoundKind::Name;
	req.soundId    = 0u;
	req.voice      = D2RL::Sounds::ClassVoice::Impossible;
	req.name       = "object_wood_break_1";
	req.source     = 0u;
	req.volume     = 0.80f;
	req.reserved   = 0u;
	(void)gSoundSvc->playSound(ctx, &req, nullptr);
	// Layer Redemption corpse-clear soul chime ~200ms after the totem snaps
	std::thread([]() {
		Sleep(200);
		if (gWatchdogRunning.load(std::memory_order_relaxed) &&
			gCtx && gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
			gThreadSvc->runOnUiThread(gCtx, &PlayTotemSoulChimeUiCb, nullptr);
		}
	}).detach();
}

static void __cdecl PlayTotemImpossibleVoiceUiCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gSoundSvc || !gSoundSvc->playSound) return;
	D2RL::Sounds::SoundRequest req{};
	req.structSize = D2RL::Sounds::SoundRequestSize;
	req.kind       = D2RL::Sounds::SoundKind::ClassVoice;
	req.soundId    = 0u;
	req.voice      = D2RL::Sounds::ClassVoice::Impossible;
	req.name       = nullptr;
	req.source     = 0u;
	req.volume     = 1.0f;
	req.reserved   = 0u;
	(void)gSoundSvc->playSound(ctx, &req, nullptr);
}

static bool IsTownLevelId(int lvl) noexcept {
	return lvl == 1 || lvl == 40 || lvl == 75 || lvl == 103 || lvl == 109;
}

struct TotemDestroyMatch {
	uint32_t         wantGuid   = 0u;
	uint32_t         wantCode   = 0u;
	D2RL::ItemHandle found      = D2RL::InvalidItemHandle;
};

static D2RL::Inventory::IterationAction __cdecl FindTotemByGuidCb(
	const D2RL::PluginContext* /*ctx*/,
	const D2RL::Items::ItemInfo* info,
	void* userData
) noexcept {
	if (!info || !userData) return D2RL::Inventory::IterationAction::Continue;
	auto* m = static_cast<TotemDestroyMatch*>(userData);
	if (info->handle != D2RL::InvalidItemHandle &&
		info->code == m->wantCode &&
		info->runtimeId == m->wantGuid) {
		m->found = info->handle;
		return D2RL::Inventory::IterationAction::Stop;
	}
	return D2RL::Inventory::IterationAction::Continue;
}

static bool DestroyConsumedTotem(const D2RL::PluginContext* ctx, uint32_t itemGuid, uint32_t wantCode) noexcept {
	if (!ctx || !gInvSvc || !gInvSvc->forEachInventoryItem || !gItemSvc || !gItemSvc->destroyItem) return false;
	auto tryPlayer = [&](D2RL::PlayerHandle hPlayer) -> bool {
		if (hPlayer == D2RL::InvalidPlayerHandle) return false;
		TotemDestroyMatch m{ itemGuid, wantCode, D2RL::InvalidItemHandle };
		gInvSvc->forEachInventoryItem(ctx, hPlayer, nullptr, &FindTotemByGuidCb, &m);
		if (m.found != D2RL::InvalidItemHandle) {
			const auto rc = gItemSvc->destroyItem(ctx, hPlayer, m.found, D2RL::Items::SocketedItemPolicy::DestroyContents);
			LogLine("[MercRevive] destroyItem(guid=%u, handle=%llu) rc=%u",
				itemGuid, (unsigned long long)m.found, static_cast<unsigned>(rc));
			return rc == D2RL::Items::Result::Success;
		}
		return false;
	};
	if (gInvSvc->getLocalPlayer) {
		D2RL::PlayerHandle hLocal = D2RL::InvalidPlayerHandle;
		if (gInvSvc->getLocalPlayer(ctx, &hLocal) == D2RL::Inventory::Result::Success && tryPlayer(hLocal)) {
			return true;
		}
	}
	if (gNetSvc && gNetSvc->getPeerPlayer && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
		std::vector<D2RL::Network::PeerHandle> peers;
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
		}
		for (auto peer : peers) {
			D2RL::PlayerHandle hPeer = D2RL::InvalidPlayerHandle;
			if (gNetSvc->getPeerPlayer(ctx, gCoreNetChan, peer, &hPeer) == D2RL::Network::Result::Success && tryPlayer(hPeer)) {
				return true;
			}
		}
	}
	return false;
}

static D2RL::Network::ClientCommandOutcome __cdecl OnWrapUseItem0x26(
	const D2RL::PluginContext* ctx,
	const D2RL::Network::ClientCommandRequest* req,
	void*) noexcept
{
	if (!ctx || !req || !req->bytes || req->size < 14u || !gLastGame || !gBase || gTotemTxtFileNo[0] == 0u) {
		if (req && req->callNext) (void)req->callNext(req);
		return D2RL::Network::ClientCommandOutcome::PassThrough;
	}
	uint32_t itemGuid = 0;
	std::memcpy(&itemGuid, req->bytes + 10, sizeof(itemGuid));
	if (itemGuid == 0u) {
		if (req->callNext) (void)req->callNext(req);
		return D2RL::Network::ClientCommandOutcome::PassThrough;
	}
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* item = findUnit(gLastGame, 4u /*UNIT_ITEM*/, itemGuid);
	if (!item) {
		if (req->callNext) (void)req->callNext(req);
		return D2RL::Network::ClientCommandOutcome::PassThrough;
	}
	uint32_t txtFileNo = 0;
	SafeReadU32(reinterpret_cast<const uint8_t*>(item) + 0x04, &txtFileNo);
	int tier = 0;
	if (txtFileNo == gTotemTxtFileNo[0]) tier = 1;
	else if (txtFileNo == gTotemTxtFileNo[1]) tier = 2;
	else if (txtFileNo == gTotemTxtFileNo[2]) tier = 3;
	if (tier == 0) {
		if (req->callNext) (void)req->callNext(req);
		return D2RL::Network::ClientCommandOutcome::PassThrough;
	}

	// Find the exact owning player (supports Solo Host + all Co-Op Joiners via clientId)
	auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
	using GetPlayerClientFn = void* (__fastcall*)(Unit*);
	struct MatchPlayerCtx {
		uint32_t          wantClientId;
		GetPlayerClientFn getClient;
		Unit*             matched  = nullptr;
		Unit*             first    = nullptr;
		int               total    = 0;
	} mctx{ req->clientId, reinterpret_cast<GetPlayerClientFn>(gBase + kRvaGetPlayerClient) };
	iterPlayers(gLastGame, [](Game*, Unit* p, void* ud) {
		auto* c = static_cast<MatchPlayerCtx*>(ud);
		if (!p) return;
		++c->total;
		if (!c->first) c->first = p;
		if (!c->matched && c->wantClientId != D2RL::Network::InvalidClientCommandClientId && c->getClient) {
			if (void* pc = c->getClient(p)) {
				uint32_t cid = 0xFFFFFFFFu;
				if (SafeReadU32(pc, &cid) && cid == c->wantClientId) {
					c->matched = p;
				}
			}
		}
	}, &mctx);
	Unit* owner = mctx.matched ? mctx.matched : ((mctx.total == 1) ? mctx.first : nullptr);
	static constexpr int kTierMaxLvl[4] = { 0, 30, 60, 99 };
	bool inTown = false;
	if (owner && gBase) {
		auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		if (Room* rm = unitRoom(owner)) {
			inTown = IsTownLevelId(roomLevel(rm));
		}
	}
	int mercLvl = 0;
	const auto res = inTown ? MercReviveResult::InvalidState : ReviveMercInField(gLastGame, owner, kTierMaxLvl[tier], &mercLvl);

	if (res == MercReviveResult::Success) {
		static constexpr uint32_t kTotemCodes[4] = {
			0u,
			D2RL::Items::MakeItemCode("me1"),
			D2RL::Items::MakeItemCode("me2"),
			D2RL::Items::MakeItemCode("me3"),
		};
		const bool destroyed = DestroyConsumedTotem(ctx, itemGuid, kTotemCodes[tier]);
		LogLine("[MercRevive] Soul Totem tier=%d consumed=%d by clientId=%u (mercLvl=%d)",
			tier, destroyed ? 1 : 0, req->clientId, mercLvl);
		// Play crisp wood snap (0.80 vol) layered with Redemption soul chime (+200ms)
		if (gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
			gThreadSvc->runOnUiThread(ctx, &PlayTotemBreakSfxUiCb, nullptr);
		}
		if (gNetSvc && gNetSvc->sendToClient && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
			std::vector<D2RL::Network::PeerHandle> peers;
			{
				std::lock_guard<std::mutex> lk(gPeerTrackMutex);
				for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
			}
			for (auto peer : peers) {
				gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 13, nullptr, 0);
			}
		}
		return D2RL::Network::ClientCommandOutcome::Done;
	}

	// Refuse without consuming the Soul Totem: diegetic "I can't" class voice line, zero chat spam.
	if (owner == mctx.first) {
		if (gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
			gThreadSvc->runOnUiThread(ctx, &PlayTotemImpossibleVoiceUiCb, nullptr);
		}
	} else if (owner && gNetSvc && gNetSvc->sendToClient && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
		uint32_t ownerGuid = 0;
		SafeReadU32(reinterpret_cast<const uint8_t*>(owner) + 0x08, &ownerGuid);
		D2RL::Network::PeerHandle targetPeer = D2RL::Network::InvalidPeerHandle;
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			for (const auto& kv : gConnectedPeers) {
				if (kv.second == ownerGuid && ownerGuid != 0u) { targetPeer = kv.first; break; }
			}
		}
		if (targetPeer != D2RL::Network::InvalidPeerHandle) {
			gNetSvc->sendToClient(ctx, gCoreNetChan, targetPeer, 14, nullptr, 0);
		}
	}
	return D2RL::Network::ClientCommandOutcome::Done;
}

static void __cdecl OnReloadArchetypesCommand(const D2RL::PluginContext* ctx, const char* /*arguments*/, void* /*userData*/) noexcept {
	const bool ok = LoadArchetypeBalanceConfig();
	if (gThreadSvc && gThreadSvc->runOnGameThread) {
		gThreadSvc->runOnGameThread(ctx, &RefreshAllActiveArchetypeUnitsCb, nullptr);
	}
	if (gChatCommands && gChatCommands->reply) {
		gChatCommands->reply(ctx, ok
			? "[Castalia] Reloaded castalia-archetypes.json & refreshed active monsters!"
			: "[Castalia] castalia-archetypes.json not found; using defaults.");
	}
}

static std::string gSettingsJsonPath;
static FILETIME    gSettingsLastWrite{};
static int32_t     gCachedOfflinePlayersX = 1;

static std::string ResolveModSettingsJsonPath() {
	char userProfile[MAX_PATH]{};
	const DWORD len = GetEnvironmentVariableA("USERPROFILE", userProfile, MAX_PATH);
	if (len == 0 || len >= MAX_PATH) return {};

	// Extract mod folder name from ".../mods/<modName>/d2rloader"
	std::string dir = castalia::GetModD2RLoaderDir();
	for (char& ch : dir) if (ch == '\\') ch = '/';
	while (!dir.empty() && dir.back() == '/') dir.pop_back();
	std::string modName;
	const size_t lastSlash = dir.rfind('/');
	if (lastSlash != std::string::npos) {
		const std::string parent = dir.substr(0, lastSlash);
		const size_t parentSlash = parent.rfind('/');
		if (parentSlash != std::string::npos) {
			modName = parent.substr(parentSlash + 1);
		}
	}

	const std::string base = std::string(userProfile) + "\\Saved Games\\Diablo II Resurrected";
	if (!modName.empty()) {
		const std::string modSettings = base + "\\mods\\" + modName + "\\Settings.json";
		if (GetFileAttributesA(modSettings.c_str()) != INVALID_FILE_ATTRIBUTES) {
			return modSettings;
		}
	}
	return base + "\\Settings.json";
}

static int32_t PollOfflineDifficultyScaling() noexcept {
	if (gSettingsJsonPath.empty()) {
		gSettingsJsonPath = ResolveModSettingsJsonPath();
		if (gSettingsJsonPath.empty()) return gCachedOfflinePlayersX;
	}
	WIN32_FILE_ATTRIBUTE_DATA fad{};
	if (!GetFileAttributesExA(gSettingsJsonPath.c_str(), GetFileExInfoStandard, &fad)) {
		return gCachedOfflinePlayersX;
	}
	if (fad.ftLastWriteTime.dwLowDateTime == gSettingsLastWrite.dwLowDateTime &&
		fad.ftLastWriteTime.dwHighDateTime == gSettingsLastWrite.dwHighDateTime) {
		return gCachedOfflinePlayersX;
	}
	std::ifstream ifs(gSettingsJsonPath);
	if (!ifs.is_open()) return gCachedOfflinePlayersX;
	std::string raw((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
	gSettingsLastWrite = fad.ftLastWriteTime;

	int32_t val = gCachedOfflinePlayersX;
	if (ParseJsonIntInBlock(raw, "Offline Difficulty Scaling", val)) {
		gCachedOfflinePlayersX = std::clamp(val, 1, 8);
	}
	return gCachedOfflinePlayersX;
}

static D2RL::Input::ActionResult __cdecl OnSortHotkeyAction(
	const D2RL::PluginContext* ctx,
	const D2RL::Input::ActionEvent* ev,
	void* /*userData*/
) noexcept {
	if (!ev || ev->kind != D2RL::Input::ActionEventKind::Pressed) {
		return D2RL::Input::ActionResult::Ignored;
	}
	TriggerLocalInventorySort(ctx);
	return D2RL::Input::ActionResult::Handled;
}

static D2RL::SharedEvents::UiMessageAction __cdecl OnCastaliaUiMessage(
	const D2RL::PluginContext* ctx,
	const D2RL::SharedEvents::UiMessageEvent* ev,
	void* /*userData*/
) noexcept {
	if (ev && ev->command &&
		(std::strcmp(ev->command, "CastaliaSort") == 0 ||
		 (ev->target && std::strcmp(ev->target, "CastaliaSort") == 0 && std::strcmp(ev->command, "Click") == 0))) {
		LogLine("[CastaliaSort] UI button clicked (target=%s cmd=%s)",
			ev->target ? ev->target : "?", ev->command ? ev->command : "?");
		TriggerLocalInventorySort(ctx);
		return D2RL::SharedEvents::UiMessageAction::Consume;
	}
	return D2RL::SharedEvents::UiMessageAction::Continue;
}

static void __cdecl WireSortButtonOnUiThreadCb(const D2RL::PluginContext* ctx, void* /*ud*/) noexcept {
	if (!ctx || !gWidgetSvc || !gWidgetSvc->findPanel || !gWidgetSvc->findWidget) return;
	if (!D2RL::HasWidgetServiceField(gWidgetSvc, D2RL::WidgetServiceSetWidgetEventMessageFieldEnd) ||
		!gWidgetSvc->setWidgetEventMessage) {
		return;
	}
	D2RL::Widgets::WidgetHandle invPanel = D2RL::Widgets::InvalidHandle;
	if (gWidgetSvc->findPanel(ctx, "PlayerInventoryExpansionLayout", &invPanel) != D2RL::Widgets::Result::Success ||
		invPanel == D2RL::Widgets::InvalidHandle) {
		gWiredSortBtn = D2RL::Widgets::InvalidHandle;
		return;
	}
	D2RL::Widgets::WidgetHandle btn = D2RL::Widgets::InvalidHandle;
	if (gWidgetSvc->findWidget(ctx, invPanel, "castalia_sort_btn", &btn) != D2RL::Widgets::Result::Success ||
		btn == D2RL::Widgets::InvalidHandle) {
		gWiredSortBtn = D2RL::Widgets::InvalidHandle;
		return;
	}
	if (btn != gWiredSortBtn || gSortBtnNeedsRewire.load(std::memory_order_acquire)) {
		const auto rc = gWidgetSvc->setWidgetEventMessage(ctx, btn, D2RL::Widgets::EventKind::Click, "CastaliaSort", "Click");
		if (rc == D2RL::Widgets::Result::Success) {
			gWiredSortBtn = btn;
			gSortBtnNeedsRewire.store(false, std::memory_order_release);
			LogLine("[CastaliaSort] Wired castalia_sort_btn click message (handle=%llu)", (unsigned long long)btn);
		}
	}
}

static auto __cdecl OnConsoleSortCommand(D2R::Game::Client* /*client*/, const D2RL::ConsoleCommandContext* /*cmd*/, void* /*userData*/) noexcept -> D2RL::ConsoleCommandResult {
	TriggerLocalInventorySort(gCtx);
	return D2RL::ConsoleCommandResult::Handled;
}

static void __cdecl OnCoreNetHostMessage(
	const D2RL::PluginContext* ctx,
	D2RL::Network::ChannelHandle /*channel*/,
	D2RL::Network::PeerHandle peer,
	uint16_t messageId,
	const void* data,
	uint32_t size,
	void* /*userData*/
) noexcept {
	if (messageId == 11 && data && size == sizeof(CastaliaPingPacket)) {
		if (ctx && gNetSvc && gNetSvc->sendToClient && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
			gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 11u, data, size);
		}
		return;
	}
	if (messageId == 1) {
		RegisterConnectedPeer(peer, 0);
		LogLine("[CastaliaCore] Host received respawn rearm request from peer=%llu", (unsigned long long)peer);
		std::lock_guard<std::mutex> lk(gPeerRearmMutex);
		gPendingPeerRearms.push_back({ peer, gTickCount + 10 });
	} else if (messageId == 2 && data && size > 0 && size <= 4096) {
		RegisterConnectedPeer(peer, 0);
		std::string json(static_cast<const char*>(data), static_cast<size_t>(size));
		LogLine("[CastaliaStarter] Host received starter kit (%u bytes) from peer=%llu", size, (unsigned long long)peer);
		std::lock_guard<std::mutex> lk(gStarterMutex);
		gPendingPeerStarters.push_back({ peer, std::move(json), 0u, gTickCount + 10 });
	} else if (messageId == 4) {
		uint32_t peerGuid = 0;
		if (data && size >= sizeof(uint32_t)) {
			std::memcpy(&peerGuid, data, sizeof(uint32_t));
		}
		RegisterConnectedPeer(peer, peerGuid);
		LogLine("[CastaliaStarter] Host received fresh-char check (guid=%u) from peer=%llu", peerGuid, (unsigned long long)peer);
		std::lock_guard<std::mutex> lk(gStarterMutex);
		gPendingPeerStarters.push_back({ peer, std::string(), peerGuid, gTickCount + 12 });
	} else if (messageId == 5 && data && size >= sizeof(uint32_t)) {
		uint32_t peerGuid = 0;
		std::memcpy(&peerGuid, data, sizeof(uint32_t));
		RegisterConnectedPeer(peer, peerGuid);
		LogLine("[CastaliaCore] Host registered peer=%llu guid=%u for Co-Op sync", (unsigned long long)peer, peerGuid);
	} else if (messageId == 6 && size <= 4096) {
		std::string iniText;
		if (data && size > 0) {
			iniText.assign(static_cast<const char*>(data), static_cast<size_t>(size));
		}
		LogLine("[CastaliaSort] Host received sort request (%u bytes) from peer=%llu", size, (unsigned long long)peer);
		if (gCtx && gThreadSvc && gThreadSvc->runOnGameThread) {
			struct PeerSortTask {
				D2RL::Network::PeerHandle peer;
				std::string iniText;
			};
			auto* task = new PeerSortTask{ peer, std::move(iniText) };
			auto rc = gThreadSvc->runOnGameThread(gCtx, [](const D2RL::PluginContext* ctx, void* ud) noexcept {
				std::unique_ptr<PeerSortTask> t(static_cast<PeerSortTask*>(ud));
				if (!t || !ctx || !gNetSvc || !gNetSvc->getPeerPlayer) return;
				D2RL::PlayerHandle p = D2RL::InvalidPlayerHandle;
				if (gCoreNetChan == D2RL::Network::InvalidChannelHandle ||
					gNetSvc->getPeerPlayer(ctx, gCoreNetChan, t->peer, &p) != D2RL::Network::Result::Success ||
					p == D2RL::InvalidPlayerHandle) {
					LogLine("[CastaliaSort] getPeerPlayer(peer=%llu) failed", (unsigned long long)t->peer);
					return;
				}
				ExecuteInventorySortForPlayer(ctx, p, t->iniText, "peer");
			}, task);
			if (rc != D2RL::Threads::Result::Success) delete task;
		}
	}
}

static void __cdecl PlayArmorBreakSfxUiCb(const D2RL::PluginContext* ctx, void* userData) noexcept;

struct CastaliaChargeSyncPacket {
	uint32_t itemGuid;
	uint32_t layer;
	int32_t  oldVal;
	int32_t  newVal;
};

static void ScheduleClientChargeSync(const D2RL::PluginContext* ctx, const CastaliaChargeSyncPacket& pkt) noexcept;

static void __cdecl OnCoreNetClientMessage(
	const D2RL::PluginContext* ctx,
	D2RL::Network::ChannelHandle /*channel*/,
	uint16_t messageId,
	const void* data,
	uint32_t size,
	void* /*userData*/
) noexcept {
	if (messageId == 3) {
		std::string path;
		{
			std::lock_guard<std::mutex> lk(gStarterMutex);
			path.swap(gPendingJoinerSidecarPath);
		}
		if (!path.empty()) {
			std::remove(path.c_str());
			LogLine("[CastaliaStarter] Joiner received ACK -> deleted starter sidecar: %s", path.c_str());
		}
	} else if (messageId == 6 && data && size == sizeof(CastaliaBuffSyncPacket)) {
		CastaliaBuffSyncPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		ApplyJoinerBuffSync(ctx, pkt);
	} else if (messageId == 7 && data && size == sizeof(CastaliaUniqueSyncPacket)) {
		CastaliaUniqueSyncPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		if (pkt.unitId != 0 && pkt.archetype >= 1 && pkt.archetype <= CastaliaUnique::kArchetypeCount) {
			std::lock_guard<std::mutex> lk(gUniqueArchMutex);
			gUniqueArchMap[pkt.unitId] = UniqueArchetypeState{
				static_cast<CastaliaUnique::Archetype>(pkt.archetype),
				(pkt.pad[1] <= CastaliaUnique::kArchetypeCount)
					? static_cast<CastaliaUnique::Archetype>(pkt.pad[1])
					: CastaliaUnique::Archetype::None,
				std::min<uint8_t>(pkt.diff, 2u),
				pkt.mlvl,
				pkt.classId,
				pkt.pad[0],
				gTickCount
			};
			if (pkt.activePlayers >= 1 && pkt.activePlayers <= 8) {
				gActivePlayerCount.store(pkt.activePlayers, std::memory_order_relaxed);
			}
		}
	} else if (messageId == 8 && data && size == sizeof(CastaliaMonResSyncPacket)) {
		CastaliaMonResSyncPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		if (pkt.unitId != 0 && (pkt.flags & 1u) != 0) {
			LiveMonResEntry entry{};
			entry.classId = pkt.classId;
			for (int i = 0; i < 6; ++i) entry.resSteps[i] = pkt.resSteps[i];
			entry.enraged = pkt.enraged;
			std::lock_guard<std::mutex> lk(gUniqueArchMutex);
			gLiveMonResMap[pkt.unitId] = entry;
		}
	} else if (messageId == 9 && gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
		gThreadSvc->runOnUiThread(ctx, &PlayArmorBreakSfxUiCb, nullptr);
	} else if (messageId == 10 && data && size == sizeof(CastaliaFatigueSyncPacket)) {
		CastaliaFatigueSyncPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		ApplyJoinerFatigueSync(ctx, pkt);
	} else if (messageId == 11 && data && size == sizeof(CastaliaPingPacket)) {
		CastaliaPingPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		HandleJoinerPingReply(pkt);
	} else if (messageId == 12 && data && size == sizeof(CastaliaChargeSyncPacket)) {
		CastaliaChargeSyncPacket pkt{};
		std::memcpy(&pkt, data, sizeof(pkt));
		ScheduleClientChargeSync(ctx, pkt);
	} else if (messageId == 13 && gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
		gThreadSvc->runOnUiThread(ctx, &PlayTotemBreakSfxUiCb, nullptr);
	} else if (messageId == 14 && gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
		gThreadSvc->runOnUiThread(ctx, &PlayTotemImpossibleVoiceUiCb, nullptr);
	}
}

static void SendPendingJoinerStarterToHost(const D2RL::PluginContext* ctx) {
	if (!gNetSvc || !gNetSvc->sendToHost || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	// Only Joiners (no local server game) send starter kits over the network; Host handles itself locally.
	if (gLastGame != nullptr) return;
	const std::string sel = ReadLaunchIntentSelectedChar();
	const std::string path = StarterSidecarPathFor(sel);
	const std::string json = path.empty() ? std::string() : ReadTextFileSmall(path);
	if (!json.empty() && json.size() <= 4096) {
		{
			std::lock_guard<std::mutex> lk(gStarterMutex);
			gPendingJoinerSidecarPath = path;
		}
		auto sr = gNetSvc->sendToHost(ctx, gCoreNetChan, 2, json.data(), static_cast<uint32_t>(json.size()));
		LogLine("[CastaliaStarter] Joiner sent starter sidecar (%zu bytes) to host rc=%u", json.size(), static_cast<uint32_t>(sr));
	} else {
		uint32_t pid = gLocalJoinerPlayerId;
		auto sr = gNetSvc->sendToHost(ctx, gCoreNetChan, 4, &pid, static_cast<uint32_t>(sizeof(pid)));
		LogLine("[CastaliaStarter] Joiner sent fresh-char check (guid=%u) to host rc=%u", pid, static_cast<uint32_t>(sr));
	}
}

static void __cdecl OnCoreNetConnectionState(
	const D2RL::PluginContext* ctx,
	const D2RL::Network::ConnectionEvent* event,
	void* /*userData*/
) noexcept {
	if (!event) return;
	const bool connected = (event->state == D2RL::Network::ConnectionState::Connected);
	gCoreNetConnected.store(connected, std::memory_order_relaxed);
	ResetPingStats();
	gSortBtnNeedsRewire.store(true, std::memory_order_release);
	LogLine("[CastaliaCore] Net channel state=%u reason=%u",
		static_cast<unsigned>(event->state), static_cast<unsigned>(event->reason));
	if (connected && gThreadSvc && gThreadSvc->runOnUiThread && gWidgetSvc) {
		gThreadSvc->runOnUiThread(ctx, &WireSortButtonOnUiThreadCb, nullptr);
	}
	if (connected && gCorePendingNetSend.exchange(false, std::memory_order_acq_rel)) {
		if (gNetSvc && gNetSvc->sendToHost && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
			auto sr = gNetSvc->sendToHost(ctx, gCoreNetChan, 1, nullptr, 0);
			LogLine("[CastaliaCore] Flushed pending respawn rearm to host rc=%u", static_cast<uint32_t>(sr));
		}
	}
	if (connected && gPendingJoinerStarterSend.exchange(false, std::memory_order_acq_rel)) {
		SendPendingJoinerStarterToHost(ctx);
	}
	if (connected && gLastGame == nullptr && gLocalJoinerPlayerId != 0 &&
		gNetSvc && gNetSvc->sendToHost && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
		uint32_t pid = gLocalJoinerPlayerId;
		gNetSvc->sendToHost(ctx, gCoreNetChan, 5, &pid, static_cast<uint32_t>(sizeof(pid)));
	}
}

static std::atomic<uint64_t> gCaveLightAdaptStartMs { 0 };
static constexpr uint64_t    kCaveLightAdaptHoldMs     = 500;
static constexpr uint64_t    kCaveLightAdaptDurationMs = 3200;

static bool IsOutdoorLevel(int lvl) {
	switch (lvl) {
	// Act 1 outdoors & town
	case 1: case 2: case 3: case 4: case 5: case 6: case 7:
	case 17: case 26: case 27: case 32: case 38: case 39:
	// Act 2 outdoors & town
	case 40: case 41: case 42: case 43: case 44: case 45: case 46:
	// Act 3 outdoors & town
	case 75: case 76: case 77: case 78: case 79: case 80: case 81: case 82: case 83:
	// Act 4 outdoors & town
	case 103: case 104: case 105: case 106: case 107:
	// Act 5 outdoors & town
	case 109: case 110: case 111: case 112: case 117: case 120:
		return true;
	default:
		return false;
	}
}

static bool IsAtmospherePluginLoaded() noexcept {
	return GetModuleHandleA("d2rl-horror-night.dll") != nullptr;
}

static int32_t CurrentCaveLightAdaptPenalty() noexcept {
	if (!IsAtmospherePluginLoaded()) return 0;
	const uint64_t startMs = gCaveLightAdaptStartMs.load(std::memory_order_relaxed);
	if (startMs == 0) return 0;
	const uint64_t nowMs = GetTickCount64();
	if (nowMs < startMs) return 0;
	const uint64_t dtMs = nowMs - startMs;
	if (dtMs <= kCaveLightAdaptHoldMs) return -10;
	const uint64_t elapsed = dtMs - kCaveLightAdaptHoldMs;
	if (elapsed >= kCaveLightAdaptDurationMs) return 0;
	// Hold -10 for 500ms while loading screen clears, then bloom -10 -> 0 over 3.2s
	const uint64_t rem = kCaveLightAdaptDurationMs - elapsed;
	return -static_cast<int32_t>((10ULL * rem + (kCaveLightAdaptDurationMs / 2)) / kCaveLightAdaptDurationMs);
}

static void __cdecl OnCoreGameplayEvent(
	const D2RL::PluginContext* ctx,
	const D2RL::Lifecycle::GameplayEvent* event,
	void* /*userData*/
) noexcept {
	if (!event) return;
	if (event->kind == D2RL::Lifecycle::GameplayEventKind::LevelChanged) {
		const int prevLv = event->previousValue;
		const int curLv  = event->currentValue;
		if (IsAtmospherePluginLoaded() && prevLv > 0 && curLv > 0 && IsOutdoorLevel(prevLv) && !IsOutdoorLevel(curLv) && !IsTownLevel(curLv)) {
			gCaveLightAdaptStartMs.store(GetTickCount64(), std::memory_order_relaxed);
		} else {
			gCaveLightAdaptStartMs.store(0, std::memory_order_relaxed);
		}
		return;
	}
	if (event->kind == D2RL::Lifecycle::GameplayEventKind::GameLeft) {
		gCaveLightAdaptStartMs.store(0, std::memory_order_relaxed);
		ClearUniqueArchetypes();
		return;
	}
	if (!gNetSvc || gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	if (event->kind == D2RL::Lifecycle::GameplayEventKind::LocalPlayerReady ||
		event->kind == D2RL::Lifecycle::GameplayEventKind::TownChanged) {
		if (event->kind == D2RL::Lifecycle::GameplayEventKind::LocalPlayerReady) {
			gLocalJoinerPlayerId = event->playerId;
			if (gCoreNetConnected.load(std::memory_order_relaxed)) {
				SendPendingJoinerStarterToHost(ctx);
			} else {
				gPendingJoinerStarterSend.store(true, std::memory_order_release);
			}
		}
		if (!gCoreNetConnected.load(std::memory_order_relaxed) && gNetSvc->connectToHost) {
			auto cr = gNetSvc->connectToHost(ctx, gCoreNetChan);
			LogLine("[CastaliaCore] connectToHost(kind=%u) rc=%u",
				static_cast<unsigned>(event->kind), static_cast<uint32_t>(cr));
		}
	} else if (event->kind == D2RL::Lifecycle::GameplayEventKind::PlayerResurrected) {
		LogLine("[CastaliaCore] PlayerResurrected event fired (connected=%d)",
			gCoreNetConnected.load(std::memory_order_relaxed) ? 1 : 0);
		if (gCoreNetConnected.load(std::memory_order_relaxed) && gNetSvc->sendToHost) {
			auto sr = gNetSvc->sendToHost(ctx, gCoreNetChan, 1, nullptr, 0);
			LogLine("[CastaliaCore] sendToHost(rearm) rc=%u", static_cast<uint32_t>(sr));
		} else if (gNetSvc->connectToHost) {
			gCorePendingNetSend.store(true, std::memory_order_release);
			auto cr = gNetSvc->connectToHost(ctx, gCoreNetChan);
			LogLine("[CastaliaCore] connectToHost(on-resurrect) rc=%u", static_cast<uint32_t>(cr));
		}
	}
}

static std::atomic<bool> gLocalPlayerHasCrossbow { false };
static std::atomic<uint32_t> gOnBlockLogCount { 0 };
static std::atomic<uint32_t> gOnKillLogCount  { 0 };

struct OnBlockBuffState {
	uint64_t expire4sMs = 0; // 4000ms for dmg%, fire%, ltng%, cold%, fcr
	uint64_t expire3sMs = 0; // 3000ms for frw
	int32_t  dmgPct  = 0;
	int32_t  firePct = 0;
	int32_t  ltngPct = 0;
	int32_t  coldPct = 0;
	int32_t  fcr     = 0;
	int32_t  frw     = 0;
};

static std::mutex gOnBlockBuffMutex;
static std::unordered_map<uint32_t, OnBlockBuffState> gOnBlockBuffs;
static std::atomic<void*> gLastServerPlayerUnit{ nullptr };
// gLastClientPlayerUnit declared earlier above OnCastaliaOverlayFrame

static void RefreshUnitStatsBothSides(
	const D2RL::PluginContext* ctx,
	Unit* serverPlayer,
	uint32_t guid,
	std::initializer_list<uint16_t> stats
) noexcept {
	if (!ctx || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	if (serverPlayer) {
		for (uint16_t sid : stats) {
			gStatSvc->refreshUnitStat(ctx, serverPlayer, sid);
		}
	}
	if (guid == gTrackedPlayerGuid) {
		void* clientUnit = gLastClientPlayerUnit.load(std::memory_order_relaxed);
		if (clientUnit && clientUnit != static_cast<void*>(serverPlayer)) {
			for (uint16_t sid : stats) {
				gStatSvc->refreshUnitStat(ctx, static_cast<Unit*>(clientUnit), sid);
			}
		}
	}
}

static std::mutex gStandMutex;
static std::unordered_map<uint32_t, bool> gStandPlanted;
static constexpr uint32_t kStandPlantedTicks = 38; // 1.52s at 25 Hz

static bool IsPlayerPlanted(uint32_t guid) noexcept {
	if (guid == 0) return false;
	std::lock_guard<std::mutex> lk(gStandMutex);
	auto it = gStandPlanted.find(guid);
	return (it != gStandPlanted.end() && it->second);
}

static void SetPlayerPlanted(uint32_t guid, bool planted) noexcept {
	std::lock_guard<std::mutex> lk(gStandMutex);
	if (planted) {
		gStandPlanted[guid] = true;
	} else {
		gStandPlanted.erase(guid);
	}
}

struct RefreshOnBlockTask {
	Game*    game;
	uint32_t guid;
};

static void SendBuffSyncToPeerIfRemote(const D2RL::PluginContext* ctx, uint32_t guid) noexcept;

static void __cdecl RefreshStandStatsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshOnBlockTask> task(static_cast<RefreshOnBlockTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;
	RefreshUnitStatsBothSides(ctx, player, task->guid, { 17, 18, 36, 93, 143, 145, 149 });
	SendBuffSyncToPeerIfRemote(ctx, task->guid);
}

static void QueueRefreshStandStats(Game* game, uint32_t guid) {
	if (!game || guid == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new RefreshOnBlockTask{ game, guid };
	if (gThreadSvc->runOnGameThread(gCtx, &RefreshStandStatsCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

static std::mutex gFirstHitMutex;
static std::unordered_map<uint32_t, bool> gFirstHitGuarded;
static constexpr uint64_t kFirstHitGuardDelayMs = 4000;

static bool IsPlayerFirstHitGuarded(uint32_t guid) noexcept {
	if (guid == 0) return false;
	std::lock_guard<std::mutex> lk(gFirstHitMutex);
	auto it = gFirstHitGuarded.find(guid);
	return (it != gFirstHitGuarded.end() && it->second);
}

static void SetPlayerFirstHitGuarded(uint32_t guid, bool guarded) noexcept {
	std::lock_guard<std::mutex> lk(gFirstHitMutex);
	if (guarded) {
		gFirstHitGuarded[guid] = true;
	} else {
		gFirstHitGuarded.erase(guid);
	}
}

static void __cdecl RefreshFirstHitStatsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshOnBlockTask> task(static_cast<RefreshOnBlockTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;
	RefreshUnitStatsBothSides(ctx, player, task->guid, { 34, 35 });
	SendBuffSyncToPeerIfRemote(ctx, task->guid);
}

static void QueueRefreshFirstHitStats(Game* game, uint32_t guid) {
	if (!game || guid == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new RefreshOnBlockTask{ game, guid };
	if (gThreadSvc->runOnGameThread(gCtx, &RefreshFirstHitStatsCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

static int32_t QueryOnBlockBonus(uint32_t guid, uint16_t statId) noexcept {
	if (guid == 0) return 0;
	const uint64_t nowMs = GetTickCount64();
	std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
	auto it = gOnBlockBuffs.find(guid);
	if (it == gOnBlockBuffs.end()) return 0;
	const auto& b = it->second;
	if (statId == 96) {
		return (nowMs < b.expire3sMs) ? b.frw : 0;
	}
	if (nowMs >= b.expire4sMs) return 0;
	switch (statId) {
	case 17:
	case 18:  return b.dmgPct;
	case 105: return b.fcr;
	case 329: return b.firePct;
	case 330: return b.ltngPct;
	case 331: return b.coldPct;
	default:  return 0;
	}
}

static void SendBuffSyncToPeerIfRemote(const D2RL::PluginContext* ctx, uint32_t guid) noexcept {
	if (!ctx || guid == 0 || guid == gTrackedPlayerGuid || !gNetSvc || !gNetSvc->sendToClient ||
		gCoreNetChan == D2RL::Network::InvalidChannelHandle) {
		return;
	}
	D2RL::Network::PeerHandle peer = D2RL::Network::InvalidPeerHandle;
	{
		std::lock_guard<std::mutex> lk(gPeerTrackMutex);
		auto it = gGuidToPeer.find(guid);
		if (it == gGuidToPeer.end()) return;
		peer = it->second;
	}
	const uint64_t nowMs = GetTickCount64();
	CastaliaBuffSyncPacket pkt{};
	pkt.guid    = guid;
	pkt.planted = IsPlayerPlanted(guid) ? 1 : 0;
	pkt.guarded = IsPlayerFirstHitGuarded(guid) ? 1 : 0;
	{
		std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
		auto it = gOnBlockBuffs.find(guid);
		if (it != gOnBlockBuffs.end()) {
			const auto& b = it->second;
			if (b.expire4sMs > nowMs) {
				pkt.rem4sMs = static_cast<uint32_t>(b.expire4sMs - nowMs);
				pkt.dmgPct  = b.dmgPct;
				pkt.firePct = b.firePct;
				pkt.ltngPct = b.ltngPct;
				pkt.coldPct = b.coldPct;
				pkt.fcr     = b.fcr;
			}
			if (b.expire3sMs > nowMs) {
				pkt.rem3sMs = static_cast<uint32_t>(b.expire3sMs - nowMs);
				pkt.frw     = b.frw;
			}
		}
	}
	gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 6, &pkt, static_cast<uint32_t>(sizeof(pkt)));
}

static void ApplyJoinerBuffSync(const D2RL::PluginContext* ctx, const CastaliaBuffSyncPacket& pkt) noexcept {
	if (pkt.guid == 0) return;
	SetPlayerPlanted(pkt.guid, pkt.planted != 0);
	SetPlayerFirstHitGuarded(pkt.guid, pkt.guarded != 0);
	const uint64_t nowMs = GetTickCount64();
	{
		std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
		if (pkt.rem4sMs == 0 && pkt.rem3sMs == 0) {
			gOnBlockBuffs.erase(pkt.guid);
		} else {
			auto& b = gOnBlockBuffs[pkt.guid];
			b.expire4sMs = (pkt.rem4sMs > 0) ? (nowMs + pkt.rem4sMs) : 0;
			b.expire3sMs = (pkt.rem3sMs > 0) ? (nowMs + pkt.rem3sMs) : 0;
			b.dmgPct  = pkt.dmgPct;
			b.firePct = pkt.firePct;
			b.ltngPct = pkt.ltngPct;
			b.coldPct = pkt.coldPct;
			b.fcr     = pkt.fcr;
			b.frw     = pkt.frw;
		}
	}
	if (ctx && gStatSvc && gStatSvc->refreshUnitStat) {
		void* clientUnit = gLastClientPlayerUnit.load(std::memory_order_relaxed);
		if (clientUnit) {
			for (uint16_t sid : { static_cast<uint16_t>(17), static_cast<uint16_t>(18), static_cast<uint16_t>(34),
			                      static_cast<uint16_t>(35), static_cast<uint16_t>(36), static_cast<uint16_t>(93),
			                      static_cast<uint16_t>(96), static_cast<uint16_t>(105), static_cast<uint16_t>(143),
			                      static_cast<uint16_t>(145), static_cast<uint16_t>(149), static_cast<uint16_t>(329),
			                      static_cast<uint16_t>(330), static_cast<uint16_t>(331) }) {
				gStatSvc->refreshUnitStat(ctx, static_cast<Unit*>(clientUnit), sid);
			}
		}
	}
}

static void __cdecl RefreshOnBlockStatsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshOnBlockTask> task(static_cast<RefreshOnBlockTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;
	RefreshUnitStatsBothSides(ctx, player, task->guid, { 17, 18, 96, 105, 329, 330, 331 });
	SendBuffSyncToPeerIfRemote(ctx, task->guid);
}

static void BroadcastFatigueBandToPeers(const D2RL::PluginContext* ctx, uint32_t guid, uint8_t band) noexcept {
	if (!ctx || guid == 0 || !gNetSvc || !gNetSvc->sendToClient ||
		gCoreNetChan == D2RL::Network::InvalidChannelHandle) return;
	std::vector<D2RL::Network::PeerHandle> peers;
	{
		std::lock_guard<std::mutex> lk(gPeerTrackMutex);
		if (gConnectedPeers.empty()) return;
		peers.reserve(gConnectedPeers.size());
		for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
	}
	CastaliaFatigueSyncPacket pkt{};
	pkt.guid = guid;
	pkt.band = band;
	for (auto peer : peers) {
		gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 10u, &pkt, static_cast<uint32_t>(sizeof(pkt)));
	}
}

static void ApplyJoinerFatigueSync(const D2RL::PluginContext* ctx, const CastaliaFatigueSyncPacket& pkt) noexcept {
	if (pkt.guid == 0) return;
	const uint8_t clampedBand = std::min<uint8_t>(pkt.band, 3u);
	{
		std::lock_guard<std::mutex> lk(gFatigueBandMutex);
		gPlayerFatigueBand[pkt.guid] = clampedBand;
	}
	if (ctx && gStatSvc && gStatSvc->refreshUnitStat) {
		void* clientUnit = gLastClientPlayerUnit.load(std::memory_order_relaxed);
		if (clientUnit) {
			uint32_t clientGuid = 0;
			if (SafeReadU32(reinterpret_cast<const uint8_t*>(clientUnit) + 0x08, &clientGuid) &&
				clientGuid == pkt.guid) {
				for (uint16_t sid : { static_cast<uint16_t>(96), static_cast<uint16_t>(93),
				                      static_cast<uint16_t>(105), static_cast<uint16_t>(99),
				                      static_cast<uint16_t>(102) }) {
					gStatSvc->refreshUnitStat(ctx, static_cast<Unit*>(clientUnit), sid);
				}
			}
		}
	}
}

struct RefreshFatigueBandTask {
	Game*    game;
	uint32_t guid;
	uint8_t  band;
};

static void __cdecl RefreshFatigueBandStatsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshFatigueBandTask> task(static_cast<RefreshFatigueBandTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (player) {
		RefreshUnitStatsBothSides(ctx, player, task->guid, { 96, 93, 105, 99, 102 });
	}
	BroadcastFatigueBandToPeers(ctx, task->guid, task->band);
}

static void QueueRefreshFatigueBandStats(Game* game, uint32_t guid, uint8_t band) {
	if (!game || guid == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new RefreshFatigueBandTask{ game, guid, band };
	if (gThreadSvc->runOnGameThread(gCtx, &RefreshFatigueBandStatsCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

static void __cdecl RefreshDashFatigueStatsCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshOnBlockTask> task(static_cast<RefreshOnBlockTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;
	RefreshUnitStatsBothSides(ctx, player, task->guid, { 93, 96 });
}

static void QueueRefreshDashFatigueStats(Game* game, uint32_t guid) {
	if (!game || guid == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new RefreshOnBlockTask{ game, guid };
	if (gThreadSvc->runOnGameThread(gCtx, &RefreshDashFatigueStatsCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

static void QueueRefreshOnBlockStats(Game* game, uint32_t guid) {
	if (!game || guid == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new RefreshOnBlockTask{ game, guid };
	if (gThreadSvc->runOnGameThread(gCtx, &RefreshOnBlockStatsCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

struct RefreshBerserkerTask {
	Game*    game;
	uint32_t monUnitId;
	bool     enraged;
};

static void __cdecl RefreshBerserkerCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RefreshBerserkerTask> task(static_cast<RefreshBerserkerTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* mon = findUnit(task->game, 1u, task->monUnitId);
	if (!mon) return;
	RefreshUniqueArchetypeStats(ctx, mon, CastaliaUnique::Archetype::Berserker);
	if (gStatSvc->readUnitStat) {
		int32_t frw = 0, ias = 0, anim = 0, ed = 0, dr = 0;
		gStatSvc->readUnitStat(ctx, mon, 67, 0, D2RL::Stats::ValueKind::Effective, &frw);
		gStatSvc->readUnitStat(ctx, mon, 68, 0, D2RL::Stats::ValueKind::Effective, &ias);
		gStatSvc->readUnitStat(ctx, mon, 69, 0, D2RL::Stats::ValueKind::Effective, &anim);
		gStatSvc->readUnitStat(ctx, mon, 25, 0, D2RL::Stats::ValueKind::Effective, &ed);
		gStatSvc->readUnitStat(ctx, mon, 36, 0, D2RL::Stats::ValueKind::Effective, &dr);
		LogLine("[CastaliaUnique] Berserker ENRAGE=%d unit=%u frw=%d ias=%d anim=%d ed=%d physRes=%d",
			task->enraged ? 1 : 0, task->monUnitId, frw, ias, anim, ed, dr);
	}
}

static void ApplyUniqueArchetypeStatRule(
	const D2RL::PluginContext* ctx,
	D2RL::Stats::StatRuleEvent* ev
) noexcept {
	UniqueArchetypeState st{};
	if (!LookupUniqueArchetype(ev->owner.id, st) || st.archetype == CastaliaUnique::Archetype::None) {
		return;
	}

	const ArchetypeBalanceConfig bal = SnapshotArchBal();
	const uint8_t d = std::min<uint8_t>(st.diff, 2u);
	const int32_t mlvl = std::clamp<int32_t>(st.mlvl, 1, 110);
	const int32_t players = std::clamp(gActivePlayerCount.load(std::memory_order_relaxed), 1, 8);
	const bool isMinion = (st.isMinion != 0);
	const int32_t mPct = isMinion ? std::clamp(bal.minionScalePct, 0, 100) : 100;
	const int32_t pExtra = bal.playerScalePctPerExtra;

	auto scaleVal = [&](int32_t v) -> int32_t {
		int32_t s = ScaleForPlayers(v, players, pExtra);
		return isMinion ? ((s * mPct) / 100) : s;
	};
	auto scalePlain = [&](int32_t v) -> int32_t {
		return isMinion ? ((v * mPct) / 100) : v;
	};

	// Helper for 5-level grid resistance additions (leaders & minions; capped at diffBase+70 = 75/85/95% so no monster exceeds +2 tiers; preserves native >=100% immunities like Wraith 150% Phys).
	const int32_t resCeil = (5 + 10 * static_cast<int32_t>(d)) + 70;
	auto addResCapped = [&](int32_t add) {
		if (add > 0) {
			if (ev->value < 100) ev->value = std::min(resCeil, ev->value + add);
		} else if (add < 0) {
			if (ev->value < 100) ev->value += add;
		}
	};

	const int32_t elemMin = std::max(1, scaleVal(((2 + mlvl / 2) * bal.elemScalePct[d]) / 100));
	const int32_t elemMax = std::max(2, scaleVal(((5 + mlvl) * bal.elemScalePct[d]) / 100));

	int32_t addDelta = 0;
	int32_t resDelta = 0;
	auto applyOne = [&](CastaliaUnique::Archetype arch) {
		switch (arch) {
		case CastaliaUnique::Archetype::Cinderborn:
			switch (ev->statId) {
			case 39:  resDelta += bal.cinFireRes; break;
			case 48:  addDelta += elemMin; break;
			case 49:  addDelta += elemMax; break;
			case 329: addDelta += scalePlain(bal.mastery[d]); break;
			case 36:  resDelta += bal.cinPhysRes; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Frostbound:
			switch (ev->statId) {
			case 43:  resDelta += bal.froColdRes; break;
			case 36:  resDelta += bal.froPhysRes; break;
			case 54:  addDelta += elemMin; break;
			case 55:  addDelta += elemMax; break;
			case 56:  addDelta += scalePlain(bal.froColdLen); break;
			case 331: addDelta += scalePlain(bal.mastery[d]); break;
			case 67:  addDelta += bal.froFrw[d]; break;
			case 68:  addDelta += bal.froIas[d]; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Stormcaller:
			switch (ev->statId) {
			case 41:  resDelta += bal.stoLtngRes; break;
			case 67:  addDelta += scaleVal(bal.stoFrw[d]); break;
			case 68:  addDelta += scaleVal(bal.stoIas[d]); break;
			case 50:  addDelta += std::max(1, scaleVal(((1 + mlvl / 4) * bal.ltngScalePct[d]) / 100)); break;
			case 51:  addDelta += std::max(3, scaleVal(((8 + (mlvl * 3) / 2) * bal.ltngScalePct[d]) / 100)); break;
			case 330: addDelta += scalePlain(bal.mastery[d]); break;
			case 16:  addDelta += bal.stoDef[d]; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Plaguebearer: {
			const int32_t poisRate = std::max(8, scaleVal(((12 + mlvl * 3) * bal.poisScalePct[d]) / 100));
			switch (ev->statId) {
			case 45:  resDelta += bal.bliPoisRes; break;
			case 57:  addDelta += poisRate; break;
			case 58:  addDelta += (poisRate * 3) / 2; break;
			case 59:  addDelta += scalePlain(bal.bliPoisLen); break;
			case 332: addDelta += scalePlain(bal.mastery[d]); break;
			default: break;
			}
			break;
		}

		case CastaliaUnique::Archetype::Juggernaut:
			switch (ev->statId) {
			case 36:  resDelta += bal.jugPhysRes; break;
			case 16:  addDelta += scalePlain(bal.jugDef[d]); break;
			case 25:  addDelta += scaleVal(bal.jugEd[d]); break;
			case 136: if (!isMinion) addDelta += bal.jugCb[d]; break;
			case 99:  if (!isMinion) addDelta += bal.jugFhr[d]; break;
			case 67:  addDelta += bal.jugFrw[d]; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Ravager:
			switch (ev->statId) {
			case 36:  resDelta += bal.ravPhysRes; break;
			case 67:  addDelta += scaleVal(bal.ravFrw[d]); break;
			case 68:  addDelta += scaleVal(bal.ravIas[d]); break;
			case 69:  addDelta += scalePlain(bal.ravAnim[d]); break;
			case 25:  addDelta += scaleVal(bal.ravEd[d]); break;
			case 119: addDelta += scaleVal(bal.ravAr[d]); break;
			case 135: if (!isMinion) addDelta += bal.ravOw[d]; break;
			case 16:  addDelta += bal.ravDef[d]; break;
			case 99:  addDelta += bal.ravFhr[d]; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Hexweaver:
			switch (ev->statId) {
			case 37:  resDelta += bal.hexMagRes; break;
			case 105: addDelta += scalePlain(bal.hexFcr[d]); break;
			case 52:  addDelta += elemMin; break;
			case 53:  addDelta += elemMax; break;
			case 357: addDelta += scalePlain(bal.mastery[d]); break;
			case 62:  if (!isMinion) addDelta += bal.hexManaDrain[d]; break;
			case 36:  resDelta += bal.hexPhysRes; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Blooddrinker:
			switch (ev->statId) {
			case 25:  addDelta += scaleVal(bal.bldEd[d]); break;
			case 135: if (!isMinion) addDelta += bal.bldOw[d]; break;
			case 119: addDelta += scaleVal(bal.bldAr[d]); break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Spellbreaker:
			switch (ev->statId) {
			case 39: case 41: case 43: case 45: case 37:
				resDelta += bal.spbAllRes; break;
			case 35:  addDelta += std::max(1, scalePlain(std::max(3, 2 + (mlvl * (d + 1)) / 6))); break;
			case 25:  addDelta += scaleVal(bal.spbEd[d]); break;
			case 36:  resDelta += bal.spbPhysRes; break;
			default: break;
			}
			break;

		case CastaliaUnique::Archetype::Berserker: {
			int32_t hp = 0, maxHp = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 6, 0, D2RL::Stats::ValueKind::Effective, &hp);
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 7, 0, D2RL::Stats::ValueKind::Effective, &maxHp);
			bool enraged = false;
			bool transitioned = false;
			{
				std::lock_guard<std::mutex> lk(gUniqueArchMutex);
				uint8_t& prev = gEnragedBerserkers[ev->owner.id];
				// Dynamic <40% HP Enrage (clears if healed >=40%; waits 10 ticks after spawn for hp=maxhp init).
				if (gTickCount >= st.spawnTick + 10u && hp > 0 && maxHp > 0 &&
					hp * 100 < maxHp * bal.berEnrageHpPct) {
					enraged = true;
				}
				const uint8_t next = enraged ? 1u : 0u;
				if (prev != next) {
					prev = next;
					transitioned = true;
				}
			}
			if (transitioned && gLastGame && gThreadSvc && gThreadSvc->runOnGameThread) {
				auto* task = new RefreshBerserkerTask{ gLastGame, ev->owner.id, enraged };
				if (gThreadSvc->runOnGameThread(ctx, &RefreshBerserkerCb, task) != D2RL::Threads::Result::Success) {
					delete task;
				}
			}
			if (!enraged) {
				if (ev->statId == 25) addDelta += scaleVal(bal.berCalmEd[d]);
				else if (ev->statId == 36) resDelta += bal.berCalmPhysRes;
			} else {
				switch (ev->statId) {
				case 25:  addDelta += scaleVal(bal.berRageEd[d]); break;
				case 67:  addDelta += scaleVal(bal.berRageFrw[d]); break;
				case 68:  addDelta += scaleVal(bal.berRageIas[d]); break;
				case 69:  addDelta += scaleVal(bal.berRageIas[d]); break;
				case 119: addDelta += scalePlain(bal.berRageAr[d]); break;
				case 36:  resDelta += bal.berRagePhysRes; break;
				default: break;
				}
			}
			break;
		}

		case CastaliaUnique::Archetype::Marksman:
			switch (ev->statId) {
			case 25:  addDelta += scaleVal(bal.mrkEd[d]); break;
			case 68:  addDelta += scaleVal(bal.mrkIas[d]); break;
			case 105: addDelta += scalePlain(bal.mrkFcr[d]); break;
			case 119: addDelta += scaleVal(bal.mrkAr[d]); break;
			case 36:  resDelta += bal.mrkPhysRes; break;
			case 16:  addDelta += bal.mrkDef[d]; break;
			default: break;
			}
			break;

		default:
			break;
		}
	};

	applyOne(st.archetype);
	if (st.archetype2 != CastaliaUnique::Archetype::None && st.archetype2 != st.archetype) {
		applyOne(st.archetype2);
	}

	// Enforce dual-archetype speed cap (ED stacks uncapped so SuperUniques hit with full dual-archetype weight)
	if ((ev->statId == 67 || ev->statId == 68 || ev->statId == 69) && addDelta > bal.speedCap[d]) {
		addDelta = bal.speedCap[d];
	}
	// Clamp-first archetype resistance delta:
	// D2R passes ev->value AFTER curses/debuffs (e.g., Amplify Damage -70% or War Cry -35%) have
	// already been subtracted from the monster's innate resistance. If we naively added +105%
	// (Juggernaut) to (innate +35% - Amp 70%), a +1 Phys monster would end up at +70% instead of
	// Neutral! Instead, compute the monster's clamped [-2..+2] archetype target FIRST via
	// ComputeExpectedResSteps, then apply only the net clamped delta (clampedStep - innateStep) * 35
	// so Armor Break / debuffs always operate strictly on the clamped value.
	// Always evaluate ComputeExpectedResSteps for resistance stats (even if raw resDelta == 0)
	// because minions tone down positive archetype resists by 1 step while keeping full negative busts
	// (e.g. Ravager +1 -> 0 + Spellbreaker -1 = -1 on minion, whereas raw resDelta was +35 - 35 = 0).
	if (ev->value < 100) {
		int elemIdx = -1;
		switch (ev->statId) {
		case 36: elemIdx = 0; break;
		case 37: elemIdx = 1; break;
		case 39: elemIdx = 2; break;
		case 41: elemIdx = 3; break;
		case 43: elemIdx = 4; break;
		case 45: elemIdx = 5; break;
		default: break;
		}
		if (elemIdx >= 0 && st.classId < CastaliaUnique::kClassArchetypePoolCount) {
			bool enraged = false;
			if (st.archetype == CastaliaUnique::Archetype::Berserker ||
				st.archetype2 == CastaliaUnique::Archetype::Berserker) {
				std::lock_guard<std::mutex> lk(gUniqueArchMutex);
				auto eit = gEnragedBerserkers.find(ev->owner.id);
				enraged = (eit != gEnragedBerserkers.end() && eit->second != 0u);
			}
			int expSteps[6] = { 0, 0, 0, 0, 0, 0 };
			ComputeExpectedResSteps(st, enraged, expSteps);
			const int innateStep = CastaliaUnique::kMonsterHudMeta[st.classId].resSteps[elemIdx];
			const int32_t clampedNetDelta = 35 * (expSteps[elemIdx] - innateStep);
			if (clampedNetDelta != 0) addResCapped(clampedNetDelta);
		} else if (resDelta != 0) {
			addResCapped(resDelta);
		}
	}
	if (addDelta != 0) ev->value += addDelta;
}

static bool IsMonsterPhysResistant(
	const D2RL::PluginContext* ctx,
	uint32_t monUnitId,
	void* monUnit,
	uint8_t diffHint
) noexcept {
	if (!monUnit) return false;
	const uint8_t d = (diffHint <= 2u) ? diffHint : ResolveMonsterDiff(ctx, monUnit);
	const int32_t diffBase = 5 + 10 * static_cast<int32_t>(d);

	int preCurseStep = 0;
	UniqueArchetypeState ast{};
	if (LookupUniqueArchetype(monUnitId, ast) && ast.classId < CastaliaUnique::kClassArchetypePoolCount) {
		bool enraged = false;
		if (ast.archetype == CastaliaUnique::Archetype::Berserker ||
			ast.archetype2 == CastaliaUnique::Archetype::Berserker) {
			std::lock_guard<std::mutex> lk(gUniqueArchMutex);
			auto eit = gEnragedBerserkers.find(monUnitId);
			enraged = (eit != gEnragedBerserkers.end() && eit->second != 0u);
		}
		int expSteps[6] = { 0, 0, 0, 0, 0, 0 };
		ComputeExpectedResSteps(ast, enraged, expSteps);
		preCurseStep = expSteps[0];
	} else {
		uint32_t cid = 0xFFFFFFFFu;
		if (SafeReadUnitClassId(reinterpret_cast<Unit*>(monUnit), cid) &&
			cid < CastaliaUnique::kClassArchetypePoolCount) {
			preCurseStep = CastaliaUnique::kMonsterHudMeta[cid].resSteps[0];
		}
	}

	int32_t effPhysRes = diffBase;
	if (gStatSvc && gStatSvc->readUnitStat) {
		gStatSvc->readUnitStat(ctx, static_cast<Unit*>(monUnit), 36, 0, D2RL::Stats::ValueKind::Effective, &effPhysRes);
	}
	return (preCurseStep > 0 || effPhysRes > diffBase);
}

static void __cdecl OnAmpDamageTimedState(
	const D2RL::PluginContext* ctx,
	D2RL::Combat::TimedStateEvent* ev,
	void* /*userData*/
) noexcept {
	if (!ev || ev->stateId != CastaliaUnique::kWitherArmorStateId || !ev->targetUnit) return;
	// Only gate monster targets (Ravager monsters use state 9 Amplify Damage on players).
	if (ev->target.type != D2RL::Lifecycle::UnitType::Monster) return;
	// Allow refreshing an already-active Wither Armor curse on a valid target.
	if (ev->hasExisting != 0u) return;

	uint8_t diffHint = 0xFFu;
	if (D2RL::Combat::HasTimedStateEventField(ev, D2RL::Combat::TimedStateEventRootOwnerFieldEnd) &&
		ev->difficulty <= 2u) {
		diffHint = static_cast<uint8_t>(ev->difficulty);
	}

	// Reject Wither Armor if the monster is NOT at least +1 Tier Physical Resistant
	// so no misleading curse icon appears when the Armor Break floor blocks reduction.
	if (!IsMonsterPhysResistant(ctx, ev->target.id, ev->targetUnit, diffHint)) {
		ev->action = D2RL::Combat::StateAction::Reject;
	}
}

static void __cdecl PlayArmorBreakSfxUiCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gSoundSvc || !gSoundSvc->playSound) return;
	D2RL::Sounds::SoundRequest req{};
	req.structSize = D2RL::Sounds::SoundRequestSize;
	req.kind       = D2RL::Sounds::SoundKind::Name;
	req.soundId    = 0u;
	req.voice      = D2RL::Sounds::ClassVoice::Impossible;
	req.name       = "castalia_armor_break";
	req.source     = 0u;
	req.volume     = 1.0f;
	req.reserved   = 0u;
	gSoundSvc->playSound(ctx, &req, nullptr);
}

static void __cdecl OnArmorBreakSfxTimedState(
	const D2RL::PluginContext* ctx,
	D2RL::Combat::TimedStateEvent* ev,
	void* /*userData*/
) noexcept {
	if (!ev || !ev->targetUnit || ev->target.type != D2RL::Lifecycle::UnitType::Monster) return;
	// Only play the armor-shatter cue on initial OFF -> ON transition, not refreshes.
	if (ev->hasExisting != 0u) return;

	uint8_t diffHint = 0xFFu;
	if (D2RL::Combat::HasTimedStateEventField(ev, D2RL::Combat::TimedStateEventRootOwnerFieldEnd) &&
		ev->difficulty <= 2u) {
		diffHint = static_cast<uint8_t>(ev->difficulty);
	}
	if (!IsMonsterPhysResistant(ctx, ev->target.id, ev->targetUnit, diffHint)) return;

	// ~280ms cooldown (7 ticks) so AoE War Cry / Decrepify plays one clean break cue per cast.
	const uint32_t now = gTickCount;
	uint32_t prev = gLastArmorBreakSfxTick.load(std::memory_order_relaxed);
	if (now >= prev && (now - prev) < 7u) return;
	if (!gLastArmorBreakSfxTick.compare_exchange_strong(prev, now, std::memory_order_relaxed)) return;

	if (gSoundSvc && gSoundSvc->playSound && gThreadSvc && gThreadSvc->runOnUiThread) {
		gThreadSvc->runOnUiThread(ctx, &PlayArmorBreakSfxUiCb, nullptr);
	}
	if (gNetSvc && gNetSvc->sendToClient && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
		std::vector<D2RL::Network::PeerHandle> peers;
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			if (!gConnectedPeers.empty()) {
				peers.reserve(gConnectedPeers.size());
				for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
			}
		}
		if (!peers.empty()) {
			const uint8_t sfxTag = 1u;
			for (auto peer : peers) {
				gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 9u, &sfxTag, static_cast<uint32_t>(sizeof(sfxTag)));
			}
		}
	}
}

static void __cdecl OnAmpDamageProcCast(
	const D2RL::PluginContext* ctx,
	D2RL::Combat::ProcCastEvent* ev,
	void* /*userData*/
) noexcept {
	if (!ev || ev->result != D2RL::Combat::ProcResult::Pending) return;
	if ((ev->skillId != CastaliaUnique::kWitherArmorSkillId && ev->skillId != CastaliaUnique::kAmplifyDamageSkillId) || !ev->targetUnit) return;
	if (ev->target.type != D2RL::Lifecycle::UnitType::Monster) return;
	// Cancel the entire item proc cast (no flash, no sound, no curse overlay) on non-Phys-resistant monsters.
	if (!IsMonsterPhysResistant(ctx, ev->target.id, ev->targetUnit, 0xFFu)) {
		ev->action = D2RL::Combat::ProcAction::Cancel;
	}
}

static void __cdecl OnCastaliaStatRule(
	const D2RL::PluginContext* ctx,
	D2RL::Stats::StatRuleEvent* ev,
	void* /*userData*/
) noexcept {
	if (!ev || !ev->ownerUnit || ev->layer != 0 || !gStatSvc || !gStatSvc->readUnitStat) return;
	if (gMercProbe0x52Active.load(std::memory_order_relaxed)) {
		CaptureMerc0x52Backtrace(ev->statId, static_cast<uint32_t>(ev->owner.type), ev->owner.id);
	}

	if (ev->owner.type == D2RL::Lifecycle::UnitType::Monster) {
		ApplyUniqueArchetypeStatRule(ctx, ev);
		// Global Castalia resistance floor:
		// - Elemental/Magic/Poison: never below baseline - 70% (-65% N / -55% NM / -45% H).
		// - Physical (stat 36): Armor Break floor — player debuffs (Taunt / War Cry / Decrepify /
		//   Amplify Damage) strip bonus Physical Resistance down to Neutral (diffBase), never
		//   below Neutral (nor below a monster's innate, archetype, or enraged Physical weakness).
		if (ev->statId == 36 || ev->statId == 37 || ev->statId == 39 ||
			ev->statId == 41 || ev->statId == 43 || ev->statId == 45) {
			uint32_t cid = 0xFFFFFFFFu;
			const bool isNonCombatant = SafeReadUnitClassId(reinterpret_cast<Unit*>(ev->ownerUnit), cid) &&
				cid < CastaliaUnique::kClassArchetypePoolCount &&
				(CastaliaUnique::kMonsterHudMeta[cid].flags & 8u) != 0;
			if (!isNonCombatant) {
				const uint8_t d = ResolveMonsterDiff(ctx, ev->ownerUnit);
				const int32_t diffBase = 5 + 10 * static_cast<int32_t>(d);
				int32_t floorVal = (ev->statId == 36) ? (diffBase - 35) : (diffBase - 70);
				if (ev->statId == 36) {
					UniqueArchetypeState ast{};
					const bool hasArch = LookupUniqueArchetype(ev->owner.id, ast);
					if (!hasArch) {
						ast.classId = cid;
						// Snap Ghostly Champions' hardcoded +50% Physical Resistance onto Castalia's
						// exact 35%-step grid (+50% -> +35% = +1 Tier, or +0% when already innate +2),
						// guarded on !(flags & 4u) instead of ev->value < 100 so +1/+2 Phys Res
						// Ghostly Champions never cross into Physical Immune in NM/Hell and always
						// strip cleanly under Armor Break.
						const bool isInnatePhysImmune = (cid < CastaliaUnique::kClassArchetypePoolCount) &&
							((CastaliaUnique::kMonsterHudMeta[cid].flags & 4u) != 0);
						if (!isInnatePhysImmune) {
							int32_t rem = (ev->value - diffBase) % 35;
							if (rem < 0) rem += 35;
							if (rem == 15) {
								const int innatePhysStep = (cid < CastaliaUnique::kClassArchetypePoolCount)
									? CastaliaUnique::kMonsterHudMeta[cid].resSteps[0] : 0;
								ev->value -= (innatePhysStep >= 2) ? 50 : 15;
							}
						}
					}
					bool enraged = false;
					if (hasArch && (ast.archetype == CastaliaUnique::Archetype::Berserker ||
						ast.archetype2 == CastaliaUnique::Archetype::Berserker)) {
						std::lock_guard<std::mutex> lk(gUniqueArchMutex);
						auto eit = gEnragedBerserkers.find(ev->owner.id);
						enraged = (eit != gEnragedBerserkers.end() && eit->second != 0u);
					}
					int expSteps[6] = { 0, 0, 0, 0, 0, 0 };
					ComputeExpectedResSteps(ast, enraged, expSteps);
					const int32_t physFloor = diffBase + 35 * std::min<int32_t>(0, expSteps[0]);
					if (physFloor > floorVal) floorVal = physFloor;
				}
				const int32_t resCeil = diffBase + 70;
				if (ev->value < floorVal) {
					ev->value = floorVal;
				}
				if (ev->value < 100 && ev->value > resCeil) {
					ev->value = resCeil;
				}
			}
		}
	}

	// Track the local player's Client Unit* (both Host local client and Joiner client) so timed/stationary
	// stat refreshes invalidate both Server combat stats and Client LCS display immediately.
	if (ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		if (gTrackedPlayerGuid != 0 && ev->owner.id == gTrackedPlayerGuid) {
			void* srvPtr = gLastServerPlayerUnit.load(std::memory_order_relaxed);
			if (srvPtr != nullptr && ev->ownerUnit != srvPtr) {
				gLastClientPlayerUnit.store(ev->ownerUnit, std::memory_order_relaxed);
			}
		} else if (gLastGame == nullptr && gLocalJoinerPlayerId != 0 && ev->owner.id == gLocalJoinerPlayerId) {
			gLastClientPlayerUnit.store(ev->ownerUnit, std::memory_order_relaxed);
		}
	}

	// 0a. Stamina-Gated Knockback (stat 81 = item_knockback, Players only):
	//     - Heavy 2H melee Knockback switches off below 33% Stamina (Castalia's universal Exhausted CC cutoff,
	//       matching Smite, Charge, Shield Slam, and Leap Attack).
	//     - Crossbows (mechanical stored tension) and Barbarian Bloodlust (skill_chillingarmor=168) are EXEMPT.
	if (ev->statId == 81 && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		if (ev->value > 0) {
			int32_t bloodlust = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 168, 0, D2RL::Stats::ValueKind::Effective, &bloodlust);
			const bool isXbow = (ev->owner.id == gTrackedPlayerGuid) && gLocalPlayerHasCrossbow.load(std::memory_order_relaxed);
			if (bloodlust <= 0 && !isXbow) {
				int32_t stam = 0, maxStam = 0;
				gStatSvc->readUnitStat(ctx, ev->ownerUnit, 10, 0, D2RL::Stats::ValueKind::Effective, &stam);
				gStatSvc->readUnitStat(ctx, ev->ownerUnit, 11, 0, D2RL::Stats::ValueKind::Effective, &maxStam);
				if (maxStam >= 256) {
					const int32_t stamPct = std::clamp((stam * 100) / maxStam, 0, 100);
					if (stamPct < 50) {
						ev->value = 0;
					}
				}
			}
		}
		return;
	}

	// 0b. Dynamic Cave Pupil Light Radius Adaptation + Hard Floor (stat 89 = item_lightradius):
	//    - When stepping from outdoors into an indoor cave, temporarily applies up to -10 Light Radius
	//      easing back to 0 over 3.2s so the character's in-world light bubble physically blooms outward.
	//    - Hard floor at -2 (with charstats base LightRadius = 8) guarantees minimum effective Light Radius = 6.
	if (ev->statId == 89 && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		const int32_t adaptPen = CurrentCaveLightAdaptPenalty();
		if (adaptPen < 0) {
			ev->value += adaptPen;
		}
		if (ev->value < -2) {
			ev->value = -2;
		}
		return;
	}

	// 0c. Smooth Diminishing Returns on Slower Stamina Drain (stat 154 = item_staminadrainpct, Players only):
	//     Prevents vanilla D2R's linear (100 - drainPct) sprint formula from reaching 0 drain at 100%+.
	//     Curve: eff = (raw * 75) / (75 + raw)  ->  20%->16%, 50%->30%, 100%->43%, 150%->50%, asymptote 75%.
	if (ev->statId == 154 && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		if (ev->value > 0) {
			ev->value = (ev->value * 75) / (75 + ev->value);
		}
		return;
	}

	// 0d. Missing-Life Linear Enhanced Damage & On-Block Riposte ED% (stat 17/18, Players only):
	if ((ev->statId == 17 || ev->statId == 18) && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		int32_t maxBonusPct = 0;
		gStatSvc->readUnitStat(ctx, ev->ownerUnit, 313, 0, D2RL::Stats::ValueKind::Effective, &maxBonusPct);
		if (maxBonusPct > 0) {
			int32_t hp = 0, maxHp = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 6, 0, D2RL::Stats::ValueKind::Effective, &hp);
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 7, 0, D2RL::Stats::ValueKind::Effective, &maxHp);
			if (maxHp >= 256 && hp > 0 && hp < maxHp) {
				const int64_t missing = static_cast<int64_t>(maxHp) - static_cast<int64_t>(hp);
				const int32_t bonus = static_cast<int32_t>((static_cast<int64_t>(maxBonusPct) * missing) / maxHp);
				if (bonus > 0) {
					ev->value += bonus;
				}
			}
		}
		ev->value += QueryOnBlockBonus(ev->owner.id, ev->statId);
		if (IsPlayerPlanted(ev->owner.id)) {
			int32_t standDmg = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 295, 0, D2RL::Stats::ValueKind::Effective, &standDmg);
			if (standDmg > 0) ev->value += standDmg;
		}
		return;
	}

	// 0e. Stand-Your-Ground Flat Elemental Absorb (stat 143=Fire, 145=Ltng, 149=Cold, Players only):
	if ((ev->statId == 143 || ev->statId == 145 || ev->statId == 149) && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		if (IsPlayerPlanted(ev->owner.id)) {
			int32_t standAbs = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 293, 0, D2RL::Stats::ValueKind::Effective, &standAbs);
			if (standAbs > 0) ev->value += standAbs;
		}
		return;
	}

	// 0f. First-Hit Guard Flat PDR & MDR (stat 34=normal_damage_reduction, 35=magic_damage_reduction, Players only):
	//     Active after 4.0s untouched; immediately drops for 4.0s upon taking any HP damage.
	if ((ev->statId == 34 || ev->statId == 35) && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
		if (IsPlayerFirstHitGuarded(ev->owner.id)) {
			int32_t firstHitDr = 0;
			gStatSvc->readUnitStat(ctx, ev->ownerUnit, 292, 0, D2RL::Stats::ValueKind::Effective, &firstHitDr);
			if (firstHitDr > 0) ev->value += firstHitDr;
		}
		return;
	}

	// 0g. Mercenary Veteran Bond (Monsters with Hireling ClassId 271/338/359/560/561):
	//     Linear per-level bonus up to 60 levels raised together (keyed by char:classId:nameSeed):
	//     +0.5%/lvl Life (76), +2%/lvl Def (171), +2%/lvl Phys ED (25), +0.5%/lvl Elem Mastery (329..331), +1 All Skills per 10 lvls (127).
	if (ev->owner.type == D2RL::Lifecycle::UnitType::Monster && IsHirelingClassId(ev->owner.classId)) {
		const int32_t bond = QueryAndUpdateMercBond(ctx, ev->ownerUnit, ev->owner.classId);
		if (bond > 0) {
			switch (ev->statId) {
			case 76:  ev->value += bond / 2;  break; // item_maxhp_percent (+0.5%/lvl, max +30%)
			case 171: ev->value += bond * 2;  break; // skill_armor_percent (+2%/lvl, max +120%)
			case 25:  ev->value += bond * 2;  break; // damagepercent (+2%/lvl, max +120%)
			case 329: // passive_fire_mastery (+0.5%/lvl, max +30%)
			case 330: // passive_ltng_mastery
			case 331: // passive_cold_mastery
				ev->value += bond / 2;
				break;
			case 127: ev->value += bond / 10; break; // item_allskills (+1 per 10 lvls, max +6)
			default: break;
			}
		}
		if (ev->statId == 76 || ev->statId == 171 || ev->statId == 127) {
			return;
		}
	}

	int32_t delta = 0;

	// 1. Stamina Fatigue speed penalties (Players only; Barbarian Bloodlust [skill_chillingarmor=168] exempt).
	//    Uses server-authoritative discrete bands (synced to Co-Op peers via messageId=10) so client and
	//    server always agree on FRW(96)/IAS(93)/FCR(105)/FHR(99)/FBR(102) without sprint or remote-player desync.
	//    Exempt Charge/Shield Slam (dwMode == 18 SEQUENCE) from Fatigue FRW(96)/IAS(93) since they already
	//    use their own smooth calc2 stamina curve.
	if (ev->owner.type == D2RL::Lifecycle::UnitType::Player &&
		(ev->statId == 96 || ev->statId == 93 || ev->statId == 105 || ev->statId == 99 || ev->statId == 102)) {
		uint32_t unitMode = 0;
		SafeReadU32(reinterpret_cast<const uint8_t*>(ev->ownerUnit) + 0x0C, &unitMode);
		const bool skipDashFatigue = (unitMode == 18u) && (ev->statId == 96 || ev->statId == 93);
		int32_t bloodlust = 0;
		gStatSvc->readUnitStat(ctx, ev->ownerUnit, 168, 0, D2RL::Stats::ValueKind::Effective, &bloodlust);
		if (!skipDashFatigue && bloodlust <= 0) {
			const uint8_t band = QueryPlayerFatigueBand(ev->owner.id);
			if (band >= 1u && band <= 3u) {
				// Band 1: 25-49% (Winded), Band 2: 10-24% (Fatigued), Band 3: 0-9% (Exhausted)
				static constexpr int32_t kFrwPen[4] = { 0, 10, 22, 35 };
				static constexpr int32_t kActPen[4] = { 0,  8, 18, 30 };
				static constexpr int32_t kRecPen[4] = { 0,  4, 10, 16 };
				switch (ev->statId) {
				case 96:  delta -= kFrwPen[band]; break; // item_fastermovevelocity
				case 93:  delta -= kActPen[band]; break; // item_fasterattackrate
				case 105: delta -= kActPen[band]; break; // item_fastercastrate
				case 99:  delta -= kRecPen[band]; break; // item_fastergethitrate
				case 102: delta -= kRecPen[band]; break; // item_fasterblockrate
				default: break;
				}
			}
		}
	}

	// 2. Sorceress Conduction Boons & Busts (Players, Mercenaries & Summons)
	int32_t target0 = 0;
	if (gStatSvc->readUnitStat(ctx, ev->ownerUnit, 173, 0, D2RL::Stats::ValueKind::Effective, &target0) == D2RL::Stats::Result::Success) {
		const int32_t stance = target0 / 1000;
		if (stance >= 1 && stance <= 3) {
			int32_t packed = 0;
			if (gStatSvc->readUnitStat(ctx, ev->ownerUnit, 84, 0, D2RL::Stats::ValueKind::Effective, &packed) == D2RL::Stats::Result::Success && packed > 0) {
				const int32_t pBoon = packed / 1000;
				const int32_t pBust = std::max(0, (packed - pBoon * 1000) - 1);
				switch (ev->statId) {
				case 329: if (stance == 1) delta += pBoon; break;                                     // passive_fire_mastery
				case 330: if (stance == 2) delta += pBoon; break;                                     // passive_ltng_mastery
				case 331: if (stance == 3) delta += pBoon; break;                                     // passive_cold_mastery
				case 36:  if (stance == 3) delta += (pBoon * 5) / 6;
				          else if (stance == 1) delta -= (pBust * 5) / 6; break;                      // damageresist
				case 16:  if (stance == 3) delta += (pBoon * 20) / 3;
				          else if (stance == 2) delta -= (pBust * 10) / 3; break;                     // item_armor_percent
				case 27:  if (stance == 1) delta += (pBoon * 11) / 3; break;                          // manarecoverybonus
				case 96:  if (stance == 2) delta += (pBoon * 4) / 3;
				          else if (stance == 3) delta -= pBust; break;                                // item_fastermovevelocity
				case 105: if (stance == 1) delta += (pBoon * 4) / 3;
				          else if (stance == 3) delta -= (pBust * 2) / 3; break;                      // item_fastercastrate
				case 99:  if (stance == 2) delta += (pBoon * 4) / 3; break;                           // item_fastergethitrate
				case 102: if (stance == 2) delta += (pBoon * 4) / 3; break;                           // item_fasterblockrate
				default: break;
				}
			}
		}
	}

	// 3. Timed On-Block Shield Perks (Players only: FCR=105, FRW=96, Fire/Ltng/Cold Mastery=329/330/331)
	if (ev->owner.type == D2RL::Lifecycle::UnitType::Player &&
		(ev->statId == 96 || ev->statId == 105 || ev->statId == 329 || ev->statId == 330 || ev->statId == 331)) {
		delta += QueryOnBlockBonus(ev->owner.id, ev->statId);
	}

	// 4. Stand-Your-Ground Perks (Players only: Physical DR=36, IAS=93)
	if (ev->owner.type == D2RL::Lifecycle::UnitType::Player &&
		(ev->statId == 36 || ev->statId == 93) && IsPlayerPlanted(ev->owner.id)) {
		const uint16_t srcStat = (ev->statId == 36) ? static_cast<uint16_t>(303) : static_cast<uint16_t>(294);
		int32_t standVal = 0;
		gStatSvc->readUnitStat(ctx, ev->ownerUnit, srcStat, 0, D2RL::Stats::ValueKind::Effective, &standVal);
		if (standVal > 0) delta += standVal;
	}

	if (delta != 0) {
		if (delta < 0 && ev->owner.type == D2RL::Lifecycle::UnitType::Player) {
			int32_t floorVal = INT32_MIN;
			switch (ev->statId) {
			case 105: floorVal = -50; break; // item_fastercastrate
			case 96:  floorVal = -45; break; // item_fastermovevelocity
			case 93:  floorVal = -35; break; // item_fasterattackrate
			case 99:  floorVal = -25; break; // item_fastergethitrate
			case 102: floorVal = -25; break; // item_fasterblockrate
			default: break;
			}
			if (floorVal != INT32_MIN) {
				const int32_t target = ev->value + delta;
				ev->value = std::max(std::min(ev->value, floorVal), target);
				return;
			}
		}
		ev->value += delta;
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
						LogLine("[Expedition] 15s expired -> vanishing Totem portal guid=%u", guid);
						VanishObject(game, u, guid);
					}
				}
			}
			gTimedPortals.erase(gTimedPortals.begin() + static_cast<ptrdiff_t>(i));
		} else {
			// Lazily link town twin if it spawned after the field portal or had a wide GUID gap
			if (gTimedPortals[i].townGuid == 0 && gTimedPortals[i].fieldGuid != 0) {
				const uint32_t lateTown = FindTwinTownPortal(game, gTimedPortals[i].fieldGuid);
				if (lateTown != 0) {
					gTimedPortals[i].townGuid = lateTown;
					LogLine("[Expedition] Linked late town twin field=%u -> town=%u", gTimedPortals[i].fieldGuid, lateTown);
				}
			}
			// Keep field portal at dwMode=1 (non-clickable) in case opening animation transitions it to 2
			if (gTimedPortals[i].fieldGuid != 0) {
				Unit* fu = findUnit(game, 2, gTimedPortals[i].fieldGuid);
				if (fu) {
					uint32_t m = 0;
					SafeReadU32(reinterpret_cast<const uint8_t*>(fu) + 0x0C, &m);
					if (m == 2) SafeWriteU32(reinterpret_cast<uint8_t*>(fu) + 0x0C, 1);
				}
			}
			++i;
		}
	}
}

// =============================================================================
// Castalia Combat & Tactical Stamina Engine (25 Hz, All Players: Solo/Host/P2-P8)
//   1. Physical melee/ranged swings drain % of CURRENT Stamina (exponential
//      soft-landing curve — immediately visible, never slams to a 0% cliff):
//        * Light 1H (Daggers, Claws, Bows, Wands, Throwing Pots): 3.0% / swing
//        * Standard 1H (1H Swords, Axes, Maces, Scepters, Javs):  4.5% / swing
//        * Heavy 2H (2H Swords, Axes, Mauls, Polearms, Xbows):   7.5% / swing
//   2. Mobility dash skills (Paladin Charge 107, Barbarian Shield Slam 139,
//      Assassin Dragon Flight 275) drain % of MAX Stamina (hard traversal cost):
//        * 4.0% upfront + 6.0%/sec while dashing.
//   3. Front-Loaded Exponential Recovery (NEUTRAL=1 / WALK=2 outside Town):
//        * Below 50% Stamina: boosts recovery up to ~2x vanilla (0->50% in ~1.6s).
//        * Above 50% Stamina: full vanilla recovery (no upper taper).
//   4. Running (RUN=3): pure vanilla linear drain (weight-scaled, predictable).
//   - Spells (CAST=10), Town levels, and Barbarian Leap/Leap Attack/WW are excluded.
//   - Drain scaled down by Slower Stamina Drain (item_staminadrainpct=154);
//     recovery boost scaled up by Heal Stamina Plus (staminarecoverybonus=28).
// =============================================================================
static constexpr uint32_t kLightWeaponCodes[] = {
	D2RL::Items::MakeItemCode("6cb"), D2RL::Items::MakeItemCode("6hb"), D2RL::Items::MakeItemCode("6l7"), D2RL::Items::MakeItemCode("6lb"), D2RL::Items::MakeItemCode("6lw"), D2RL::Items::MakeItemCode("6s7"), D2RL::Items::MakeItemCode("6sb"), D2RL::Items::MakeItemCode("6sw"), D2RL::Items::MakeItemCode("7ar"), D2RL::Items::MakeItemCode("7bl"),
	D2RL::Items::MakeItemCode("7bw"), D2RL::Items::MakeItemCode("7cs"), D2RL::Items::MakeItemCode("7dg"), D2RL::Items::MakeItemCode("7di"), D2RL::Items::MakeItemCode("7gw"), D2RL::Items::MakeItemCode("7kr"), D2RL::Items::MakeItemCode("7lw"), D2RL::Items::MakeItemCode("7qr"), D2RL::Items::MakeItemCode("7tw"), D2RL::Items::MakeItemCode("7wb"),
	D2RL::Items::MakeItemCode("7wn"), D2RL::Items::MakeItemCode("7xf"), D2RL::Items::MakeItemCode("7yw"), D2RL::Items::MakeItemCode("8cb"), D2RL::Items::MakeItemCode("8hb"), D2RL::Items::MakeItemCode("8l8"), D2RL::Items::MakeItemCode("8lb"), D2RL::Items::MakeItemCode("8lw"), D2RL::Items::MakeItemCode("8s8"), D2RL::Items::MakeItemCode("8sb"),
	D2RL::Items::MakeItemCode("8sw"), D2RL::Items::MakeItemCode("9ar"), D2RL::Items::MakeItemCode("9bl"), D2RL::Items::MakeItemCode("9bw"), D2RL::Items::MakeItemCode("9cs"), D2RL::Items::MakeItemCode("9dg"), D2RL::Items::MakeItemCode("9di"), D2RL::Items::MakeItemCode("9gw"), D2RL::Items::MakeItemCode("9kr"), D2RL::Items::MakeItemCode("9lw"),
	D2RL::Items::MakeItemCode("9qr"), D2RL::Items::MakeItemCode("9tw"), D2RL::Items::MakeItemCode("9wb"), D2RL::Items::MakeItemCode("9wn"), D2RL::Items::MakeItemCode("9xf"), D2RL::Items::MakeItemCode("9yw"), D2RL::Items::MakeItemCode("am1"), D2RL::Items::MakeItemCode("am2"), D2RL::Items::MakeItemCode("am6"), D2RL::Items::MakeItemCode("am7"),
	D2RL::Items::MakeItemCode("amb"), D2RL::Items::MakeItemCode("amc"), D2RL::Items::MakeItemCode("axf"), D2RL::Items::MakeItemCode("bld"), D2RL::Items::MakeItemCode("btl"), D2RL::Items::MakeItemCode("bwn"), D2RL::Items::MakeItemCode("cbw"), D2RL::Items::MakeItemCode("ces"), D2RL::Items::MakeItemCode("clw"), D2RL::Items::MakeItemCode("d33"),
	D2RL::Items::MakeItemCode("dgr"), D2RL::Items::MakeItemCode("dir"), D2RL::Items::MakeItemCode("g33"), D2RL::Items::MakeItemCode("gpl"), D2RL::Items::MakeItemCode("gpm"), D2RL::Items::MakeItemCode("gps"), D2RL::Items::MakeItemCode("gwn"), D2RL::Items::MakeItemCode("hbw"), D2RL::Items::MakeItemCode("kri"), D2RL::Items::MakeItemCode("ktr"),
	D2RL::Items::MakeItemCode("lbb"), D2RL::Items::MakeItemCode("lbw"), D2RL::Items::MakeItemCode("lwb"), D2RL::Items::MakeItemCode("opl"), D2RL::Items::MakeItemCode("opm"), D2RL::Items::MakeItemCode("ops"), D2RL::Items::MakeItemCode("sbb"), D2RL::Items::MakeItemCode("sbw"), D2RL::Items::MakeItemCode("skr"), D2RL::Items::MakeItemCode("swb"),
	D2RL::Items::MakeItemCode("wnd"), D2RL::Items::MakeItemCode("wrb"), D2RL::Items::MakeItemCode("ywn"),
};

static constexpr uint32_t kHeavy2HWeaponCodes[] = {
	D2RL::Items::MakeItemCode("6bs"), D2RL::Items::MakeItemCode("6cs"), D2RL::Items::MakeItemCode("6ls"), D2RL::Items::MakeItemCode("6ss"), D2RL::Items::MakeItemCode("6ws"), D2RL::Items::MakeItemCode("7ba"),
	D2RL::Items::MakeItemCode("7br"), D2RL::Items::MakeItemCode("7bt"), D2RL::Items::MakeItemCode("7ga"), D2RL::Items::MakeItemCode("7gi"), D2RL::Items::MakeItemCode("7gm"), D2RL::Items::MakeItemCode("7h7"), D2RL::Items::MakeItemCode("7la"), D2RL::Items::MakeItemCode("7m7"), D2RL::Items::MakeItemCode("7o7"), D2RL::Items::MakeItemCode("7p7"),
	D2RL::Items::MakeItemCode("7pa"), D2RL::Items::MakeItemCode("7s8"), D2RL::Items::MakeItemCode("7sr"), D2RL::Items::MakeItemCode("7st"), D2RL::Items::MakeItemCode("7tr"), D2RL::Items::MakeItemCode("7vo"), D2RL::Items::MakeItemCode("7wc"), D2RL::Items::MakeItemCode("8bs"), D2RL::Items::MakeItemCode("8cs"),
	D2RL::Items::MakeItemCode("8ls"), D2RL::Items::MakeItemCode("8ss"), D2RL::Items::MakeItemCode("8ws"), D2RL::Items::MakeItemCode("9b7"), D2RL::Items::MakeItemCode("9ba"), D2RL::Items::MakeItemCode("9br"), D2RL::Items::MakeItemCode("9bt"),
	D2RL::Items::MakeItemCode("9ga"), D2RL::Items::MakeItemCode("9gi"), D2RL::Items::MakeItemCode("9gm"), D2RL::Items::MakeItemCode("9h9"), D2RL::Items::MakeItemCode("9la"), D2RL::Items::MakeItemCode("9m9"), D2RL::Items::MakeItemCode("9p9"), D2RL::Items::MakeItemCode("9pa"), D2RL::Items::MakeItemCode("9s8"), D2RL::Items::MakeItemCode("9sr"),
	D2RL::Items::MakeItemCode("9st"), D2RL::Items::MakeItemCode("9tr"), D2RL::Items::MakeItemCode("9vo"), D2RL::Items::MakeItemCode("9wc"), D2RL::Items::MakeItemCode("am3"), D2RL::Items::MakeItemCode("am4"), D2RL::Items::MakeItemCode("am8"), D2RL::Items::MakeItemCode("am9"), D2RL::Items::MakeItemCode("amd"), D2RL::Items::MakeItemCode("ame"),
	D2RL::Items::MakeItemCode("bar"), D2RL::Items::MakeItemCode("bax"), D2RL::Items::MakeItemCode("brn"), D2RL::Items::MakeItemCode("bst"), D2RL::Items::MakeItemCode("btx"), D2RL::Items::MakeItemCode("cst"), D2RL::Items::MakeItemCode("gax"), D2RL::Items::MakeItemCode("gix"), D2RL::Items::MakeItemCode("gma"), D2RL::Items::MakeItemCode("hal"),
	D2RL::Items::MakeItemCode("hst"), D2RL::Items::MakeItemCode("lax"), D2RL::Items::MakeItemCode("lst"), D2RL::Items::MakeItemCode("mau"), D2RL::Items::MakeItemCode("msf"), D2RL::Items::MakeItemCode("pax"), D2RL::Items::MakeItemCode("pik"),
	D2RL::Items::MakeItemCode("scy"), D2RL::Items::MakeItemCode("spr"), D2RL::Items::MakeItemCode("spt"), D2RL::Items::MakeItemCode("sst"), D2RL::Items::MakeItemCode("tri"), D2RL::Items::MakeItemCode("vou"), D2RL::Items::MakeItemCode("wsc"), D2RL::Items::MakeItemCode("wst"),
};

static constexpr uint32_t kCrossbowCodes[] = {
	D2RL::Items::MakeItemCode("lxb"), D2RL::Items::MakeItemCode("mxb"), D2RL::Items::MakeItemCode("hxb"), D2RL::Items::MakeItemCode("rxb"),
	D2RL::Items::MakeItemCode("8lx"), D2RL::Items::MakeItemCode("8mx"), D2RL::Items::MakeItemCode("8hx"), D2RL::Items::MakeItemCode("8rx"),
	D2RL::Items::MakeItemCode("6lx"), D2RL::Items::MakeItemCode("6mx"), D2RL::Items::MakeItemCode("6hx"), D2RL::Items::MakeItemCode("6rx"),
};

struct CombatStamState {
	bool     inPhysAttack    = false;
	uint32_t holdTicks       = 0;
	uint32_t lastMode        = 0;
	int32_t  lastSkillId     = -1;
	bool     inBlock         = false;
	uint32_t lastBlockTick   = 0;
	uint32_t stationaryTicks = 0;
	bool     isPlanted       = false;
	bool     wasInSeqMode    = false;
};

static std::unordered_map<uint32_t, CombatStamState> gCombatStam;

static bool IsPhysicalAttackMode(uint32_t mode) {
	switch (mode) {
	case 7:  // ATTACK1
	case 8:  // ATTACK2
	case 11: // THROW
	case 12: // KICK
	case 13: // SKILL1
	case 14: // SKILL2
	case 15: // SKILL3
	case 16: // SKILL4
	case 18: // SEQUENCE
		return true;
	default:
		return false;
	}
}

static bool IsMobilityDashSkill(uint16_t sid) {
	return sid == 107 || sid == 148 || sid == 275; // Charge, Shield Slam (Stun slot), Dragon Flight
}

static bool IsExcludedCombatStamSkill(uint16_t sid) {
	// Barbarian Leap(132), Leap Attack(143), Whirlwind(151) already drain via Bar Stamina Reflex;
	// also exclude utility/portal skills just in case.
	return sid == 132 || sid == 143 || sid == 151 || sid == 219 || sid == 220 || sid == 221 || sid == 411;
}

static bool CodeInList(uint32_t code, const uint32_t* arr, size_t count) {
	for (size_t i = 0; i < count; ++i) {
		if (arr[i] == code) return true;
	}
	return false;
}

static int32_t DetermineWeaponSwingPermille(Unit* player, uint32_t playerGuid) {
	// Prefer exact equipped weapon inspection for the local player via PluginSDK InventoryService/ItemService.
	if (gCtx && gInvSvc && gInvSvc->getLocalPlayer && gInvSvc->getEquippedItem &&
		gItemSvc && gItemSvc->getItemInfo && playerGuid == gTrackedPlayerGuid) {
		D2RL::PlayerHandle hPlayer = D2RL::InvalidPlayerHandle;
		if (gInvSvc->getLocalPlayer(gCtx, &hPlayer) == D2RL::Inventory::Result::Success &&
			hPlayer != D2RL::InvalidPlayerHandle) {
			// Check both weapon hand slots (4 = Right Arm, 5 = Left Arm) for Crossbows first:
			// Crossbows are mechanical windlass weapons — exempt from firing Stamina consumption (0%).
			for (uint8_t loc : { static_cast<uint8_t>(4), static_cast<uint8_t>(5) }) {
				D2RL::ItemHandle hItem = D2RL::InvalidItemHandle;
				if (gInvSvc->getEquippedItem(gCtx, hPlayer, loc, &hItem) == D2RL::Inventory::Result::Success &&
					hItem != D2RL::InvalidItemHandle) {
					D2RL::Items::ItemInfo info{};
					info.structSize = D2RL::Items::ItemInfoSize;
					if (gItemSvc->getItemInfo(gCtx, hItem, &info) == D2RL::Items::Result::Success && info.code != 0) {
						if (CodeInList(info.code, kCrossbowCodes, sizeof(kCrossbowCodes) / sizeof(kCrossbowCodes[0]))) {
							return 0; // Crossbows: 0% Stamina drain on fire
						}
					}
				}
			}
			D2RL::ItemHandle hItem = D2RL::InvalidItemHandle;
			// BodyLoc 4 = Right Arm (rarm)
			if (gInvSvc->getEquippedItem(gCtx, hPlayer, 4, &hItem) == D2RL::Inventory::Result::Success &&
				hItem != D2RL::InvalidItemHandle) {
				D2RL::Items::ItemInfo info{};
				info.structSize = D2RL::Items::ItemInfoSize;
				if (gItemSvc->getItemInfo(gCtx, hItem, &info) == D2RL::Items::Result::Success && info.code != 0) {
					if (CodeInList(info.code, kLightWeaponCodes, sizeof(kLightWeaponCodes) / sizeof(kLightWeaponCodes[0]))) {
						return 30; // 3.0% Current Stamina
					}
					if (CodeInList(info.code, kHeavy2HWeaponCodes, sizeof(kHeavy2HWeaponCodes) / sizeof(kHeavy2HWeaponCodes[0]))) {
						return 75; // 7.5% Current Stamina
					}
				}
			}
		}
	}
	// Fallback (and covers 2H Swords & remote P2-P8 players): secondary_maxdamage (stat 24) > 0 => Heavy 2H.
	int32_t secMaxDmg = 0;
	if (gStatSvc && gStatSvc->readUnitStat &&
		gStatSvc->readUnitStat(gCtx, player, 24, 0, D2RL::Stats::ValueKind::Effective, &secMaxDmg) == D2RL::Stats::Result::Success &&
		secMaxDmg > 0) {
		return 75; // 7.5% Current Stamina
	}
	return 45; // 4.5% Current Stamina (Standard 1H)
}

struct CombatStamTask {
	Game*    game;
	uint32_t guid;
	int32_t  signedDelta; // negative = drain, positive = boost
	bool     allowZero;   // true for dashes/sprinting; false soft-floors swings at 1 Stamina (256)
};

static void __cdecl ApplyCombatStamCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<CombatStamTask> task(static_cast<CombatStamTask*>(userData));
	if (!task || !ctx || !gBase || !gStatSvc || !gStatSvc->readUnitStat || !gStatSvc->setUnitStat) return;
	if (!task->game || task->game != gLastGame) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;
	int32_t stam = 0, maxStam = 0;
	if (gStatSvc->readUnitStat(ctx, player, 10, 0, D2RL::Stats::ValueKind::Effective, &stam) != D2RL::Stats::Result::Success) return;
	if (gStatSvc->readUnitStat(ctx, player, 11, 0, D2RL::Stats::ValueKind::Effective, &maxStam) != D2RL::Stats::Result::Success) return;
	if (maxStam < 256) return;

	int64_t nextVal = static_cast<int64_t>(stam) + static_cast<int64_t>(task->signedDelta);
	if (task->signedDelta < 0) {
		const int64_t floorVal = task->allowZero ? 0 : std::min<int64_t>(stam, 256);
		if (nextVal < floorVal) nextVal = floorVal;
	} else {
		if (nextVal > maxStam) nextVal = maxStam;
	}
	const int32_t newStam = static_cast<int32_t>(nextVal);
	if (newStam != stam) {
		gStatSvc->setUnitStat(ctx, player, 10, 0, newStam);
	}
}

static void QueueCombatStamDelta(Game* game, uint32_t guid, int32_t signedDelta, bool allowZero) {
	if (signedDelta == 0 || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto* task = new CombatStamTask{ game, guid, signedDelta, allowZero };
	if (gThreadSvc->runOnGameThread(gCtx, &ApplyCombatStamCb, task) != D2RL::Threads::Result::Success) {
		delete task;
	}
}

struct RecoupHealTask {
	Game*    game;
	uint32_t guid;
	int32_t  addLife256;
	int32_t  addMana256;
};

static void __cdecl ApplyRecoupHealCb(const D2RL::PluginContext* ctx, void* userData) noexcept;

static void __fastcall ProcessPlayerCombatStaminaCb(Game* game, Unit* player, void* /*ctx*/) {
	if (!player || !gCtx || !gBase || !gStatSvc || !gStatSvc->readUnitStat || !gStatSvc->setUnitStat) return;

	uint32_t guid = 0;
	uint32_t dwMode = 0;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x08, &guid) || guid == 0) return;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x0C, &dwMode)) return;

	if (guid == gTrackedPlayerGuid) {
		gLastServerPlayerUnit.store(static_cast<void*>(player), std::memory_order_relaxed);
	}

	// Expire timed On-Block buffs in ALL zones (including Town) so stats & LCS snap back cleanly at 3s / 4s
	{
		bool needRefresh = false;
		const uint64_t nowMs = GetTickCount64();
		{
			std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
			auto it = gOnBlockBuffs.find(guid);
			if (it != gOnBlockBuffs.end()) {
				auto& b = it->second;
				if (b.expire4sMs != 0 && nowMs >= b.expire4sMs) {
					b.expire4sMs = 0;
					b.dmgPct = b.firePct = b.ltngPct = b.coldPct = b.fcr = 0;
					needRefresh = true;
				}
				if (b.expire3sMs != 0 && nowMs >= b.expire3sMs) {
					b.expire3sMs = 0;
					b.frw = 0;
					needRefresh = true;
				}
				if (b.expire4sMs == 0 && b.expire3sMs == 0) {
					gOnBlockBuffs.erase(it);
				}
			}
		}
		if (needRefresh) {
			QueueRefreshOnBlockStats(game, guid);
		}
	}

	// Skip Town levels
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	Room* room = unitRoom(player);
	if (!room) return;
	const int lvl = roomLevel(room);
	if (lvl <= 0 || IsTownLevel(lvl)) {
		auto it = gCombatStam.find(guid);
		if (it != gCombatStam.end()) {
			if (it->second.isPlanted) {
				SetPlayerPlanted(guid, false);
				QueueRefreshStandStats(game, guid);
			}
			it->second = CombatStamState{};
		}
		return;
	}

	auto& st = gCombatStam[guid];

	// --- Stand-Your-Ground (Stationary 1.5s tracker, moving/dead modes clear immediately) ---
	{
		const bool movingOrDead = (dwMode == 0 || dwMode == 2 || dwMode == 3 || dwMode == 6 || dwMode == 17 || dwMode == 18);
		if (movingOrDead) {
			st.stationaryTicks = 0;
			if (st.isPlanted) {
				st.isPlanted = false;
				SetPlayerPlanted(guid, false);
				QueueRefreshStandStats(game, guid);
			}
		} else {
			if (st.stationaryTicks < kStandPlantedTicks) {
				++st.stationaryTicks;
			}
			if (st.stationaryTicks >= kStandPlantedTicks && !st.isPlanted) {
				st.isPlanted = true;
				SetPlayerPlanted(guid, true);
				QueueRefreshStandStats(game, guid);
			}
		}
	}

	// Refresh cached crossbow state for local player (used lock-free by OnCastaliaStatRule stat 81)
	if (guid == gTrackedPlayerGuid && (gTickCount % 5) == 0 &&
		gInvSvc && gInvSvc->getLocalPlayer && gInvSvc->getEquippedItem && gItemSvc && gItemSvc->getItemInfo) {
		bool xbow = false;
		D2RL::PlayerHandle hPlayer = D2RL::InvalidPlayerHandle;
		if (gInvSvc->getLocalPlayer(gCtx, &hPlayer) == D2RL::Inventory::Result::Success &&
			hPlayer != D2RL::InvalidPlayerHandle) {
			for (uint8_t loc : { static_cast<uint8_t>(4), static_cast<uint8_t>(5) }) {
				D2RL::ItemHandle hItem = D2RL::InvalidItemHandle;
				if (gInvSvc->getEquippedItem(gCtx, hPlayer, loc, &hItem) == D2RL::Inventory::Result::Success &&
					hItem != D2RL::InvalidItemHandle) {
					D2RL::Items::ItemInfo info{};
					info.structSize = D2RL::Items::ItemInfoSize;
					if (gItemSvc->getItemInfo(gCtx, hItem, &info) == D2RL::Items::Result::Success &&
						CodeInList(info.code, kCrossbowCodes, sizeof(kCrossbowCodes) / sizeof(kCrossbowCodes[0]))) {
						xbow = true;
						break;
					}
				}
			}
		}
		gLocalPlayerHasCrossbow.store(xbow, std::memory_order_relaxed);
	}

	// --- True On-Block Detection (PLRMODE_BLOCK = 9, rising edge with 6-tick debounce) ---
	if (dwMode == 9) {
		if (!st.inBlock && (gTickCount - st.lastBlockTick) >= 6) {
			st.inBlock = true;
			st.lastBlockTick = gTickCount;
			int32_t stamBlock = 0, lifeBlock = 0, manaBlock = 0;
			gStatSvc->readUnitStat(gCtx, player, 266, 0, D2RL::Stats::ValueKind::Effective, &stamBlock);
			gStatSvc->readUnitStat(gCtx, player, 314, 0, D2RL::Stats::ValueKind::Effective, &lifeBlock);
			gStatSvc->readUnitStat(gCtx, player, 296, 0, D2RL::Stats::ValueKind::Effective, &manaBlock);
			if (stamBlock > 0) {
				QueueCombatStamDelta(game, guid, stamBlock * 256, false);
			}
			if ((lifeBlock > 0 || manaBlock > 0) && gThreadSvc && gThreadSvc->runOnGameThread) {
				auto* task = new RecoupHealTask{ game, guid, lifeBlock * 256, manaBlock * 256 };
				if (gThreadSvc->runOnGameThread(gCtx, &ApplyRecoupHealCb, task) != D2RL::Threads::Result::Success) {
					delete task;
				}
			}

			int32_t bDmg = 0, bLtng = 0, bElem = 0, bCold = 0, bFcr = 0, bFrw = 0;
			gStatSvc->readUnitStat(gCtx, player, 297, 0, D2RL::Stats::ValueKind::Effective, &bDmg);
			gStatSvc->readUnitStat(gCtx, player, 298, 0, D2RL::Stats::ValueKind::Effective, &bLtng);
			gStatSvc->readUnitStat(gCtx, player, 299, 0, D2RL::Stats::ValueKind::Effective, &bElem);
			gStatSvc->readUnitStat(gCtx, player, 300, 0, D2RL::Stats::ValueKind::Effective, &bCold);
			gStatSvc->readUnitStat(gCtx, player, 301, 0, D2RL::Stats::ValueKind::Effective, &bFcr);
			gStatSvc->readUnitStat(gCtx, player, 302, 0, D2RL::Stats::ValueKind::Effective, &bFrw);
			if (bDmg > 0 || bLtng > 0 || bElem > 0 || bCold > 0 || bFcr > 0 || bFrw > 0) {
				const uint64_t nowMs = GetTickCount64();
				{
					std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
					auto& b = gOnBlockBuffs[guid];
					if (bDmg > 0 || bLtng > 0 || bElem > 0 || bCold > 0 || bFcr > 0) {
						b.expire4sMs = nowMs + 4000;
						b.dmgPct  = bDmg;
						b.firePct = bElem;
						b.ltngPct = bLtng + bElem;
						b.coldPct = bCold + bElem;
						b.fcr     = bFcr;
					}
					if (bFrw > 0) {
						b.expire3sMs = nowMs + 3000;
						b.frw = bFrw;
					}
				}
				QueueRefreshOnBlockStats(game, guid);
			}
			if (gOnBlockLogCount.fetch_add(1, std::memory_order_relaxed) < 20) {
				LogLine("[Castalia] OnBlock guid=%u stam=+%d hp=+%d mp=+%d dmg=%d%% elem=%d/%d/%d%% fcr=%d frw=%d",
					guid, stamBlock, lifeBlock, manaBlock, bDmg, bElem, bLtng + bElem, bCold + bElem, bFcr, bFrw);
			}
		}
	} else {
		st.inBlock = false;
	}

	// --- Barbarian Bloodlust (skill_chillingarmor=168 > 0): 1-Stamina Floor ---
	// Keeps stamina >= 384 (1.5 visible stamina) so vanilla RUN=3 drain (~15-30 raw/tick) never crosses 0
	// into the forced-walk animation while still granting full low-stamina Barbarian Pendulum bonuses.
	int32_t bloodlust = 0;
	gStatSvc->readUnitStat(gCtx, player, 168, 0, D2RL::Stats::ValueKind::Effective, &bloodlust);
	if (bloodlust > 0) {
		int32_t bStam = 0, bMax = 0;
		if (gStatSvc->readUnitStat(gCtx, player, 10, 0, D2RL::Stats::ValueKind::Effective, &bStam) == D2RL::Stats::Result::Success &&
			gStatSvc->readUnitStat(gCtx, player, 11, 0, D2RL::Stats::ValueKind::Effective, &bMax) == D2RL::Stats::Result::Success &&
			bMax >= 512 && bStam < 384) {
			QueueCombatStamDelta(game, guid, 384 - bStam, false);
		}
	}

	// Server-authoritative Stamina Fatigue band tracking (0=Fresh, 1=Winded, 2=Fatigued, 3=Exhausted).
	// Refreshes FRW/IAS/FCR/FHR/FBR on both sides and broadcasts to all Co-Op peers only on band transition.
	{
		int32_t fStam = 0, fMax = 0;
		uint8_t newBand = 0u;
		const uint8_t prevBand = QueryPlayerFatigueBand(guid);
		if (bloodlust <= 0 &&
			gStatSvc->readUnitStat(gCtx, player, 10, 0, D2RL::Stats::ValueKind::Effective, &fStam) == D2RL::Stats::Result::Success &&
			gStatSvc->readUnitStat(gCtx, player, 11, 0, D2RL::Stats::ValueKind::Effective, &fMax) == D2RL::Stats::Result::Success &&
			fMax >= 256) {
			const int32_t fPct = std::clamp((fStam * 100) / fMax, 0, 100);
			newBand = ComputeFatigueBand(fPct, prevBand, false);
		}
		if (newBand != prevBand) {
			{
				std::lock_guard<std::mutex> lk(gFatigueBandMutex);
				gPlayerFatigueBand[guid] = newBand;
			}
			QueueRefreshFatigueBandStats(game, guid, newBand);
		}
	}

	// Refresh FRW(96) & IAS(93) on both Server and Client whenever entering/exiting Charge/Shield Slam (dwMode == 18)
	// so Stamina Fatigue cleanly suspends during dash movement and snaps right back on exit.
	const bool inSeqNow = (dwMode == 18u);
	if (inSeqNow != st.wasInSeqMode) {
		st.wasInSeqMode = inSeqNow;
		if (bloodlust <= 0) {
			QueueRefreshDashFatigueStats(game, guid);
		}
	}

	// --- Non-attack modes: Front-Loaded Exponential Recovery (NEUTRAL=1, WALK=2); RUN=3 uses pure vanilla linear drain ---
	if (!IsPhysicalAttackMode(dwMode)) {
		st.inPhysAttack = false;
		st.holdTicks = 0;
		st.lastMode = dwMode;
		st.lastSkillId = -1;

		if (dwMode != 1 && dwMode != 2) return;
		// Throttle continuous recovery shaping to 12.5 Hz (every 2 ticks) to keep game-thread queue light
		if ((gTickCount & 1u) != 0) return;

		int32_t stam = 0, maxStam = 0;
		if (gStatSvc->readUnitStat(gCtx, player, 10, 0, D2RL::Stats::ValueKind::Effective, &stam) != D2RL::Stats::Result::Success) return;
		if (gStatSvc->readUnitStat(gCtx, player, 11, 0, D2RL::Stats::ValueKind::Effective, &maxStam) != D2RL::Stats::Result::Success) return;
		if (maxStam < 256 || stam >= maxStam) return;

		const int32_t stamPct = std::clamp((stam * 100) / maxStam, 0, 100);
		const int32_t modeScale = (dwMode == 1) ? 2 : 1; // Standing = 2x Walking (matches vanilla)
		int32_t recBonus = 0;
		gStatSvc->readUnitStat(gCtx, player, 28, 0, D2RL::Stats::ValueKind::Effective, &recBonus);
		const int32_t clampedRec = std::clamp(recBonus, 0, 400);
		// Vanilla 2-tick regen baseline: 0.78% * modeScale (NEUTRAL = 1.56%, WALK = 0.78%)
		const int64_t baseTwoTick = (static_cast<int64_t>(maxStam) * 78 * modeScale * (100 + clampedRec)) / 1000000;

		if (stamPct < 50) {
			// Front-loaded boost: up to +100% extra at 0% Stamina, tapering to 0 at 50%
			const int64_t boost = (baseTwoTick * (50 - stamPct)) / 50;
			if (boost >= 1) {
				QueueCombatStamDelta(game, guid, static_cast<int32_t>(boost), false);
			}
		}
		return;
	}

	// --- Physical Attack & Mobility Dash Modes ---
	uint16_t usedId = 0xFFFF;
	if (gInfoOff >= 0) {
		uintptr_t infoPtr = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(player) + gInfoOff, &infoPtr) && infoPtr > 0x10000) {
			uintptr_t pUsed = 0;
			SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x18, &pUsed);
			if (!ReadSkillNodeId(pUsed, &usedId)) {
				uintptr_t pLeft = 0;
				SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x08, &pLeft);
				ReadSkillNodeId(pLeft, &usedId);
			}
		}
	}

	if (usedId != 0xFFFF && IsExcludedCombatStamSkill(usedId)) {
		st.inPhysAttack = true;
		st.lastMode = dwMode;
		st.lastSkillId = static_cast<int32_t>(usedId);
		return;
	}

	const bool isDash = (usedId != 0xFFFF && IsMobilityDashSkill(usedId));
	const bool modeSwitched = st.inPhysAttack && !isDash && (dwMode != st.lastMode) && (st.holdTicks >= 6);
	const bool freshAction = (!st.inPhysAttack) || (usedId != 0xFFFF && static_cast<int32_t>(usedId) != st.lastSkillId) || modeSwitched;

	int32_t permilleX10 = 0; // units of 0.01% (e.g. 400 = 4.0%)
	if (freshAction) {
		st.inPhysAttack = true;
		st.holdTicks = 1;
		st.lastMode = dwMode;
		st.lastSkillId = (usedId != 0xFFFF) ? static_cast<int32_t>(usedId) : -1;
		if (isDash) {
			permilleX10 = 400; // 4.0% MAX Stamina upfront on Charge / Shield Slam / Dragon Flight
		} else {
			permilleX10 = DetermineWeaponSwingPermille(player, guid) * 10;
		}
	} else {
		++st.holdTicks;
		st.lastMode = dwMode;
		if (st.holdTicks >= 16) {
			// Held-button repeat cadence (0.64s): smooth 4.0% MAX Stamina pulse for held Charge/Shield Slam
			// (matches the natural feel & zero rubber-banding of Shield Slam) or weapon swing cost for melee.
			st.holdTicks = 0;
			permilleX10 = isDash ? 400 : (DetermineWeaponSwingPermille(player, guid) * 10);
		}
	}

	if (permilleX10 <= 0) return;

	int32_t stam = 0, maxStam = 0, drainPct = 0;
	if (gStatSvc->readUnitStat(gCtx, player, 10, 0, D2RL::Stats::ValueKind::Effective, &stam) != D2RL::Stats::Result::Success) return;
	if (gStatSvc->readUnitStat(gCtx, player, 11, 0, D2RL::Stats::ValueKind::Effective, &maxStam) != D2RL::Stats::Result::Success) return;
	if (maxStam < 256 || stam <= 0) return;

	gStatSvc->readUnitStat(gCtx, player, 154, 0, D2RL::Stats::ValueKind::Effective, &drainPct);
	const int32_t clampedDrain = std::clamp(drainPct, 0, 200);

	// Mobility dashes burn % of MAX Stamina (hard traversal cost); regular swings burn % of CURRENT Stamina.
	const int64_t basePool = isDash ? static_cast<int64_t>(maxStam) : static_cast<int64_t>(stam);
	int64_t cost = (basePool * permilleX10) / 10000;
	cost = (cost * 100) / (100 + clampedDrain);
	if (cost < 1) cost = 1;

	QueueCombatStamDelta(game, guid, -static_cast<int32_t>(cost), isDash && bloodlust <= 0);
}

static std::unordered_map<uint64_t, uint32_t> gChargeReplenishSec;

struct ChargeIncrementEntry {
	uint32_t layer;
	int32_t  oldVal;
	int32_t  newVal;
	int32_t  oldCur;
	int32_t  maxChg;
};

struct ChargeIncrementBatch {
	uint8_t              loc = 0;
	uint32_t             intervalSec = 0;
	int32_t              repRate = 0;
	uint32_t             itemGuid = 0;
	uint32_t             count = 0;
	ChargeIncrementEntry entries[8]{};
};

static int PatchChargeInStatArray(uintptr_t statListPtr, int32_t arrOff, const ChargeIncrementEntry& e) noexcept {
	if (statListPtr <= 0x10000 || arrOff < 0) return 0;
	uintptr_t arrPtr = 0;
	uint32_t countWord = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(statListPtr) + arrOff, &arrPtr)) return 0;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(statListPtr) + arrOff + 8, &countWord)) return 0;
	const uint16_t count = static_cast<uint16_t>(countWord & 0xFFFF);
	if (arrPtr <= 0x10000 || (arrPtr & 0x3) != 0 || count == 0 || count > 512) return 0;

	int patched = 0;
	for (uint16_t i = 0; i < count; ++i) {
		uint32_t head = 0, valU = 0;
		uint8_t* elem = reinterpret_cast<uint8_t*>(arrPtr) + static_cast<size_t>(i) * static_cast<size_t>(gStatStride);
		if (!SafeReadU32(elem + gStatIdOff, &head) || !SafeReadU32(elem + gStatValOff, &valU)) return patched;
		const uint16_t statId = static_cast<uint16_t>((head >> gStatIdShift) & 0xFFFF);
		const int32_t val = static_cast<int32_t>(valU);
		if (statId == 204 && val == e.oldVal) {
			*reinterpret_cast<int32_t*>(elem + gStatValOff) = e.newVal;
			++patched;
		}
	}
	return patched;
}

static void __cdecl ApplyChargeIncrementCb(const D2RL::PluginContext* ctx, Unit* nativeItem, void* userData) noexcept {
	if (!ctx || !nativeItem || !userData || !gStatProbed || gStatListOff < 0) return;
	auto* batch = static_cast<ChargeIncrementBatch*>(userData);
	uint32_t uGuid = 0;
	if (SafeReadU32(reinterpret_cast<const uint8_t*>(nativeItem) + 0x08, &uGuid)) {
		batch->itemGuid = uGuid;
	}
	uintptr_t slPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(nativeItem) + gStatListOff, &slPtr) || slPtr <= 0x10000) {
		return;
	}
	// Collect all unique StatList nodes reachable from StatListEx (+0x00..+0x120) and 1-hop links (+0x40..+0x70).
	uintptr_t visited[48]{};
	uint32_t  nVisited = 0;
	auto addNode = [&](uintptr_t p) {
		if (p <= 0x10000 || (p & 0x7) != 0 || p == slPtr || nVisited >= 48) return;
		for (uint32_t k = 0; k < nVisited; ++k) {
			if (visited[k] == p) return;
		}
		visited[nVisited++] = p;
	};
	for (int32_t pOff = 0x00; pOff <= 0x120; pOff += 0x08) {
		if (pOff == gBaseStatArrOff || pOff == gFullStatArrOff) continue;
		uintptr_t subPtr = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(slPtr) + pOff, &subPtr)) {
			addNode(subPtr);
		}
	}
	const uint32_t firstWave = nVisited;
	for (uint32_t idx = 0; idx < firstWave && nVisited < 48; ++idx) {
		for (int32_t pOff = 0x40; pOff <= 0x70; pOff += 0x08) {
			uintptr_t nextPtr = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(visited[idx]) + pOff, &nextPtr)) {
				addNode(nextPtr);
			}
		}
	}

	for (uint32_t i = 0; i < batch->count; ++i) {
		const auto& e = batch->entries[i];
		int nFull = PatchChargeInStatArray(slPtr, gFullStatArrOff, e);
		int nBase = PatchChargeInStatArray(slPtr, gBaseStatArrOff, e);
		int nSub  = 0;
		for (uint32_t k = 0; k < nVisited; ++k) {
			nSub += PatchChargeInStatArray(visited[k], gBaseStatArrOff, e);
			nSub += PatchChargeInStatArray(visited[k], gFullStatArrOff, e);
		}
		if (gStatSvc && gStatSvc->refreshUnitStat) {
			gStatSvc->refreshUnitStat(ctx, nativeItem, 204);
		}
		LogLine("[Castalia] ChargeReplenish: loc=%u layer=%u %d->%d/%d (rep=%d every %us) patched(full=%d base=%d sub=%d nodes=%u)",
			static_cast<unsigned>(batch->loc), e.layer, e.oldCur, e.newVal & 0xFF, e.maxChg,
			batch->repRate, batch->intervalSec, nFull, nBase, nSub, nVisited);
	}
}

static void FillItemChargesToMax(D2RL::ItemHandle hItem) noexcept {
	if (!gCtx || !gItemSvc || !gItemSvc->getItemDetails || !gItemSvc->editNativeItem) return;
	if (hItem == D2RL::InvalidItemHandle) return;
	D2RL::Items::ItemDetails details{};
	details.structSize = D2RL::Items::ItemDetailsSize;
	D2RL::Items::ItemStatValue statsBuf[64]{};
	if (gItemSvc->getItemDetails(gCtx, hItem, &details, statsBuf, 64) != D2RL::Items::Result::Success ||
		details.statCount == 0) {
		return;
	}
	const uint32_t nStats = std::min<uint32_t>(details.statCount, 64);
	ChargeIncrementBatch batch{};
	batch.loc = 0;
	for (uint32_t i = 0; i < nStats; ++i) {
		const auto& sv = statsBuf[i];
		if (sv.statId == 204 && batch.count < 8) { // item_charged_skill (Encode=3: low byte=cur, next byte=max)
			const int32_t cur = sv.value & 0xFF;
			const int32_t mx  = (sv.value >> 8) & 0xFF;
			if (mx > 0 && cur < mx) {
				auto& e = batch.entries[batch.count++];
				e.layer  = sv.layer;
				e.oldVal = sv.value;
				e.oldCur = cur;
				e.maxChg = mx;
				e.newVal = (mx << 8) | mx;
			}
		}
	}
	if (batch.count > 0) {
		gItemSvc->editNativeItem(gCtx, hItem, &ApplyChargeIncrementCb, &batch);
	}
}

static int32_t gClientInvOff      = -1;
static int32_t gClientInvFirstOff = -1;
static int32_t gClientItemNextOff = -1;

static void PatchStatListAllNodesForCharge(
	uintptr_t slPtr,
	int32_t baseArrOff,
	int32_t fullArrOff,
	const ChargeIncrementEntry& e,
	int* outFull,
	int* outBase,
	int* outSub
) noexcept {
	uintptr_t visited[48]{};
	uint32_t  nVisited = 0;
	auto addNode = [&](uintptr_t p) {
		if (p <= 0x10000 || (p & 0x7) != 0 || p == slPtr || nVisited >= 48) return;
		for (uint32_t k = 0; k < nVisited; ++k) {
			if (visited[k] == p) return;
		}
		visited[nVisited++] = p;
	};
	for (int32_t pOff = 0x00; pOff <= 0x120; pOff += 0x08) {
		if (pOff == baseArrOff || pOff == fullArrOff) continue;
		uintptr_t subPtr = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(slPtr) + pOff, &subPtr)) {
			addNode(subPtr);
		}
	}
	const uint32_t firstWave = nVisited;
	for (uint32_t idx = 0; idx < firstWave && nVisited < 48; ++idx) {
		for (int32_t pOff = 0x40; pOff <= 0x70; pOff += 0x08) {
			uintptr_t nextPtr = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(visited[idx]) + pOff, &nextPtr)) {
				addNode(nextPtr);
			}
		}
	}
	const int nFull = PatchChargeInStatArray(slPtr, fullArrOff, e);
	const int nBase = PatchChargeInStatArray(slPtr, baseArrOff, e);
	int nSub = 0;
	for (uint32_t k = 0; k < nVisited; ++k) {
		nSub += PatchChargeInStatArray(visited[k], baseArrOff, e);
		nSub += PatchChargeInStatArray(visited[k], fullArrOff, e);
	}
	if (outFull) *outFull = nFull;
	if (outBase) *outBase = nBase;
	if (outSub)  *outSub  = nSub;
}

static void __cdecl PatchClientItemChargesUiCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	auto* task = static_cast<CastaliaChargeSyncPacket*>(userData);
	if (!task) return;
	CastaliaChargeSyncPacket pkt = *task;
	delete task;

	if (!ctx || pkt.itemGuid == 0) return;
	void* clientPlayer = gLastClientPlayerUnit.load(std::memory_order_relaxed);
	if (!clientPlayer) return;

	// Use dynamically probed StatList offsets when available, or verified D2R x64 defaults for pure Joiners.
	const int32_t slOff   = (gStatProbed && gStatListOff >= 0) ? gStatListOff : 0x88;
	const int32_t baseOff = (gStatProbed && gBaseStatArrOff >= 0) ? gBaseStatArrOff : 0x30;
	const int32_t fullOff = (gStatProbed && gFullStatArrOff >= 0) ? gFullStatArrOff : 0xA8;

	// 1. Locate pInventory on clientPlayer via D2InventoryStrc::dwSignature == 0x01020304.
	uintptr_t invPtr = 0;
	if (gClientInvOff >= 0) {
		uintptr_t cand = 0;
		uint32_t sig = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(clientPlayer) + gClientInvOff, &cand) &&
			cand > 0x10000 && SafeReadU32(reinterpret_cast<const uint8_t*>(cand), &sig) && sig == 0x01020304u) {
			invPtr = cand;
		}
	}
	if (invPtr == 0) {
		for (int32_t off = 0x70; off <= 0xC0; off += 0x08) {
			uintptr_t cand = 0;
			uint32_t sig = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(clientPlayer) + off, &cand) &&
				cand > 0x10000 && (cand & 0x7) == 0 &&
				SafeReadU32(reinterpret_cast<const uint8_t*>(cand), &sig) && sig == 0x01020304u) {
				invPtr = cand;
				gClientInvOff = off;
				break;
			}
		}
	}
	if (invPtr == 0) {
		LogLine("[Castalia] ClientChargeSync: failed to locate client pInventory (sig 0x01020304)");
		return;
	}

	// 2. Locate pFirstItem inside D2InventoryStrc (pointer to UNIT_ITEM == 4).
	uintptr_t firstItem = 0;
	auto isItemUnit = [](uintptr_t p) noexcept -> bool {
		if (p <= 0x10000 || (p & 0x7) != 0) return false;
		uint32_t uType = 0, uGuid = 0;
		uintptr_t itemData = 0;
		if (!SafeReadU32(reinterpret_cast<const uint8_t*>(p) + 0x00, &uType) || uType != 4u) return false;
		if (!SafeReadU32(reinterpret_cast<const uint8_t*>(p) + 0x08, &uGuid) || uGuid == 0) return false;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(p) + 0x10, &itemData) || itemData <= 0x10000) return false;
		return true;
	};
	if (gClientInvFirstOff >= 0) {
		uintptr_t cand = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(invPtr) + gClientInvFirstOff, &cand) && isItemUnit(cand)) {
			firstItem = cand;
		}
	}
	if (firstItem == 0) {
		for (int32_t off = 0x18; off <= 0x48; off += 0x08) {
			uintptr_t cand = 0;
			if (SafeReadPtr(reinterpret_cast<const uint8_t*>(invPtr) + off, &cand) && isItemUnit(cand)) {
				firstItem = cand;
				gClientInvFirstOff = off;
				break;
			}
		}
	}
	if (firstItem == 0) return;

	// 3. Walk the inventory item linked list to find itemGuid (self-discovering pNextInvItem in D2ItemDataStrc).
	uintptr_t targetItem = 0;
	uintptr_t cur = firstItem;
	for (uint32_t step = 0; step < 512 && isItemUnit(cur); ++step) {
		uint32_t uGuid = 0;
		if (SafeReadU32(reinterpret_cast<const uint8_t*>(cur) + 0x08, &uGuid) && uGuid == pkt.itemGuid) {
			targetItem = cur;
			break;
		}
		uintptr_t itemData = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + 0x10, &itemData) || itemData <= 0x10000) break;
		uintptr_t nextItem = 0;
		if (gClientItemNextOff >= 0) {
			SafeReadPtr(reinterpret_cast<const uint8_t*>(itemData) + gClientItemNextOff, &nextItem);
		} else {
			// Probe pNextInvItem inside D2ItemDataStrc (offsets 0x10..0x140): on pFirstItem,
			// pPrevInvItem is NULL so the first valid UNIT_ITEM pointer != cur is pNextInvItem.
			for (int32_t noff = 0x10; noff <= 0x140; noff += 0x08) {
				uintptr_t cand = 0;
				if (SafeReadPtr(reinterpret_cast<const uint8_t*>(itemData) + noff, &cand) && cand != cur && isItemUnit(cand)) {
					nextItem = cand;
					gClientItemNextOff = noff;
					break;
				}
			}
		}
		if (nextItem == 0 || nextItem == cur) break;
		cur = nextItem;
	}
	if (targetItem == 0) {
		LogLine("[Castalia] ClientChargeSync: itemGuid=%u not found in client inventory (invOff=+0x%x firstOff=+0x%x nextOff=+0x%x)",
			pkt.itemGuid, gClientInvOff, gClientInvFirstOff, gClientItemNextOff);
		return;
	}

	uintptr_t slPtr = 0;
	if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(targetItem) + slOff, &slPtr) || slPtr <= 0x10000) return;

	ChargeIncrementEntry e{};
	e.oldVal = pkt.oldVal;
	e.newVal = pkt.newVal;
	e.oldCur = pkt.oldVal & 0xFF;
	e.maxChg = (pkt.newVal >> 8) & 0xFF;
	int nFull = 0, nBase = 0, nSub = 0;
	PatchStatListAllNodesForCharge(slPtr, baseOff, fullOff, e, &nFull, &nBase, &nSub);
	if (gStatSvc && gStatSvc->refreshUnitStat) {
		gStatSvc->refreshUnitStat(ctx, reinterpret_cast<Unit*>(targetItem), 204);
	}
	LogLine("[Castalia] ClientChargeSync: itemGuid=%u %d->%d/%d patched(full=%d base=%d sub=%d inv=+0x%x first=+0x%x next=+0x%x)",
		pkt.itemGuid, e.oldCur, e.newVal & 0xFF, e.maxChg, nFull, nBase, nSub,
		gClientInvOff, gClientInvFirstOff, gClientItemNextOff);

	// 4. Also patch the matching charged D2SkillStrc node in clientPlayer->pInfo so the
	//    skill hotbar & skill tooltip update immediately without swapping weapons.
	const uint16_t targetSkillId = static_cast<uint16_t>(pkt.layer >> 6);
	const uint32_t oldCurU = static_cast<uint32_t>(e.oldCur);
	const uint32_t newCurU = static_cast<uint32_t>(e.newVal & 0xFF);
	const int32_t  infoOff = (gInfoProbed && gInfoOff >= 0) ? gInfoOff : 0x100;
	uintptr_t infoPtr = 0;
	uintptr_t skillNode = 0;
	if (targetSkillId > 0 &&
		SafeReadPtr(reinterpret_cast<const uint8_t*>(clientPlayer) + infoOff, &infoPtr) && infoPtr > 0x10000 &&
		SafeReadPtr(reinterpret_cast<const uint8_t*>(infoPtr) + 0x00, &skillNode) && skillNode > 0x10000) {
		for (int step = 0; step < 256 && skillNode > 0x10000; ++step) {
			uint16_t sid = 0;
			if (ReadSkillNodeId(skillNode, &sid) && sid == targetSkillId) {
				// Triple-validate: skillId matches, itemGuid (dwOwnerGUID) is in [0x10..0x50], and oldCur is in [0x10..0x50].
				int guidOff = -1;
				for (int off = 0x10; off <= 0x50; off += 4) {
					uint32_t v = 0;
					if (SafeReadU32(reinterpret_cast<const uint8_t*>(skillNode) + off, &v) && v == pkt.itemGuid) {
						guidOff = off;
						break;
					}
				}
				if (guidOff >= 0) {
					int chgOff = -1;
					for (int off = 0x10; off <= 0x50; off += 4) {
						if (off == guidOff) continue;
						uint32_t v = 0;
						if (SafeReadU32(reinterpret_cast<const uint8_t*>(skillNode) + off, &v) && v == oldCurU) {
							*reinterpret_cast<uint32_t*>(reinterpret_cast<uint8_t*>(skillNode) + off) = newCurU;
							chgOff = off;
							break;
						}
					}
					LogLine("[Castalia] ClientSkillChargeSync: skill=%u itemGuid=%u %u->%u (guidOff=+0x%x chgOff=+0x%x)",
						static_cast<unsigned>(targetSkillId), pkt.itemGuid, oldCurU, newCurU, guidOff, chgOff);
					break;
				}
			}
			uintptr_t nxt = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(skillNode) + 0x08, &nxt) || nxt == skillNode) break;
			skillNode = nxt;
		}
	}
}

static void ScheduleClientChargeSync(const D2RL::PluginContext* ctx, const CastaliaChargeSyncPacket& pkt) noexcept {
	if (!ctx || !gThreadSvc || !gThreadSvc->runOnUiThread || pkt.itemGuid == 0) return;
	auto* task = new (std::nothrow) CastaliaChargeSyncPacket(pkt);
	if (!task) return;
	if (static_cast<uint32_t>(gThreadSvc->runOnUiThread(ctx, &PatchClientItemChargesUiCb, task)) != 0u) {
		delete task;
	}
}

static void ReplenishEquippedChargesForPlayer(
	const D2RL::PluginContext* ctx,
	D2RL::PlayerHandle hPlayer,
	bool isLocal,
	D2RL::Network::PeerHandle peer
) noexcept {
	// Scan all 12 equipped slots (1=Head .. 10=Gloves, plus 11=Swap Right Arm & 12=Swap Left Arm;
	// excludes Inventory/Cube/Stash so items must be equipped in an active or swap slot to replenish).
	for (uint8_t loc = 1; loc <= 12; ++loc) {
		D2RL::ItemHandle hItem = D2RL::InvalidItemHandle;
		if (gInvSvc->getEquippedItem(ctx, hPlayer, loc, &hItem) != D2RL::Inventory::Result::Success ||
			hItem == D2RL::InvalidItemHandle) {
			continue;
		}
		D2RL::Items::ItemDetails details{};
		details.structSize = D2RL::Items::ItemDetailsSize;
		D2RL::Items::ItemStatValue statsBuf[64]{};
		auto drc = gItemSvc->getItemDetails(ctx, hItem, &details, statsBuf, 64);
		if (drc != D2RL::Items::Result::Success || details.statCount == 0) {
			continue;
		}
		const uint32_t nStats = std::min<uint32_t>(details.statCount, 64);
		int32_t repRate = 0;
		ChargeIncrementBatch batch{};
		batch.loc = loc;
		for (uint32_t i = 0; i < nStats; ++i) {
			const auto& sv = statsBuf[i];
			if (sv.statId == 252 || sv.statId == 253) { // item_replenish_durability / item_replenish_quantity
				if (sv.value > repRate) repRate = sv.value;
			} else if (sv.statId == 204 && batch.count < 8) { // item_charged_skill (Encode=3: low byte=cur, next byte=max)
				const int32_t cur = sv.value & 0xFF;
				const int32_t mx  = (sv.value >> 8) & 0xFF;
				if (mx > 0 && cur < mx) {
					auto& e = batch.entries[batch.count++];
					e.layer  = sv.layer;
					e.oldVal = sv.value;
					e.oldCur = cur;
					e.maxChg = mx;
					e.newVal = (mx << 8) | (cur + 1);
				}
			}
		}
		const uint64_t key = static_cast<uint64_t>(hItem);
		if (repRate <= 0 || batch.count == 0) {
			gChargeReplenishSec.erase(key);
			continue;
		}
		// Standardized Castalia cadence: 1 Skill Charge every 20 seconds (matching `of Fast Repair` durability).
		const uint32_t intervalSec = 20;
		batch.intervalSec = intervalSec;
		batch.repRate     = repRate;
		uint32_t& elapsed = gChargeReplenishSec[key];
		++elapsed;
		if (elapsed >= intervalSec) {
			elapsed = 0;
			gItemSvc->editNativeItem(ctx, hItem, &ApplyChargeIncrementCb, &batch);
			if (batch.itemGuid != 0) {
				for (uint32_t i = 0; i < batch.count; ++i) {
					CastaliaChargeSyncPacket pkt{};
					pkt.itemGuid = batch.itemGuid;
					pkt.layer    = batch.entries[i].layer;
					pkt.oldVal   = batch.entries[i].oldVal;
					pkt.newVal   = batch.entries[i].newVal;
					if (isLocal) {
						ScheduleClientChargeSync(ctx, pkt);
					} else if (gNetSvc && gNetSvc->sendToClient && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
						gNetSvc->sendToClient(ctx, gCoreNetChan, peer, 12, &pkt, static_cast<uint32_t>(sizeof(pkt)));
					}
				}
			}
		}
	}
}

static void __cdecl ReplenishEquippedChargesCb(const D2RL::PluginContext* ctx, void* /*userData*/) noexcept {
	if (!ctx || !gInvSvc || !gInvSvc->getLocalPlayer || !gInvSvc->getEquippedItem) return;
	if (!gItemSvc || !gItemSvc->getItemDetails || !gItemSvc->editNativeItem) return;

	D2RL::PlayerHandle hLocal = D2RL::InvalidPlayerHandle;
	if (gInvSvc->getLocalPlayer(ctx, &hLocal) == D2RL::Inventory::Result::Success &&
		hLocal != D2RL::InvalidPlayerHandle) {
		ReplenishEquippedChargesForPlayer(ctx, hLocal, true, D2RL::Network::InvalidPeerHandle);
	}

	if (gNetSvc && gNetSvc->getPeerPlayer && gCoreNetChan != D2RL::Network::InvalidChannelHandle) {
		std::vector<D2RL::Network::PeerHandle> peers;
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			peers.reserve(gConnectedPeers.size());
			for (const auto& kv : gConnectedPeers) peers.push_back(kv.first);
		}
		for (auto peer : peers) {
			D2RL::PlayerHandle hPeer = D2RL::InvalidPlayerHandle;
			if (gNetSvc->getPeerPlayer(ctx, gCoreNetChan, peer, &hPeer) == D2RL::Network::Result::Success &&
				hPeer != D2RL::InvalidPlayerHandle && hPeer != hLocal) {
				ReplenishEquippedChargesForPlayer(ctx, hPeer, false, peer);
			}
		}
	}
}

static void __cdecl RefreshCaveLightAdaptCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	auto* game = static_cast<Game*>(userData);
	if (!ctx || !game || game != gLastGame || !gBase || !gStatSvc || !gStatSvc->refreshUnitStat) return;
	if (gTrackedPlayerGuid == 0) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(game, 0, gTrackedPlayerGuid);
	if (player) {
		gStatSvc->refreshUnitStat(ctx, player, 89); // item_lightradius
	}
}

// =============================================================================
// Castalia 4-Second Damage Recoup Engine (Life *ID 311 & Mana *ID 312)
// Tracks post-mitigation ΔHP at 25 Hz per player and trickles clamped(pct, 0..50)%
// of damage taken back as Life/Mana evenly across 100 ticks (4.0 seconds).
// =============================================================================
static constexpr uint16_t kStatRecoupLife = 311; // item_tohit_vs_monster
static constexpr uint16_t kStatRecoupMana = 312; // item_tohit_percent_vs_monster
static constexpr int32_t  kRecoupCapPct   = 50;  // Hard ceiling matching vanilla %DR (50%)
static constexpr uint32_t kRecoupTicks    = 100; // 4.0 seconds at 25 Hz

struct PlayerRecoupState {
	int32_t  lastHp    = -1;
	int32_t  lastMaxHp = -1;
	int64_t  activeLifeScaled = 0; // units: (256ths * 10000) per tick
	int64_t  activeManaScaled = 0;
	int64_t  lifeAccum = 0;
	int64_t  manaAccum = 0;
	int32_t  pendingLife256 = 0;
	int32_t  pendingMana256 = 0;
	int64_t  expireLifeScaled[kRecoupTicks] = {};
	int64_t  expireManaScaled[kRecoupTicks] = {};
	uint64_t lastDamageMs = 0;
	bool     firstHitGuarded = false;
};

static std::unordered_map<uint32_t, PlayerRecoupState> gPlayerRecoup;

static void __cdecl ApplyRecoupHealCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<RecoupHealTask> task(static_cast<RecoupHealTask*>(userData));
	if (!task || !ctx || !gBase || !gStatSvc || !gStatSvc->readUnitStat || !gStatSvc->setUnitStat) return;
	if (!task->game || task->game != gLastGame) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(task->game, 0, task->guid);
	if (!player) return;

	int32_t hp = 0, maxHp = 0;
	if (gStatSvc->readUnitStat(ctx, player, 6, 0, D2RL::Stats::ValueKind::Effective, &hp) != D2RL::Stats::Result::Success) return;
	if (gStatSvc->readUnitStat(ctx, player, 7, 0, D2RL::Stats::ValueKind::Effective, &maxHp) != D2RL::Stats::Result::Success) return;
	if (hp <= 0 || maxHp < 256) return; // Never heal a dead player

	if (task->addLife256 > 0 && hp < maxHp) {
		const int64_t nextHp = std::min<int64_t>(maxHp, static_cast<int64_t>(hp) + task->addLife256);
		if (nextHp > hp) {
			gStatSvc->setUnitStat(ctx, player, 6, 0, static_cast<int32_t>(nextHp));
		}
	}
	if (task->addMana256 > 0) {
		int32_t mana = 0, maxMana = 0;
		if (gStatSvc->readUnitStat(ctx, player, 8, 0, D2RL::Stats::ValueKind::Effective, &mana) == D2RL::Stats::Result::Success &&
			gStatSvc->readUnitStat(ctx, player, 9, 0, D2RL::Stats::ValueKind::Effective, &maxMana) == D2RL::Stats::Result::Success &&
			maxMana >= 256 && mana < maxMana) {
			const int64_t nextMana = std::min<int64_t>(maxMana, static_cast<int64_t>(mana) + task->addMana256);
			if (nextMana > mana) {
				gStatSvc->setUnitStat(ctx, player, 8, 0, static_cast<int32_t>(nextMana));
			}
		}
	}
}

static bool SafeReadUnitSubtilePos(const Unit* u, int32_t& outX, int32_t& outY) noexcept {
	if (!u) return false;
	__try {
		const uintptr_t pathPtr = *reinterpret_cast<const uintptr_t*>(reinterpret_cast<const uint8_t*>(u) + 0x38);
		if (pathPtr <= 0x10000) return false;
		const auto* p = reinterpret_cast<const uint16_t*>(pathPtr);
		const uint16_t x = p[1]; // D2DynamicPathStrc::wPosX (+0x02)
		const uint16_t y = p[3]; // D2DynamicPathStrc::wPosY (+0x06)
		if (x == 0 || y == 0 || x > 32768 || y > 32768) return false;
		outX = static_cast<int32_t>(x);
		outY = static_cast<int32_t>(y);
		return true;
	} __except (EXCEPTION_EXECUTE_HANDLER) {
		return false;
	}
}

static std::unordered_map<uint32_t, uint64_t> gBlooddrinkerHealTick;
static std::unordered_map<uint32_t, uint8_t> gBlooddrinkerPmhBlocked;
static std::atomic<int> gBlooddrinkerHealLogCount{ 0 };

struct BlooddrinkerHealTask {
	Game*    game;
	uint32_t monUnitId;
	int32_t  pct;
	uint8_t  isMinion;
	bool     playerHasPmh;
};

static void __cdecl ApplyBlooddrinkerHealCb(const D2RL::PluginContext* ctx, void* userData) noexcept {
	std::unique_ptr<BlooddrinkerHealTask> task(static_cast<BlooddrinkerHealTask*>(userData));
	if (!task || !ctx || !task->game || task->game != gLastGame || !gBase || !gStatSvc || !gStatSvc->readUnitStat || !gStatSvc->setUnitStat) return;
	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* mon = findUnit(task->game, 1u, task->monUnitId);
	if (!mon) return;

	// Poison & Open Wounds set negative hpregen (stat 74) on the monster -> halt Blooddrinker heal.
	int32_t hpRegen = 0;
	if (gStatSvc->readUnitStat(ctx, mon, 74, 0, D2RL::Stats::ValueKind::Effective, &hpRegen) == D2RL::Stats::Result::Success &&
		hpRegen < 0) {
		return;
	}

	int32_t curHp = 0, maxHp = 0;
	if (gStatSvc->readUnitStat(ctx, mon, 6, 0, D2RL::Stats::ValueKind::Base, &curHp) == D2RL::Stats::Result::Success &&
		gStatSvc->readUnitStat(ctx, mon, 7, 0, D2RL::Stats::ValueKind::Effective, &maxHp) == D2RL::Stats::Result::Success &&
		curHp > 0 && maxHp > 256 && curHp < maxHp) {
		// Prevent Monster Heal (stat 117 on player): once damaged by a PMH player, permanently block Blooddrinker heals.
		if (task->playerHasPmh) {
			gBlooddrinkerPmhBlocked[task->monUnitId] = 1u;
			return;
		}
		if (gBlooddrinkerPmhBlocked.find(task->monUnitId) != gBlooddrinkerPmhBlocked.end()) {
			return;
		}
		const int32_t add = std::max<int32_t>(256, static_cast<int32_t>((static_cast<int64_t>(maxHp) * task->pct) / 100));
		const int32_t nextHp = std::min<int32_t>(maxHp, curHp + add);
		const auto rc = gStatSvc->setUnitStat(ctx, mon, 6, 0, nextHp);
		if (gBlooddrinkerHealLogCount.fetch_add(1, std::memory_order_relaxed) < 15) {
			LogLine("[CastaliaUnique] Blooddrinker heal unit=%u (minion=%u) hp %d -> %d / %d (+%d%%) rc=%u",
				task->monUnitId, static_cast<unsigned>(task->isMinion),
				curHp / 256, nextHp / 256, maxHp / 256, task->pct, static_cast<unsigned>(rc));
		}
	}
}

static void TriggerNearbyBlooddrinkerHeals(Game* game, Unit* player) noexcept {
	if (!game || !player || !gBase || !gCtx || !gThreadSvc || !gThreadSvc->runOnGameThread) return;
	auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
	auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
	Room* centerRoom = unitRoom(player);
	if (!centerRoom) return;
	DiscoverRoomsNearLayout(centerRoom, roomLevel);

	int32_t px = 0, py = 0;
	const bool havePlayerPos = SafeReadUnitSubtilePos(player, px, py);

	std::vector<Room*> rooms;
	rooms.push_back(centerRoom);
	if (gNearPtrOff >= 0 && gNearCntOff >= 0) {
		uintptr_t arr = 0;
		uint32_t cnt = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(centerRoom) + gNearPtrOff, &arr) &&
			SafeReadU32(reinterpret_cast<const uint8_t*>(centerRoom) + gNearCntOff, &cnt) &&
			arr > 0x10000 && cnt > 0 && cnt <= 32) {
			for (uint32_t ri = 0; ri < cnt; ++ri) {
				uintptr_t rp = 0;
				if (SafeReadPtr(reinterpret_cast<const uint8_t*>(arr) + ri * sizeof(uintptr_t), &rp) && rp > 0x10000) {
					Room* r = reinterpret_cast<Room*>(rp);
					if (std::find(rooms.begin(), rooms.end(), r) == rooms.end()) rooms.push_back(r);
				}
			}
		}
	}

	int32_t pmhVal = 0;
	if (gStatSvc && gStatSvc->readUnitStat) {
		gStatSvc->readUnitStat(gCtx, player, 117, 0, D2RL::Stats::ValueKind::Effective, &pmhVal);
	}
	const bool playerHasPmh = (pmhVal > 0);
	const ArchetypeBalanceConfig bal = SnapshotArchBal();
	for (Room* r : rooms) {
		uintptr_t cur = 0;
		if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(r) + kRoomUnitFirstOff, &cur)) continue;
		int guard = 0;
		while (cur > 0x10000 && ++guard < 256) {
			Unit* u = reinterpret_cast<Unit*>(cur);
			uint32_t uType = 0, uId = 0, uMode = 0;
			if (SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x00, &uType) && uType == 1u &&
				SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x08, &uId) && uId != 0 &&
				SafeReadU32(reinterpret_cast<const uint8_t*>(u) + 0x0C, &uMode) &&
				(uMode >= 4u && uMode <= 10u)) {
				UniqueArchetypeState ast{};
				if (LookupUniqueArchetype(uId, ast) &&
					(ast.archetype == CastaliaUnique::Archetype::Blooddrinker ||
					 ast.archetype2 == CastaliaUnique::Archetype::Blooddrinker)) {
					bool inRange = (r == centerRoom);
					if (havePlayerPos) {
						int32_t mx = 0, my = 0;
						if (SafeReadUnitSubtilePos(u, mx, my)) {
							const int32_t dx = mx - px;
							const int32_t dy = my - py;
							const bool isRanged = (ast.classId < CastaliaUnique::kClassArchetypePoolCount) &&
								((CastaliaUnique::kClassArchetypePool[ast.classId] & (1u << 10)) != 0);
							const int32_t maxDist = isRanged ? 16 : 5;
							inRange = (dx * dx + dy * dy <= maxDist * maxDist);
						}
					}
					if (inRange) {
						auto& lastTick = gBlooddrinkerHealTick[uId];
						if (gTickCount >= lastTick + 10u) {
							const uint8_t d = std::min<uint8_t>(ast.diff, 2u);
							int32_t pct = std::clamp(bal.bldHealPct[d], 1, 50);
							if (ast.isMinion != 0) {
								pct = std::max(1, (pct * bal.minionScalePct) / 100);
							}
							lastTick = gTickCount;
							auto* task = new BlooddrinkerHealTask{ game, uId, pct, ast.isMinion, playerHasPmh };
							if (gThreadSvc->runOnGameThread(gCtx, &ApplyBlooddrinkerHealCb, task) != D2RL::Threads::Result::Success) {
								delete task;
							}
						}
					}
				}
			}
			uintptr_t nxt = 0;
			if (!SafeReadPtr(reinterpret_cast<const uint8_t*>(cur) + kUnitRoomNextOff, &nxt) || nxt == cur) break;
			cur = nxt;
		}
	}
}

static void __fastcall ProcessPlayerRecoupCb(Game* game, Unit* player, void* /*ctx*/) {
	if (!player || !gCtx || !gBase || !gStatSvc || !gStatSvc->readUnitStat) return;

	uint32_t guid = 0, dwMode = 0;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x08, &guid) || guid == 0) return;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(player) + 0x0C, &dwMode)) return;

	if (guid == gTrackedPlayerGuid) {
		gLastServerPlayerUnit.store(static_cast<void*>(player), std::memory_order_relaxed);
	}

	// Expire timed On-Block buffs in ALL zones (including Town) so stats & LCS snap back cleanly at 3s / 4s
	{
		bool needRefresh = false;
		const uint64_t nowMs = GetTickCount64();
		{
			std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
			auto it = gOnBlockBuffs.find(guid);
			if (it != gOnBlockBuffs.end()) {
				auto& b = it->second;
				if (b.expire4sMs != 0 && nowMs >= b.expire4sMs) {
					b.expire4sMs = 0;
					b.dmgPct = b.firePct = b.ltngPct = b.coldPct = b.fcr = 0;
					needRefresh = true;
				}
				if (b.expire3sMs != 0 && nowMs >= b.expire3sMs) {
					b.expire3sMs = 0;
					b.frw = 0;
					needRefresh = true;
				}
				if (b.expire4sMs == 0 && b.expire3sMs == 0) {
					gOnBlockBuffs.erase(it);
				}
			}
		}
		if (needRefresh) {
			QueueRefreshOnBlockStats(game, guid);
		}
	}

	int32_t hp = 0, maxHp = 0;
	if (gStatSvc->readUnitStat(gCtx, player, 6, 0, D2RL::Stats::ValueKind::Effective, &hp) != D2RL::Stats::Result::Success) return;
	if (gStatSvc->readUnitStat(gCtx, player, 7, 0, D2RL::Stats::ValueKind::Effective, &maxHp) != D2RL::Stats::Result::Success) return;

	auto& st = gPlayerRecoup[guid];

	// Reset all active recoup immediately on death (PLRMODE_DEATH=0, PLRMODE_DEAD=17, or hp<=0)
	if (hp <= 0 || maxHp < 256 || dwMode == 0 || dwMode == 17) {
		if (st.firstHitGuarded) {
			SetPlayerFirstHitGuarded(guid, false);
		}
		st = PlayerRecoupState{};
		return;
	}

	const uint32_t idx = gTickCount % kRecoupTicks;
	// 1. Expire any 4-second recoup chunks completing on this tick
	if (st.expireLifeScaled[idx] != 0) {
		st.activeLifeScaled -= st.expireLifeScaled[idx];
		if (st.activeLifeScaled < 0) st.activeLifeScaled = 0;
		st.expireLifeScaled[idx] = 0;
	}
	if (st.expireManaScaled[idx] != 0) {
		st.activeManaScaled -= st.expireManaScaled[idx];
		if (st.activeManaScaled < 0) st.activeManaScaled = 0;
		st.expireManaScaled[idx] = 0;
	}

	// 2. Detect post-mitigation HP loss (discounting maxHp drops from unequipping gear / BO expiry)
	const uint64_t nowMs = GetTickCount64();
	bool tookDamage = false;
	if (st.lastHp > 0 && hp < st.lastHp) {
		int64_t loss = static_cast<int64_t>(st.lastHp) - static_cast<int64_t>(hp);
		if (st.lastMaxHp > maxHp) {
			loss -= static_cast<int64_t>(st.lastMaxHp - maxHp);
		}
		if (loss > 0) {
			tookDamage = true;
			int32_t lifePct = 0, manaPct = 0;
			gStatSvc->readUnitStat(gCtx, player, kStatRecoupLife, 0, D2RL::Stats::ValueKind::Effective, &lifePct);
			gStatSvc->readUnitStat(gCtx, player, kStatRecoupMana, 0, D2RL::Stats::ValueKind::Effective, &manaPct);
			if (lifePct > kRecoupCapPct) lifePct = kRecoupCapPct;
			if (manaPct > kRecoupCapPct) manaPct = kRecoupCapPct;
			if (lifePct > 0) {
				const int64_t add = loss * static_cast<int64_t>(lifePct);
				st.activeLifeScaled += add;
				st.expireLifeScaled[idx] += add;
			}
			if (manaPct > 0) {
				const int64_t add = loss * static_cast<int64_t>(manaPct);
				st.activeManaScaled += add;
				st.expireManaScaled[idx] += add;
			}
		}
	}
	st.lastHp = hp;
	st.lastMaxHp = maxHp;

	// 2b. First-Hit Guard (4s untouched tracker -> flat PDR + MDR on stat 34/35)
	if (tookDamage) {
		TriggerNearbyBlooddrinkerHeals(game, player);
		st.lastDamageMs = nowMs;
		if (st.firstHitGuarded) {
			st.firstHitGuarded = false;
			SetPlayerFirstHitGuarded(guid, false);
			QueueRefreshFirstHitStats(game, guid);
		}
	} else if (!st.firstHitGuarded && (st.lastDamageMs == 0 || (nowMs - st.lastDamageMs) >= kFirstHitGuardDelayMs)) {
		st.firstHitGuarded = true;
		SetPlayerFirstHitGuarded(guid, true);
		QueueRefreshFirstHitStats(game, guid);
	}

	// 3. Accumulate this tick's exact fractional recoup (1/10000th of 256ths)
	if (st.activeLifeScaled > 0) {
		st.lifeAccum += st.activeLifeScaled;
		const int32_t whole = static_cast<int32_t>(st.lifeAccum / 10000);
		if (whole > 0) {
			st.pendingLife256 += whole;
			st.lifeAccum %= 10000;
		}
	} else {
		st.lifeAccum = 0;
	}
	if (st.activeManaScaled > 0) {
		st.manaAccum += st.activeManaScaled;
		const int32_t whole = static_cast<int32_t>(st.manaAccum / 10000);
		if (whole > 0) {
			st.pendingMana256 += whole;
			st.manaAccum %= 10000;
		}
	} else {
		st.manaAccum = 0;
	}

	// 4. Flush pending recoup heal at 5 Hz (every 5 ticks = 0.2s) on the game thread
	if ((gTickCount % 5) == 0 && (st.pendingLife256 > 0 || st.pendingMana256 > 0) &&
		gThreadSvc && gThreadSvc->runOnGameThread) {
		auto* task = new RecoupHealTask{ game, guid, st.pendingLife256, st.pendingMana256 };
		st.pendingLife256 = 0;
		st.pendingMana256 = 0;
		if (gThreadSvc->runOnGameThread(gCtx, &ApplyRecoupHealCb, task) != D2RL::Threads::Result::Success) {
			delete task;
		}
	}
}

static void FrameHook(Game* game) {
	if (gOrigFrame) gOrigFrame(game);
	if (!game || !gBase) return;
	gLastFrameTickMs.store(GetTickCount64(), std::memory_order_relaxed);
	if (game != gLastGame) {
		{
			std::lock_guard<std::mutex> lk(gVisitMutex);
			FlushZoneVisitLocked();
			gVisit.Reset(0, false);
		}
		gLastGame = game;
		gTickCount = 0;
		gTrackedPlayerGuid = 0;
		gLastLoggedLvl = -1;
		gCorePlayerWasDead = false;
		gPendingCoreRearmTick = 0;
		gLocalStarterCheckedThisGame = false;
		gPendingLocalStarterTick = 0;
		{
			std::lock_guard<std::mutex> lk(gStarterMutex);
			gPendingPeerStarters.clear();
			gPlayerExpZeroByGuid.clear();
		}
		{
			std::lock_guard<std::mutex> lk(gPeerRearmMutex);
			gPendingPeerRearms.clear();
		}
		gLastRearmMsByPlayer.clear();
		gLastServerPlayerUnit.store(nullptr, std::memory_order_relaxed);
		gLastClientPlayerUnit.store(nullptr, std::memory_order_relaxed);
		gCombatStam.clear();
		gPlayerRecoup.clear();
		ClearUniqueArchetypes();
		LoadArchetypeBalanceConfig();
		gSettingsLastWrite = {};
		const int32_t initOfflineX = PollOfflineDifficultyScaling();
		gActivePlayerCount.store(std::clamp(initOfflineX, 1, 8), std::memory_order_relaxed);
		LogLine("[CastaliaUnique] New game initial player scaling = P%d (Settings.json: %s)",
			std::clamp(initOfflineX, 1, 8), gSettingsJsonPath.c_str());
		{
			std::lock_guard<std::mutex> lk(gOnBlockBuffMutex);
			gOnBlockBuffs.clear();
		}
		{
			std::lock_guard<std::mutex> lk(gStandMutex);
			gStandPlanted.clear();
		}
		{
			std::lock_guard<std::mutex> lk(gFirstHitMutex);
			gFirstHitGuarded.clear();
		}
		{
			std::lock_guard<std::mutex> lk(gPeerTrackMutex);
			gConnectedPeers.clear();
			gGuidToPeer.clear();
		}
		gChargeReplenishSec.clear();
		gTimedPortals.clear();
		gIgnoredQuestPortals.clear();
		gLastSummonAllyCastTick  = 0;
		gLastSummonAllyCastLevel = -1;
		ResetPlaytestBuffers();
		gSortBtnNeedsRewire.store(true, std::memory_order_release);
		LogLine("[Expedition] New server game=%p", game);
	}
	++gTickCount;
	if (gPendingCoreRearmTick != 0 && gTickCount >= gPendingCoreRearmTick) {
		gPendingCoreRearmTick = 0;
		if (gThreadSvc && gThreadSvc->runOnGameThread) {
			auto tr = gThreadSvc->runOnGameThread(gCtx, &RearmCastaliaCoreCharmsCb, nullptr);
			if (tr != D2RL::Threads::Result::Success) {
				LogLine("[CastaliaCore] runOnGameThread failed rc=%u", static_cast<uint32_t>(tr));
			}
		} else {
			LogLine("[CastaliaCore] Rearm skipped: ThreadService unavailable");
		}
	}
	{
		std::vector<D2RL::Network::PeerHandle> readyPeers;
		{
			std::lock_guard<std::mutex> lk(gPeerRearmMutex);
			for (size_t i = 0; i < gPendingPeerRearms.size(); ) {
				if (gTickCount >= gPendingPeerRearms[i].dueTick) {
					readyPeers.push_back(gPendingPeerRearms[i].peer);
					gPendingPeerRearms.erase(gPendingPeerRearms.begin() + static_cast<ptrdiff_t>(i));
				} else {
					++i;
				}
			}
		}
		if (!readyPeers.empty() && gThreadSvc && gThreadSvc->runOnGameThread) {
			for (auto peer : readyPeers) {
				auto tr = gThreadSvc->runOnGameThread(gCtx, &RearmPeerCoreCharmsCb,
					reinterpret_cast<void*>(static_cast<uintptr_t>(peer)));
				if (tr != D2RL::Threads::Result::Success) {
					LogLine("[CastaliaCore] runOnGameThread(peer=%llu) failed rc=%u",
						(unsigned long long)peer, static_cast<uint32_t>(tr));
				}
			}
		}
	}
	if (gPendingLocalStarterTick != 0 && gTickCount >= gPendingLocalStarterTick) {
		gPendingLocalStarterTick = 0;
		if (gThreadSvc && gThreadSvc->runOnGameThread) {
			gThreadSvc->runOnGameThread(gCtx, &ProvisionLocalPlayerCb, nullptr);
		}
	}
	{
		std::vector<PendingPeerStarter> readyStarters;
		{
			std::lock_guard<std::mutex> lk(gStarterMutex);
			for (size_t i = 0; i < gPendingPeerStarters.size(); ) {
				if (gTickCount >= gPendingPeerStarters[i].dueTick) {
					readyStarters.push_back(std::move(gPendingPeerStarters[i]));
					gPendingPeerStarters.erase(gPendingPeerStarters.begin() + static_cast<ptrdiff_t>(i));
				} else {
					++i;
				}
			}
		}
		if (!readyStarters.empty() && gThreadSvc && gThreadSvc->runOnGameThread) {
			for (auto& st : readyStarters) {
				auto* task = new PeerStarterTask{ st.peer, std::move(st.json), st.playerGuid };
				if (gThreadSvc->runOnGameThread(gCtx, &ProvisionPeerPlayerCb, task) != D2RL::Threads::Result::Success) {
					delete task;
				}
			}
		}
	}
	SamplePlayerSkills25Hz(game);
	LinkPendingUniqueMinions(game);
	{
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &ProcessPlayerCombatStaminaCb, nullptr);
		iterPlayers(game, &ProcessPlayerRecoupCb, nullptr);
	}
	if ((gTickCount % 25) == 0) {
		int32_t pCount = 0;
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, [](Game*, Unit*, void* ud) {
			++(*static_cast<int32_t*>(ud));
		}, &pCount);
		const int32_t connected = std::clamp(pCount, 1, 8);
		const int32_t offlineX  = PollOfflineDifficultyScaling();
		const int32_t effective = (connected > 1) ? connected : std::clamp(offlineX, 1, 8);
		const int32_t prev = gActivePlayerCount.exchange(effective, std::memory_order_relaxed);
		if (prev != effective) {
			LogLine("[CastaliaUnique] Effective player scaling -> P%d (connected=%d, offlineSettings=%d)",
				effective, connected, offlineX);
		}
		if (gThreadSvc && gThreadSvc->runOnGameThread) {
			gThreadSvc->runOnGameThread(gCtx, &ReplenishEquippedChargesCb, nullptr);
		}
	}
	if ((gTickCount % 10) == 0 && gThreadSvc && gThreadSvc->runOnUiThread && gWidgetSvc) {
		gThreadSvc->runOnUiThread(gCtx, &WireSortButtonOnUiThreadCb, nullptr);
	}
	if (gExpeditionEnabled) {
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &CheckAnyPlayerSummonAllyCb, nullptr);
	}
	if ((gTickCount % 5) == 0) {
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &ProcessPlayerRoom, nullptr);
		SyncNearbyMonsterResistsToPeers(game);
		if (gExpeditionEnabled) ExpireTimedPortals(game);
		const uint64_t adaptStart = gCaveLightAdaptStartMs.load(std::memory_order_relaxed);
		if (adaptStart != 0 && gThreadSvc && gThreadSvc->runOnGameThread) {
			const uint64_t nowMs = GetTickCount64();
			if (nowMs >= adaptStart + kCaveLightAdaptHoldMs + kCaveLightAdaptDurationMs) {
				gCaveLightAdaptStartMs.store(0, std::memory_order_relaxed);
			}
			gThreadSvc->runOnGameThread(gCtx, &RefreshCaveLightAdaptCb, game);
		}
	}
}

static void __cdecl OnCoreMonsterDeath(
	const D2RL::PluginContext* ctx,
	const D2RL::Lifecycle::MonsterDeathEvent* event,
	void* /*userData*/
) noexcept {
	if (!event || !ctx || !gBase || !gLastGame || !gStatSvc || !gStatSvc->readUnitStat) return;
	if (!D2RL::Lifecycle::HasMonsterDeathEventField(event, D2RL::Lifecycle::MonsterDeathEventRequiredSize)) return;
	if (event->monster.type == D2RL::Lifecycle::UnitType::Monster && event->monster.id != 0) {
		EraseUniqueArchetype(event->monster.id);
	}
	if (event->killer.type != D2RL::Lifecycle::UnitType::Player || event->killer.id == 0) return;

	auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
	Unit* player = findUnit(gLastGame, 0, event->killer.id);
	if (!player) return;

	int32_t stamKill = 0;
	if (gStatSvc->readUnitStat(ctx, player, 265, 0, D2RL::Stats::ValueKind::Effective, &stamKill) == D2RL::Stats::Result::Success &&
		stamKill > 0) {
		QueueCombatStamDelta(gLastGame, event->killer.id, stamKill * 256, false);
		if (gOnKillLogCount.fetch_add(1, std::memory_order_relaxed) < 20) {
			LogLine("[CastaliaStam] OnKill guid=%u monster=%u stamKill=+%d",
				event->killer.id, event->monster.classId, stamKill);
		}
	}
}

static bool InitPlugin(const D2RL::PluginContext* ctx, bool expeditionEnabled) {
	gExpeditionEnabled = expeditionEnabled;
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	const std::string logPath = castalia::GetModD2RLoaderDir() + "/logs/castalia-expedition.log";
	gLogFile = std::fopen(logPath.c_str(), "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.5.2 init: D2R base=0x%llx", (unsigned long long)gBase);
	LoadArchetypeBalanceConfig();

	const D2RL::PluginApi* api = gCtx->GetApi();
	if (auto querySvc = D2RL::ApiQueryService(api)) {
		const void* rawInv = nullptr;
		if (querySvc(gCtx, D2RL::InventoryService::Id, D2RL::InventoryService::AbiVersion, &rawInv) == D2RL::ServiceQueryResult::Success) {
			gInvSvc = static_cast<const D2RL::InventoryService*>(rawInv);
		}
		const void* rawItem = nullptr;
		if (querySvc(gCtx, D2RL::ItemService::Id, D2RL::ItemService::AbiVersion, &rawItem) == D2RL::ServiceQueryResult::Success) {
			gItemSvc = static_cast<const D2RL::ItemService*>(rawItem);
		}
		const void* rawThread = nullptr;
		if (querySvc(gCtx, D2RL::ThreadService::Id, D2RL::ThreadService::AbiVersion, &rawThread) == D2RL::ServiceQueryResult::Success) {
			gThreadSvc = static_cast<const D2RL::ThreadService*>(rawThread);
		}
		const void* rawNet = nullptr;
		if (querySvc(gCtx, D2RL::NetworkService::Id, D2RL::NetworkService::AbiVersion, &rawNet) == D2RL::ServiceQueryResult::Success) {
			gNetSvc = static_cast<const D2RL::NetworkService*>(rawNet);
		}
		const void* rawLife = nullptr;
		if (querySvc(gCtx, D2RL::LifecycleService::Id, D2RL::LifecycleService::AbiVersion, &rawLife) == D2RL::ServiceQueryResult::Success) {
			gLifeSvc = static_cast<const D2RL::LifecycleService*>(rawLife);
		}
		const void* rawStat = nullptr;
		if (querySvc(gCtx, D2RL::StatService::Id, D2RL::StatService::AbiVersion, &rawStat) == D2RL::ServiceQueryResult::Success) {
			gStatSvc = static_cast<const D2RL::StatService*>(rawStat);
		}
		const void* rawEnc = nullptr;
		if (querySvc(gCtx, D2RL::EncounterService::Id, D2RL::EncounterService::AbiVersion, &rawEnc) == D2RL::ServiceQueryResult::Success) {
			gEncounterSvc = static_cast<const D2RL::EncounterService*>(rawEnc);
		}
		const void* rawOvl = nullptr;
		if (querySvc(gCtx, D2RL::OverlayService::Id, D2RL::OverlayService::AbiVersion, &rawOvl) == D2RL::ServiceQueryResult::Success) {
			gOverlaySvc = static_cast<const D2RL::OverlayService*>(rawOvl);
		}
		LogLine("[CastaliaCore] SDK services: inv=%d item=%d thread=%d net=%d life=%d stat=%d enc=%d ovl=%d",
			gInvSvc ? 1 : 0, gItemSvc ? 1 : 0, gThreadSvc ? 1 : 0, gNetSvc ? 1 : 0,
			gLifeSvc ? 1 : 0, gStatSvc ? 1 : 0, gEncounterSvc ? 1 : 0, gOverlaySvc ? 1 : 0);

		if (gEncounterSvc && gEncounterSvc->registerProvider) {
			D2RL::Encounters::ProviderRegistration ep{};
			ep.structSize   = D2RL::Encounters::ProviderRegistrationSize;
			ep.flags        = 0;
			ep.decideHerald = &OnCastaliaDecideHerald;
			ep.decideBoss   = &OnCastaliaDecideBoss;
			ep.userData     = nullptr;
			ep.decideAura   = &OnCastaliaDecideAura;
			ep.reserved     = 0;
			const auto erc = gEncounterSvc->registerProvider(gCtx, &ep, &gEncounterProvider);
			LogLine("[CastaliaUnique] EncounterService::registerProvider rc=%u handle=%llu",
				static_cast<unsigned>(erc), (unsigned long long)gEncounterProvider);
		}

		if (gOverlaySvc && gOverlaySvc->registerFrameCallback) {
			D2RL::Overlay::CallbackRegistration oreg{};
			oreg.structSize = D2RL::Overlay::CallbackRegistrationSize;
			oreg.flags      = 0;
			oreg.phase      = D2RL::Overlay::Phase::AfterGameUi;
			oreg.priority   = 0;
			oreg.callback   = &OnCastaliaOverlayFrame;
			oreg.userData   = nullptr;
			const auto orc = gOverlaySvc->registerFrameCallback(gCtx, &oreg, &gOverlayCb);
			LogLine("[CastaliaUnique] OverlayService::registerFrameCallback rc=%u handle=%llu",
				static_cast<unsigned>(orc), (unsigned long long)gOverlayCb);
		}

		// Register native D2R TextBoxWidget panel for unified monster subline (100% native Exocet/Formal436 font)
		if (gCtx->QueryService(&gResSvc) == D2RL::ServiceQueryResult::Success &&
			D2RL::HasResourceServiceField(gResSvc, D2RL::ResourceServiceRequiredSize) &&
			gCtx->QueryService(&gPanelSvc) == D2RL::ServiceQueryResult::Success &&
			D2RL::HasPanelServiceField(gPanelSvc, D2RL::PanelServiceRequiredSize)) {
			gSublinePanelJson = BuildUniqueSublinePanelJson();
			D2RL::Resources::ResourceRegistration rreg{};
			rreg.structSize = D2RL::Resources::ResourceRegistrationSize;
			rreg.flags      = 0;
			rreg.path       = "data/global/ui/layouts/castalia/UniqueSublinePanelhd.json";
			rreg.bytes      = gSublinePanelJson.data();
			rreg.byteCount  = gSublinePanelJson.size();
			const auto rrc = gResSvc->registerResource(gCtx, &rreg, &gSublineRes);
			if (rrc == D2RL::Resources::Result::Success) {
				D2RL::Panels::PanelRegistration preg{};
				preg.structSize = D2RL::Panels::PanelRegistrationSize;
				preg.flags      = D2RL::Panels::PanelFlags::None;
				preg.localId    = "UniqueSublinePanel";
				const auto prc = gPanelSvc->registerPanel(gCtx, &preg, &gSublinePanel);
				LogLine("[CastaliaUnique] Native UniqueSublinePanel registered: res=%u panel=%u handle=%llu",
					static_cast<unsigned>(rrc), static_cast<unsigned>(prc), (unsigned long long)gSublinePanel);
			} else {
				LogLine("[CastaliaUnique] ERROR: registerResource(UniqueSublinePanel) rc=%u", static_cast<unsigned>(rrc));
			}
		}

		if (gStatSvc && gStatSvc->registerStatRule) {
			static constexpr uint32_t kConductionOnlyStats[6] = { 329, 330, 331, 36, 16, 27 };
			static constexpr uint32_t kSpeedAndCondStats[5]   = { 96, 93, 105, 99, 102 };
			uint32_t ok = 0;
			for (uint32_t sid : kConductionOnlyStats) {
				D2RL::Stats::StatRule rule{};
				rule.structSize      = D2RL::Stats::StatRuleSize;
				rule.flags           = 0;
				rule.priority        = 0;
				rule.statId          = sid;
				rule.unitMask        = D2RL::Stats::RulePlayers | D2RL::Stats::RuleMonsters;
				rule.dependencyCount = (sid == 36) ? 4u : 2u;
				rule.dependencies[0] = 173; // target0
				rule.dependencies[1] = 84;  // unsentparam1
				if (sid == 36) {
					rule.dependencies[2] = 6; // hitpoints (Berserker <40% HP -20% Phys DR)
					rule.dependencies[3] = 7; // maxhp
				}
				rule.callback        = &OnCastaliaStatRule;
				rule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &rule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			for (uint32_t sid : kSpeedAndCondStats) {
				D2RL::Stats::StatRule rule{};
				rule.structSize      = D2RL::Stats::StatRuleSize;
				rule.flags           = 0;
				rule.priority        = 0;
				rule.statId          = sid;
				rule.unitMask        = (sid == 93) ? D2RL::Stats::RulePlayers : (D2RL::Stats::RulePlayers | D2RL::Stats::RuleMonsters);
				rule.dependencyCount = 3;
				rule.dependencies[0] = 173; // target0
				rule.dependencies[1] = 84;  // unsentparam1
				rule.dependencies[2] = 168; // skill_chillingarmor (Bloodlust)
				// Note: stamina (10) & maxstamina (11) removed — Fatigue uses server-authoritative
				// discrete bands refreshed & synced explicitly on band transitions (zero sprint churn).
				rule.callback        = &OnCastaliaStatRule;
				rule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &rule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			{
				D2RL::Stats::StatRule lrRule{};
				lrRule.structSize      = D2RL::Stats::StatRuleSize;
				lrRule.flags           = 0;
				lrRule.priority        = 0;
				lrRule.statId          = 89; // item_lightradius
				lrRule.unitMask        = D2RL::Stats::RulePlayers;
				lrRule.dependencyCount = 0;
				lrRule.callback        = &OnCastaliaStatRule;
				lrRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &lrRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			{
				D2RL::Stats::StatRule kbRule{};
				kbRule.structSize      = D2RL::Stats::StatRuleSize;
				kbRule.flags           = 0;
				kbRule.priority        = 0;
				kbRule.statId          = 81; // item_knockback
				kbRule.unitMask        = D2RL::Stats::RulePlayers;
				kbRule.dependencyCount = 3;
				kbRule.dependencies[0] = 10;  // stamina
				kbRule.dependencies[1] = 11;  // maxstamina
				kbRule.dependencies[2] = 168; // skill_chillingarmor (Bloodlust)
				kbRule.callback        = &OnCastaliaStatRule;
				kbRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &kbRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			{
				D2RL::Stats::StatRule sdRule{};
				sdRule.structSize      = D2RL::Stats::StatRuleSize;
				sdRule.flags           = 0;
				sdRule.priority        = 0;
				sdRule.statId          = 154; // item_staminadrainpct
				sdRule.unitMask        = D2RL::Stats::RulePlayers;
				sdRule.dependencyCount = 0;
				sdRule.callback        = &OnCastaliaStatRule;
				sdRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &sdRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			for (uint16_t dmgStat : { static_cast<uint16_t>(17), static_cast<uint16_t>(18) }) {
				D2RL::Stats::StatRule mhRule{};
				mhRule.structSize      = D2RL::Stats::StatRuleSize;
				mhRule.flags           = 0;
				mhRule.priority        = 0;
				mhRule.statId          = dmgStat; // item_maxdamage_percent / item_mindamage_percent
				mhRule.unitMask        = D2RL::Stats::RulePlayers;
				mhRule.dependencyCount = 3;
				mhRule.dependencies[0] = 6;   // hitpoints
				mhRule.dependencies[1] = 7;   // maxhp
				mhRule.dependencies[2] = 313; // item_ac_vs_monster (Missing-Life ED%)
				mhRule.callback        = &OnCastaliaStatRule;
				mhRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &mhRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			for (uint16_t absStat : { static_cast<uint16_t>(143), static_cast<uint16_t>(145), static_cast<uint16_t>(149) }) {
				D2RL::Stats::StatRule abRule{};
				abRule.structSize      = D2RL::Stats::StatRuleSize;
				abRule.flags           = 0;
				abRule.priority        = 0;
				abRule.statId          = absStat; // item_absorbfire / item_absorblight / item_absorbcold
				abRule.unitMask        = D2RL::Stats::RulePlayers;
				abRule.dependencyCount = 1;
				abRule.dependencies[0] = 293; // item_find_magic_bytime (Stand-Your-Ground Flat Absorb)
				abRule.callback        = &OnCastaliaStatRule;
				abRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &abRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			for (uint16_t fhStat : { static_cast<uint16_t>(34), static_cast<uint16_t>(35) }) {
				D2RL::Stats::StatRule fhRule{};
				fhRule.structSize      = D2RL::Stats::StatRuleSize;
				fhRule.flags           = 0;
				fhRule.priority        = 0;
				fhRule.statId          = fhStat; // normal_damage_reduction / magic_damage_reduction
				fhRule.unitMask        = (fhStat == 35) ? (D2RL::Stats::RulePlayers | D2RL::Stats::RuleMonsters) : D2RL::Stats::RulePlayers;
				fhRule.dependencyCount = 1;
				fhRule.dependencies[0] = 292; // item_find_gold_bytime (First-Hit Guard Flat PDR & MDR)
				fhRule.callback        = &OnCastaliaStatRule;
				fhRule.userData        = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &fhRule, &rh) == D2RL::Stats::Result::Success) {
					++ok;
				}
			}
			// Castalia v1.2.0 Unique Archetype Director monster-only stat rules
			// (Stats 36, 16, 105, 99, 329, 330, 331, 35 are already registered on RuleMonsters above.)
			static constexpr uint32_t kUniqueMonStats[] = {
				37, 39, 41, 43, 45,                // magic/fire/light/cold/poison resists (99% cap)
				48, 49, 50, 51, 52, 53,            // fire/light/magic min/max dmg
				54, 55, 56, 57, 58, 59,            // cold/poison min/max/length
				60, 62,                            // lifedrainmindam, manadrainmindam
				25, 67, 68, 69, 119, 135, 136,     // damagepercent, frw, ias, animrate, ar%, ow, cb
				332, 357,                          // passive_pois_mastery, passive_mag_mastery
				76, 171, 127                       // Mercenary Veteran Bond: item_maxhp_percent, skill_armor_percent, item_allskills
			};
			uint32_t monOk = 0;
			for (uint32_t sid : kUniqueMonStats) {
				D2RL::Stats::StatRule mRule{};
				mRule.structSize = D2RL::Stats::StatRuleSize;
				mRule.flags      = 0;
				mRule.priority   = 0;
				mRule.statId     = sid;
				mRule.unitMask   = D2RL::Stats::RuleMonsters;
				// Berserker <40% HP execute enrage dynamically depends on hitpoints (6) & maxhp (7)
				if (sid == 25 || sid == 67 || sid == 68 || sid == 69 || sid == 119) {
					mRule.dependencyCount = 2;
					mRule.dependencies[0] = 6;
					mRule.dependencies[1] = 7;
				} else {
					mRule.dependencyCount = 0;
				}
				mRule.callback = &OnCastaliaStatRule;
				mRule.userData = nullptr;
				D2RL::Stats::RuleHandle rh = D2RL::Stats::InvalidHandle;
				if (gStatSvc->registerStatRule(gCtx, &mRule, &rh) == D2RL::Stats::Result::Success) {
					++monOk;
				}
			}
			LogLine("[CastaliaCore] StatService unified rules registered: %u/21 (unique_mon=%u/%u)",
				ok, monOk, static_cast<unsigned>(sizeof(kUniqueMonStats) / sizeof(kUniqueMonStats[0])));
		}

		if (gNetSvc && gNetSvc->registerChannel) {
			D2RL::Network::ChannelRegistration reg{};
			reg.structSize         = D2RL::Network::ChannelRegistrationSize;
			reg.flags              = 0;
			reg.localChannelId     = 1;
			reg.reserved           = 0;
			reg.reserved2          = 0;
			reg.compatibilityToken = 0x43415354434F5245ULL;
			reg.hostMessage        = &OnCoreNetHostMessage;
			reg.clientMessage      = &OnCoreNetClientMessage;
			reg.connectionState    = &OnCoreNetConnectionState;
			reg.userData           = nullptr;
			auto cr = gNetSvc->registerChannel(gCtx, &reg, &gCoreNetChan);
			LogLine("[CastaliaCore] registerChannel rc=%u chan=%llu",
				static_cast<uint32_t>(cr), (unsigned long long)gCoreNetChan);
		}
		ResolveSoulTotemTxtFileNos();
		if (gNetSvc && gNetSvc->wrapClientCommand) {
			D2RL::Network::ClientCommandWrapperRegistration wreg{};
			wreg.structSize = sizeof(wreg);
			wreg.opcode     = 0x26u;
			wreg.callback   = &OnWrapUseItem0x26;
			const auto wr = gNetSvc->wrapClientCommand(gCtx, &wreg, &gUseItem0x26Handle);
			LogLine("[MercRevive] wrapClientCommand(0x26) res=%u handle=%llu",
				static_cast<unsigned>(wr), static_cast<unsigned long long>(gUseItem0x26Handle));
		}
		if (gLifeSvc && gLifeSvc->registerGameplayEventListener) {
			static constexpr D2RL::Lifecycle::GameplayEventKind kKinds[5] = {
				D2RL::Lifecycle::GameplayEventKind::LocalPlayerReady,
				D2RL::Lifecycle::GameplayEventKind::TownChanged,
				D2RL::Lifecycle::GameplayEventKind::PlayerResurrected,
				D2RL::Lifecycle::GameplayEventKind::LevelChanged,
				D2RL::Lifecycle::GameplayEventKind::GameLeft,
			};
			for (auto kind : kKinds) {
				D2RL::Lifecycle::GameplayEventListener lst{};
				lst.structSize = D2RL::Lifecycle::GameplayEventListenerSize;
				lst.flags      = 0;
				lst.kind       = kind;
				lst.reserved   = 0;
				lst.callback   = &OnCoreGameplayEvent;
				lst.userData   = nullptr;
				D2RL::Lifecycle::ListenerHandle h = D2RL::Lifecycle::InvalidHandle;
				auto lr = gLifeSvc->registerGameplayEventListener(gCtx, &lst, &h);
				LogLine("[CastaliaCore] registerGameplayEvent(kind=%u) rc=%u",
					static_cast<unsigned>(kind), static_cast<uint32_t>(lr));
			}
		}
		if (gLifeSvc && gLifeSvc->registerMonsterDeathListener) {
			D2RL::Lifecycle::MonsterDeathListener md{};
			md.structSize = D2RL::Lifecycle::MonsterDeathListenerSize;
			md.flags      = 0;
			md.callback   = &OnCoreMonsterDeath;
			md.userData   = nullptr;
			D2RL::Lifecycle::ListenerHandle hMd = D2RL::Lifecycle::InvalidHandle;
			auto mr = gLifeSvc->registerMonsterDeathListener(gCtx, &md, &hMd);
			LogLine("[CastaliaCore] registerMonsterDeathListener rc=%u", static_cast<uint32_t>(mr));
		}
	}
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
	gWatchdogRunning.store(true, std::memory_order_relaxed);
	gWatchdogThread = std::thread(IdleFlushWatchdog);

	if (gCtx->QueryService(&gChatCommands) == D2RL::ServiceQueryResult::Success &&
		D2RL::HasChatCommandServiceField(gChatCommands, D2RL::ChatCommandServiceRequiredSize)) {
		const auto r1 = gChatCommands->registerCommand(gCtx, "n", &OnNoteCommand, nullptr);
		const auto r2 = gChatCommands->registerCommand(gCtx, "note", &OnNoteCommand, nullptr);
		const auto r3 = gChatCommands->registerCommand(gCtx, "sort", &OnSortCommand, nullptr);
		const auto r4 = gChatCommands->registerCommand(gCtx, "uniques", &OnUniquesCommand, nullptr);
		const auto r5 = gChatCommands->registerCommand(gCtx, "reloadarchetypes", &OnReloadArchetypesCommand, nullptr);
		const auto r6 = gChatCommands->registerCommand(gCtx, "ping", &OnPingCommand, nullptr);
		const auto r7 = gChatCommands->registerCommand(gCtx, "merc", &OnMercCommand, nullptr);
		const auto r8 = gChatCommands->registerCommand(gCtx, "probemerc", &OnProbeMercCommand, nullptr);
		LogLine("[Castalia] Playtest chat commands registered (/n=%u, /note=%u, /sort=%u, /uniques=%u, /reloadarchetypes=%u, /ping=%u, /merc=%u, /probemerc=%u)",
			static_cast<unsigned>(r1), static_cast<unsigned>(r2), static_cast<unsigned>(r3), static_cast<unsigned>(r4), static_cast<unsigned>(r5), static_cast<unsigned>(r6), static_cast<unsigned>(r7), static_cast<unsigned>(r8));
	} else {
		LogLine("[Castalia] ChatCommandService unavailable (1.3.1-beta); using console `n` + live-context.json.");
	}
	(void)gCtx->RegisterConsoleCommand("n", &OnConsoleNoteCommand, "Save a Castalia playtest note with live 3m encounter context.");
	(void)gCtx->RegisterConsoleCommand("note", &OnConsoleNoteCommand, "Save a Castalia playtest note with live 3m encounter context.");
	(void)gCtx->RegisterConsoleCommand("sort", &OnConsoleSortCommand, "Auto-sort Inventory (visible 10x4 grid; Cube untouched).");

	if (gCtx->QueryService(&gInputSvc) == D2RL::ServiceQueryResult::Success &&
		D2RL::HasInputServiceField(gInputSvc, D2RL::InputServiceRequiredSize) &&
		gInputSvc->registerAction) {
		D2RL::Input::ActionRegistration reg{};
		reg.structSize       = D2RL::Input::ActionRegistrationSize;
		reg.flags            = 0;
		reg.logicalId        = "sort-inventory";
		reg.displayName      = "Sort Inventory";
		reg.category         = "Castalia";
		reg.defaultPrimary   = { D2RL::Input::Key::S, D2RL::Input::Modifier::Alt };
		reg.defaultSecondary = { D2RL::Input::Key::None, D2RL::Input::Modifier::None };
		reg.callback         = &OnSortHotkeyAction;
		reg.userData         = nullptr;
		const auto irc = gInputSvc->registerAction(gCtx, &reg, &gSortAction);
		LogLine("[CastaliaSort] Registered InputService action 'sort-inventory' (Alt+S) rc=%u", static_cast<unsigned>(irc));
	}

	if (gCtx->QueryService(&gSharedEvents) == D2RL::ServiceQueryResult::Success &&
		gSharedEvents && gSharedEvents->registerUiMessageListener) {
		D2RL::SharedEvents::UiMessageListener listener{};
		listener.structSize = D2RL::SharedEvents::UiMessageListenerSize;
		listener.flags      = 0;
		listener.priority   = 0;
		listener.reserved   = 0;
		listener.callback   = &OnCastaliaUiMessage;
		listener.userData   = nullptr;
		const auto urc = gSharedEvents->registerUiMessageListener(gCtx, &listener, &gUiMsgListener);
		LogLine("[CastaliaSort] Registered UiMessageListener (CastaliaSort:Click) rc=%u", static_cast<unsigned>(urc));
	}
	if (gCtx->QueryService(&gWidgetSvc) != D2RL::ServiceQueryResult::Success) {
		gWidgetSvc = nullptr;
	}
	if (gCtx->QueryService(&gSoundSvc) != D2RL::ServiceQueryResult::Success) {
		gSoundSvc = nullptr;
	}
	if (gCtx->QueryService(&gCombatSvc) == D2RL::ServiceQueryResult::Success && gCombatSvc) {
		if (gCombatSvc->registerTimedStateListener) {
			D2RL::Combat::TimedStateListener ampLst{};
			ampLst.structSize = D2RL::Combat::TimedStateListenerSize;
			ampLst.flags      = 0;
			ampLst.priority   = 0;
			ampLst.stateId    = CastaliaUnique::kWitherArmorStateId;
			ampLst.callback   = &OnAmpDamageTimedState;
			ampLst.userData   = nullptr;
			const auto arc = gCombatSvc->registerTimedStateListener(gCtx, &ampLst, &gAmpTimedStateHandle);
			LogLine("[CastaliaCore] registerTimedStateListener(witherarmor=%u) rc=%u",
				CastaliaUnique::kWitherArmorStateId, static_cast<uint32_t>(arc));

			const uint32_t breakStates[3] = { 27u, 60u, CastaliaUnique::kBarWarCryDebuffStateId }; // taunt, decrepify, bar_warcry_debuff
			for (int i = 0; i < 3; ++i) {
				D2RL::Combat::TimedStateListener bLst{};
				bLst.structSize = D2RL::Combat::TimedStateListenerSize;
				bLst.flags      = 0;
				bLst.priority   = 0;
				bLst.stateId    = breakStates[i];
				bLst.callback   = &OnArmorBreakSfxTimedState;
				bLst.userData   = nullptr;
				const auto brc = gCombatSvc->registerTimedStateListener(gCtx, &bLst, &gArmorBreakSfxHandles[i]);
				LogLine("[CastaliaCore] registerTimedStateListener(armor_break_sfx=%u) rc=%u",
					breakStates[i], static_cast<uint32_t>(brc));
			}
		}
		if (gCombatSvc->registerProcCastListener) {
			D2RL::Combat::ProcCastListener procLst{};
			procLst.structSize = D2RL::Combat::ProcCastListenerSize;
			procLst.flags      = 0;
			procLst.priority   = 0;
			procLst.reserved   = 0;
			procLst.callback   = &OnAmpDamageProcCast;
			procLst.userData   = nullptr;
			const auto prc = gCombatSvc->registerProcCastListener(gCtx, &procLst, &gAmpProcCastHandle);
			LogLine("[CastaliaCore] registerProcCastListener(wither_armor_proc) rc=%u", static_cast<uint32_t>(prc));
		}
	}

	LogLine("[Castalia] Server module active (zone telemetry=ON, playtest_notes=ON, expedition_mode=%s)", gExpeditionEnabled ? "ON" : "OFF");
	return true;
}

static void ShutdownPlugin() {
	if (gCombatSvc && gCtx) {
		if (gCombatSvc->unregisterListener) {
			if (gAmpTimedStateHandle != D2RL::Combat::InvalidHandle) {
				gCombatSvc->unregisterListener(gCtx, gAmpTimedStateHandle);
			}
			if (gAmpProcCastHandle != D2RL::Combat::InvalidHandle) {
				gCombatSvc->unregisterListener(gCtx, gAmpProcCastHandle);
			}
			for (int i = 0; i < 3; ++i) {
				if (gArmorBreakSfxHandles[i] != D2RL::Combat::InvalidHandle) {
					gCombatSvc->unregisterListener(gCtx, gArmorBreakSfxHandles[i]);
				}
				gArmorBreakSfxHandles[i] = D2RL::Combat::InvalidHandle;
			}
		}
		gAmpTimedStateHandle = D2RL::Combat::InvalidHandle;
		gAmpProcCastHandle   = D2RL::Combat::InvalidHandle;
		gCombatSvc = nullptr;
	}
	gSoundSvc = nullptr;
	if (gEncounterSvc && gCtx && gEncounterProvider != D2RL::Encounters::InvalidProviderHandle) {
		if (gEncounterSvc->unregisterProvider) {
			gEncounterSvc->unregisterProvider(gCtx, gEncounterProvider);
		}
		gEncounterProvider = D2RL::Encounters::InvalidProviderHandle;
		gEncounterSvc = nullptr;
	}
	if (gOverlaySvc && gCtx && gOverlayCb != D2RL::Overlay::InvalidCallbackHandle) {
		if (gOverlaySvc->unregisterFrameCallback) {
			gOverlaySvc->unregisterFrameCallback(gCtx, gOverlayCb);
		}
		gOverlayCb = D2RL::Overlay::InvalidCallbackHandle;
		gOverlaySvc = nullptr;
	}
	CloseUniqueSublinePanel(gCtx);
	if (gPanelSvc && gCtx && gSublinePanel != 0) {
		if (gPanelSvc->unregisterPanel) {
			gPanelSvc->unregisterPanel(gCtx, gSublinePanel);
		}
		gSublinePanel = 0;
		gPanelSvc = nullptr;
	}
	if (gResSvc && gCtx && gSublineRes != 0) {
		if (gResSvc->unregisterResource) {
			gResSvc->unregisterResource(gCtx, gSublineRes);
		}
		gSublineRes = 0;
		gResSvc = nullptr;
	}
	ClearUniqueArchetypes();
	if (gSharedEvents && gCtx && gUiMsgListener != 0) {
		if (gSharedEvents->unregisterUiMessageListener) {
			gSharedEvents->unregisterUiMessageListener(gCtx, gUiMsgListener);
		}
		gUiMsgListener = 0;
		gSharedEvents = nullptr;
	}
	if (gInputSvc && gCtx && gSortAction != 0) {
		if (gInputSvc->unregisterAction) {
			gInputSvc->unregisterAction(gCtx, gSortAction);
		}
		gSortAction = 0;
		gInputSvc = nullptr;
	}
	if (gNetSvc && gCtx && gUseItem0x26Handle != D2RL::Network::InvalidClientCommandWrapperHandle) {
		if (gNetSvc->unwrapClientCommand) {
			gNetSvc->unwrapClientCommand(gCtx, gUseItem0x26Handle);
		}
		gUseItem0x26Handle = D2RL::Network::InvalidClientCommandWrapperHandle;
	}
	if (gNetSvc && gCtx && gMercProbe0x52Handle != D2RL::Network::InvalidClientCommandWrapperHandle) {
		if (gNetSvc->unwrapClientCommand) {
			gNetSvc->unwrapClientCommand(gCtx, gMercProbe0x52Handle);
		}
		gMercProbe0x52Handle = D2RL::Network::InvalidClientCommandWrapperHandle;
	}
	if (gChatCommands && gCtx) {
		if (gChatCommands->unregisterCommand) {
			gChatCommands->unregisterCommand(gCtx, "n");
			gChatCommands->unregisterCommand(gCtx, "note");
			gChatCommands->unregisterCommand(gCtx, "sort");
			gChatCommands->unregisterCommand(gCtx, "uniques");
			gChatCommands->unregisterCommand(gCtx, "reloadarchetypes");
			gChatCommands->unregisterCommand(gCtx, "ping");
			gChatCommands->unregisterCommand(gCtx, "merc");
			gChatCommands->unregisterCommand(gCtx, "probemerc");
		}
		gChatCommands = nullptr;
	}
	gWatchdogRunning.store(false, std::memory_order_relaxed);
	if (gWatchdogThread.joinable()) gWatchdogThread.join();
	FlushZoneVisit();
	gCombatStam.clear();
	gTimedPortals.clear();
	gIgnoredQuestPortals.clear();
	if (gLogFile) {
		LogLine("castalia-expedition shutdown.");
		std::fclose(gLogFile);
		gLogFile = nullptr;
	}
}

} // namespace

namespace castalia {

bool Server_Load(const D2RL::PluginContext* context, bool expeditionEnabled) noexcept {
	if (context == nullptr) return false;
	return InitPlugin(context, expeditionEnabled);
}

void Server_Unload() noexcept {
	ShutdownPlugin();
}

} // namespace castalia
