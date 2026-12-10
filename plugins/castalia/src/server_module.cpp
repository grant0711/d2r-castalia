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
#include <D2RLPlugin/api.h>
#include <D2RLPlugin/item.h>
#include <D2RLPlugin/item_interactions.h>
#include <D2RLPlugin/network.h>
#include <D2RLPlugin/shared_events.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <mutex>
#include <string>
#include <thread>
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

static constexpr int32_t  kRoomUnitFirstOff     = 0xa8;
static constexpr int32_t  kUnitRoomNextOff      = 0x160;
static constexpr uint32_t kPortalDurationFrames = 15 * 25; // 15 seconds @ 25 FPS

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
static bool                       gExpeditionEnabled = false;
static uint32_t                   gTickCount  = 0;
static uint32_t                   gTrackedPlayerGuid = 0;
static int32_t                    gLastLoggedLvl = -1;
static std::vector<TimedPortal>   gTimedPortals;
static std::vector<uint32_t>      gIgnoredQuestPortals;

// Mercenary Field Revival prototype services & handles
static const D2RL::ItemInteractionService*       gItemInteractions = nullptr;
static const D2RL::ItemService*                  gItems = nullptr;
static const D2RL::NetworkService*               gNetwork = nullptr;
static D2RL::ItemInteractions::ListenerHandle    gEffigyListener = D2RL::ItemInteractions::InvalidHandle;
static D2RL::Network::ClientCommandObserverHandle gMercCmdObserver = D2RL::Network::InvalidClientCommandObserverHandle;
static D2RL::Network::ClientCommandWrapperHandle  gUseItemWrapper  = D2RL::Network::InvalidClientCommandWrapperHandle;
static const D2RL::SharedEventService*            gSharedEvents    = nullptr;
static D2RL::SharedEvents::ListenerHandle         gTooltipProbe    = D2RL::SharedEvents::InvalidHandle;
static std::atomic<bool>                          gMercProbeScanned{ false };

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

static bool IsTownPortalAlreadyTracked(uint32_t townGuid) {
	for (const auto& tp : gTimedPortals) {
		if (tp.townGuid == townGuid) return true;
	}
	return false;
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
	bool hasStr = false, hasEne = false, hasDex = false, hasVit = false;
	bool hasLevel = false, hasDef = false;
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
				if (townGuid == 0 && IsQuestExitPortalLevel(lvl)) {
					// One-sided quest exit portal (Andariel Catacombs 4 / Tyrael Duriel Tomb):
					// has no Town twin -> leave clickable and never vanish!
					gIgnoredQuestPortals.push_back(uGuid);
					LogLine("[Expedition] Ignoring one-sided quest portal guid=%u (lvl=%d, town=0)",
						uGuid, lvl);
				} else {
					// Every Object 59 portal outside Catacombs 4 / Duriel's Lair (or with a town twin)
					// is a Summoning Stone portal: lock one-way immediately even if town twin spawns a tick later.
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
	FILE* nf = std::fopen("mods/castalia/d2rloader/logs/playtest-notes.jsonl", "a");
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
	FILE* lf = std::fopen("mods/castalia/d2rloader/logs/live-context.json.tmp", "w");
	if (lf) {
		std::fwrite(json.data(), 1, json.size(), lf);
		std::fflush(lf);
		std::fclose(lf);
		MoveFileExA("mods/castalia/d2rloader/logs/live-context.json.tmp",
		            "mods/castalia/d2rloader/logs/live-context.json",
		            MOVEFILE_REPLACE_EXISTING);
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
		gTimedPortals.clear();
		gIgnoredQuestPortals.clear();
		ResetPlaytestBuffers();
		LogLine("[Expedition] New server game=%p", game);
	}
	++gTickCount;
	SamplePlayerSkills25Hz(game);
	if ((gTickCount % 5) == 0) {
		auto iterPlayers = reinterpret_cast<IterPlayersFn>(gBase + kRvaIterPlayers);
		iterPlayers(game, &ProcessPlayerRoom, nullptr);
		if (gExpeditionEnabled) ExpireTimedPortals(game);
	}
}

static void DumpHexRva(const char* label, uint32_t startRva, uint32_t len) {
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

static void ScanResurrectMercCandidates() {
	if (!gBase || gMercProbeScanned.exchange(true)) return;
	// Verified from .rdata C2S table @ 0x1647b50: [0x36]=0x34fa00 (HireMerc), [0x52]=0x34faa0 (ResurrectMerc)!
	DumpHexRva("C2S_0x52_ResurrectMerc", 0x34faa0u, 0x160u);
	// Also list all E8 call targets inside 0x34faa0..0x34fc00
	const uint8_t* p = reinterpret_cast<const uint8_t*>(gBase);
	for (uint32_t rva = 0x34faa0u; rva < 0x34fc00u; ++rva) {
		uint8_t op = 0;
		if (!SafeReadU8(p + rva, &op) || op != 0xE8u) continue;
		uint32_t relU = 0;
		if (!SafeReadU32(p + rva + 1, &relU)) continue;
		const int64_t tgt = static_cast<int64_t>(rva) + 5 + static_cast<int32_t>(relU);
		if (tgt >= 0x1000 && tgt < 0x15db000) {
			LogLine("[MercProbe] 0x34faa0+0x%x CALL -> D2R+0x%llx", rva - 0x34faa0u, (unsigned long long)tgt);
		}
	}
}

static void __cdecl OnTooltipColorProbe(const D2RL::PluginContext*, D2RL::SharedEvents::ItemTooltipEvent* ev, void*) noexcept {
	if (!ev || ev->structSize < D2RL::SharedEvents::ItemTooltipEventRequiredSize || !ev->text || ev->capacity < 512) return;
	// Test candidate D2R inline color marker byte sequences for PluginSDK #7:
	//   A: U+E07E + "c1"  (EE 81 BE 63 31)
	//   B: U+E07E + "1"   (EE 81 BE 31)
	//   C: U+E07E + "2"   (EE 81 BE 32)
	//   D: U+E07E + "4"   (EE 81 BE 34)
	//   E: U+E07E + "U"   (EE 81 BE 55)
	//   F: UTF-8 "ÿc1"    (C3 BF 63 31)
	static constexpr char kProbe[] =
		"A: \xEE\x81\xBE" "c1Red?\n"
		"B: \xEE\x81\xBE" "1Red?\n"
		"C: \xEE\x81\xBE" "2Green?\n"
		"D: \xEE\x81\xBE" "4Gold?\n"
		"E: \xEE\x81\xBE" "UColorU?\n"
		"F: \xC3\xBF" "c1Utf8Yc1";
	const size_t n = sizeof(kProbe) - 1;
	std::memcpy(ev->text, kProbe, n + 1);
	ev->length = static_cast<uint32_t>(n);
}

static D2RL::Network::ClientCommandOutcome __cdecl OnWrapUseItem0x26(
	const D2RL::PluginContext* ctx,
	const D2RL::Network::ClientCommandRequest* req,
	void*) noexcept
{
	if (!ctx || !req || !req->bytes || req->size < 14) {
		if (req && req->callNext) (void)req->callNext(req);
		return D2RL::Network::ClientCommandOutcome::PassThrough;
	}
	uint32_t itemGuid = 0;
	std::memcpy(&itemGuid, req->bytes + 10, sizeof(itemGuid));
	Game* game = gLastGame;
	if (game && gBase && itemGuid != 0) {
		auto findUnit = reinterpret_cast<FindUnitFn>(gBase + kRvaFindUnit);
		Unit* item = findUnit(game, 4 /* UNIT_ITEM */, itemGuid);
		if (item) {
			uint32_t txtFileNo = 0;
			SafeReadU32(reinterpret_cast<const uint8_t*>(item) + 0x04, &txtFileNo);
			if (txtFileNo >= 1672u && txtFileNo <= 1674u) {
				const int tier = static_cast<int>(txtFileNo - 1671u);
				LogLine("[MercRevive] Intercepted right-click Soul Effigy tier=%d (guid=%u, txt=%u)", tier, itemGuid, txtFileNo);
				if (gChatCommands && gChatCommands->postLocalLine) {
					char msg[160];
					std::snprintf(msg, sizeof(msg), "[Castalia] Right-clicked Soul Effigy (Tier %d) — ready to wire ResurrectMerc!", tier);
					gChatCommands->postLocalLine(ctx, msg);
				}
				return D2RL::Network::ClientCommandOutcome::Done;
			}
		}
	}
	if (req->callNext) (void)req->callNext(req);
	return D2RL::Network::ClientCommandOutcome::PassThrough;
}

static void __cdecl OnMercProbeClientCmd(const D2RL::PluginContext*, const D2RL::Network::ClientCommandEvent* ev, void*) noexcept {
	if (!ev || !ev->bytes || ev->size == 0) return;
	// Log Inventory/UseItem (0x18..0x2E) + NPC/Mercenary opcodes (0x2F..0x6F)
	if (ev->opcode < 0x18u || ev->opcode > 0x6Fu) return;
	char hex[128] = {};
	size_t pos = 0;
	const uint32_t n = std::min<uint32_t>(ev->size, 24u);
	for (uint32_t i = 0; i < n && pos + 4 < sizeof(hex); ++i) {
		pos += static_cast<size_t>(std::snprintf(hex + pos, sizeof(hex) - pos, "%02x ", ev->bytes[i]));
	}
	LogLine("[MercProbe] C2S op=0x%02x size=%u res=%lld flags=%u bytes=[%s]",
		ev->opcode, ev->size, static_cast<long long>(ev->result),
		static_cast<unsigned>(ev->flags), hex);
	static std::atomic<bool> loggedStack{ false };
	if ((ev->opcode == 0x52u || ev->opcode == 0x2Fu) && !loggedStack.exchange(true)) {
		void* frames[16] = {};
		const USHORT cnt = CaptureStackBackTrace(0, 16, frames, nullptr);
		char stk[384] = {};
		size_t sp = 0;
		for (USHORT i = 0; i < cnt && sp + 24 < sizeof(stk); ++i) {
			const uintptr_t addr = reinterpret_cast<uintptr_t>(frames[i]);
			if (addr >= gBase && addr < gBase + 0x2800000ULL) {
				sp += static_cast<size_t>(std::snprintf(stk + sp, sizeof(stk) - sp, "D2R+0x%llx ", (unsigned long long)(addr - gBase)));
			} else {
				sp += static_cast<size_t>(std::snprintf(stk + sp, sizeof(stk) - sp, "0x%llx ", (unsigned long long)addr));
			}
		}
		LogLine("[MercProbe] C2S 0x%02x backtrace: %s", ev->opcode, stk);
	}
}

static D2RL::ItemInteractions::Decision __cdecl OnEffigyActivated(
	const D2RL::PluginContext* ctx,
	const D2RL::ItemInteractions::ItemInteractionEvent* ev,
	void*) noexcept
{
	if (!ctx || !ev) return D2RL::ItemInteractions::Decision::Continue;
	if (!gItems || !gItems->getItemInfo) {
		LogLine("[MercRevive] OnEffigyActivated fired but gItems is null!");
		return D2RL::ItemInteractions::Decision::Continue;
	}
	D2RL::Items::ItemInfo info{};
	info.structSize = D2RL::Items::ItemInfoSize;
	const auto gr = gItems->getItemInfo(ctx, ev->item, &info);
	if (gr != D2RL::Items::Result::Success) {
		LogLine("[MercRevive] getItemInfo failed res=%u", static_cast<unsigned>(gr));
		return D2RL::ItemInteractions::Decision::Continue;
	}
	char codeStr[5] = {
		static_cast<char>(info.code & 0xFFu),
		static_cast<char>((info.code >> 8) & 0xFFu),
		static_cast<char>((info.code >> 16) & 0xFFu),
		static_cast<char>((info.code >> 24) & 0xFFu),
		'\0'
	};
	LogLine("[MercRevive] ItemActivated code='%s' (0x%08x) page=%d x=%d y=%d", codeStr, info.code, ev->inventoryPage, ev->cellX, ev->cellY);
	const uint32_t c1 = D2RL::Items::MakeItemCode("me1");
	const uint32_t c2 = D2RL::Items::MakeItemCode("me2");
	const uint32_t c3 = D2RL::Items::MakeItemCode("me3");
	int tier = 0;
	if (info.code == c1) tier = 1;
	else if (info.code == c2) tier = 2;
	else if (info.code == c3) tier = 3;
	if (tier == 0) return D2RL::ItemInteractions::Decision::Continue;

	if (gChatCommands && gChatCommands->postLocalLine) {
		char msg[160];
		std::snprintf(msg, sizeof(msg), "[Castalia] Soul Effigy (Tier %d) activated cleanly!", tier);
		gChatCommands->postLocalLine(ctx, msg);
	}
	return D2RL::ItemInteractions::Decision::Consume;
}

static bool InitPlugin(const D2RL::PluginContext* ctx, bool expeditionEnabled) {
	gExpeditionEnabled = expeditionEnabled;
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	gLogFile = std::fopen("mods/castalia/d2rloader/logs/castalia-expedition.log", "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.5.2 init: D2R base=0x%llx", (unsigned long long)gBase);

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
	gWatchdogRunning.store(true, std::memory_order_relaxed);
	gWatchdogThread = std::thread(IdleFlushWatchdog);

	if (gCtx->QueryService(&gChatCommands) == D2RL::ServiceQueryResult::Success &&
		D2RL::HasChatCommandServiceField(gChatCommands, D2RL::ChatCommandServiceRequiredSize)) {
		const auto r1 = gChatCommands->registerCommand(gCtx, "n", &OnNoteCommand, nullptr);
		const auto r2 = gChatCommands->registerCommand(gCtx, "note", &OnNoteCommand, nullptr);
		LogLine("[Castalia] Playtest chat commands registered (/n=%u, /note=%u)",
			static_cast<unsigned>(r1), static_cast<unsigned>(r2));
	} else {
		LogLine("[Castalia] ChatCommandService unavailable (1.3.1-beta); using console `n` + live-context.json.");
	}
	(void)gCtx->RegisterConsoleCommand("n", &OnConsoleNoteCommand, "Save a Castalia playtest note with live 3m encounter context.");
	(void)gCtx->RegisterConsoleCommand("note", &OnConsoleNoteCommand, "Save a Castalia playtest note with live 3m encounter context.");

	// Mercenary Field Revival prototype: observe C2S 0x20 (UseItem) & NPC opcodes + Dispatch table scan
	(void)gCtx->QueryService(&gItems);
	if (gCtx->QueryService(&gNetwork) == D2RL::ServiceQueryResult::Success &&
		gNetwork && gNetwork->observeClientCommands) {
		D2RL::Network::ClientCommandObserverRegistration reg{};
		reg.structSize = sizeof(reg);
		for (uint8_t op = 0x18u; op <= 0x6Fu; ++op) {
			D2RL::ClientCommands::SetOpcode(&reg.opcodes, op);
		}
		reg.callback = &OnMercProbeClientCmd;
		const auto nr = gNetwork->observeClientCommands(gCtx, &reg, &gMercCmdObserver);
		LogLine("[MercProbe] ClientCommandObserver registered (res=%u, handle=%llu)",
			static_cast<unsigned>(nr), static_cast<unsigned long long>(gMercCmdObserver));
		if (gNetwork->wrapClientCommand) {
			D2RL::Network::ClientCommandWrapperRegistration wreg{};
			wreg.structSize = sizeof(wreg);
			wreg.opcode = 0x26u;
			wreg.callback = &OnWrapUseItem0x26;
			const auto wr = gNetwork->wrapClientCommand(gCtx, &wreg, &gUseItemWrapper);
			LogLine("[MercRevive] wrapClientCommand(0x26) res=%u handle=%llu",
				static_cast<unsigned>(wr), static_cast<unsigned long long>(gUseItemWrapper));
		}
	}
	ScanResurrectMercCandidates();

	if (gCtx->QueryService(&gSharedEvents) == D2RL::ServiceQueryResult::Success &&
		gSharedEvents && D2RL::HasSharedEventServiceField(gSharedEvents, D2RL::SharedEventServiceRequiredSize)) {
		D2RL::SharedEvents::ItemTooltipListener tl{};
		tl.structSize = D2RL::SharedEvents::ItemTooltipListenerSize;
		tl.region = D2RL::SharedEvents::ItemTooltipRegion::Description;
		tl.position = D2RL::SharedEvents::ItemTooltipPosition::Bottom;
		tl.callback = &OnTooltipColorProbe;
		const auto tr = gSharedEvents->registerItemTooltipListener(gCtx, &tl, &gTooltipProbe);
		LogLine("[TooltipProbe] registerItemTooltipListener res=%u handle=%llu",
			static_cast<unsigned>(tr), static_cast<unsigned long long>(gTooltipProbe));
	}

	LogLine("[Castalia] Server module active (zone telemetry=ON, playtest_notes=ON, expedition_mode=%s)", gExpeditionEnabled ? "ON" : "OFF");
	return true;
}

static void ShutdownPlugin() {
	if (gItemInteractions && gCtx && gEffigyListener != D2RL::ItemInteractions::InvalidHandle) {
		if (gItemInteractions->unregisterListener) {
			gItemInteractions->unregisterListener(gCtx, gEffigyListener);
		}
		gEffigyListener = D2RL::ItemInteractions::InvalidHandle;
	}
	if (gSharedEvents && gCtx && gTooltipProbe != D2RL::SharedEvents::InvalidHandle) {
		if (gSharedEvents->unregisterItemTooltipListener) {
			gSharedEvents->unregisterItemTooltipListener(gCtx, gTooltipProbe);
		}
		gTooltipProbe = D2RL::SharedEvents::InvalidHandle;
	}
	gSharedEvents = nullptr;
	if (gNetwork && gCtx && gUseItemWrapper != D2RL::Network::InvalidClientCommandWrapperHandle) {
		if (gNetwork->unwrapClientCommand) {
			gNetwork->unwrapClientCommand(gCtx, gUseItemWrapper);
		}
		gUseItemWrapper = D2RL::Network::InvalidClientCommandWrapperHandle;
	}
	if (gNetwork && gCtx && gMercCmdObserver != D2RL::Network::InvalidClientCommandObserverHandle) {
		if (gNetwork->unobserveClientCommands) {
			gNetwork->unobserveClientCommands(gCtx, gMercCmdObserver);
		}
		gMercCmdObserver = D2RL::Network::InvalidClientCommandObserverHandle;
	}
	gItemInteractions = nullptr;
	gItems = nullptr;
	gNetwork = nullptr;
	if (gChatCommands && gCtx) {
		if (gChatCommands->unregisterCommand) {
			gChatCommands->unregisterCommand(gCtx, "n");
			gChatCommands->unregisterCommand(gCtx, "note");
		}
		gChatCommands = nullptr;
	}
	gWatchdogRunning.store(false, std::memory_order_relaxed);
	if (gWatchdogThread.joinable()) gWatchdogThread.join();
	FlushZoneVisit();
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
