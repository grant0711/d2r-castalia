// Castalia Expedition Mode Server Plugin (D2RLoader PluginSDK ABI 4, MIT)
// Prototype v0.1:
//   - Verifies D2R 3.4.95032 OBJECTS_OperateFn table (RVA 0x164db40) and hooks
//     index 15 (OperatePortal) & index 23 (OperateWaypoint) safely via .rdata swap.
//   - Step 1 (1-Variable Diagnostic): logs exact D2ObjOperateFnStrc fields and
//     object/player level IDs on portal/waypoint interaction to verify layout
//     before enabling one-way portal blocking + 25-second portal expiration.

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
	.version     = "0.1.0",
	.author      = "Castalia",
	.description = "Expedition Mode server rules: one-way timed Totem of Resurrection portals.",
	.flags       = D2RL::PluginFlags::Server | D2RL::PluginFlags::NativeHooks,
};

// Candidate live table 0x238eac0 (.data, len=133)
static constexpr uintptr_t kRvaOperateTable   = 0x238eac0;
static constexpr uintptr_t kRvaPkt13          = 0x571400;  // table[0x13]
static constexpr uintptr_t kRvaUnitRoom       = 0x34b440;
static constexpr uintptr_t kRvaRoomLevel      = 0x2efc10;

struct Game;
struct Unit;
struct Room;

using OperateFn   = int32_t (*)(void* arg1, void* arg2, void* arg3, void* arg4);
using UnitRoomFn  = Room* (*)(Unit* unit);
using RoomLevelFn = int32_t (*)(Room* room);

static const D2RL::PluginContext* gCtx        = nullptr;
static uintptr_t                  gBase       = 0;
static FILE*                      gLogFile    = nullptr;
static OperateFn                  gOrigPortal = nullptr;
static OperateFn                  gOrigWP     = nullptr;
static bool                       gHooked     = false;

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

static void InspectUnit(const char* label, void* ptr) {
	if (!ptr) {
		LogLine("  %s: null", label);
		return;
	}
	uint32_t dwType = 0xFFFFFFFF, dwClass = 0xFFFFFFFF, dwGuid = 0xFFFFFFFF;
	SafeReadU32(reinterpret_cast<const uint8_t*>(ptr) + 0x00, &dwType);
	SafeReadU32(reinterpret_cast<const uint8_t*>(ptr) + 0x04, &dwClass);
	SafeReadU32(reinterpret_cast<const uint8_t*>(ptr) + 0x08, &dwGuid);
	int32_t lvl = -1;
	if (dwType <= 5 && gBase != 0) {
		auto unitRoom = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		__try {
			Room* r = unitRoom(reinterpret_cast<Unit*>(ptr));
			if (r) lvl = roomLevel(r);
		} __except (EXCEPTION_EXECUTE_HANDLER) {
			lvl = -999;
		}
	}
	LogLine("  %s=%p type=%u classId=%u guid=%u level=%d (town=%d)",
		label, ptr, dwType, dwClass, dwGuid, lvl, IsTownLevel(lvl) ? 1 : 0);
}

static void LogOperateCall(const char* name, void* a1, void* a2, void* a3, void* a4) {
	LogLine("[%s] a1=%p a2=%p a3=%p a4=%p", name, a1, a2, a3, a4);
	// In D2Game, OperateFn typically receives a single D2ObjOperateFnStrc* in rcx (a1):
	//   +0x00: Game* pGame, +0x08: Unit* pObject, +0x10: Unit* pPlayer, +0x18: int32_t nObjectIdx
	// Log the first 4 qwords of a1 safely so we see the exact layout immediately.
	if (a1) {
		uintptr_t f0 = 0, f1 = 0, f2 = 0, f3 = 0;
		bool ok0 = SafeReadPtr(reinterpret_cast<const uint8_t*>(a1) + 0x00, &f0);
		bool ok1 = SafeReadPtr(reinterpret_cast<const uint8_t*>(a1) + 0x08, &f1);
		bool ok2 = SafeReadPtr(reinterpret_cast<const uint8_t*>(a1) + 0x10, &f2);
		bool ok3 = SafeReadPtr(reinterpret_cast<const uint8_t*>(a1) + 0x18, &f3);
		LogLine("  *a1: [0]=%p(ok=%d) [8]=%p(ok=%d) [10]=%p(ok=%d) [18]=%p(ok=%d)",
			(void*)f0, ok0, (void*)f1, ok1, (void*)f2, ok2, (void*)f3, ok3);
		if (ok1 && f1 > 0x10000) InspectUnit("a1[+0x08]", (void*)f1);
		if (ok2 && f2 > 0x10000) InspectUnit("a1[+0x10]", (void*)f2);
	}
}

static bool TryGetPortalUnitLevel(void* ptr, uint32_t* outClass, int32_t* outLevel) {
	if (!ptr || reinterpret_cast<uintptr_t>(ptr) < 0x10000) return false;
	uint32_t dwType = 0xFFFFFFFF, dwClass = 0xFFFFFFFF;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(ptr) + 0x00, &dwType)) return false;
	if (!SafeReadU32(reinterpret_cast<const uint8_t*>(ptr) + 0x04, &dwClass)) return false;
	if (dwType != 2) return false; // 2 == UNIT_OBJECT
	if (dwClass != 59 && dwClass != 60) return false; // 59=TownPortal, 60=PortalPermanent
	int32_t lvl = -1;
	if (gBase != 0) {
		auto unitRoom  = reinterpret_cast<UnitRoomFn>(gBase + kRvaUnitRoom);
		auto roomLevel = reinterpret_cast<RoomLevelFn>(gBase + kRvaRoomLevel);
		__try {
			Room* r = unitRoom(reinterpret_cast<Unit*>(ptr));
			if (r) lvl = roomLevel(r);
		} __except (EXCEPTION_EXECUTE_HANDLER) {
			lvl = -999;
		}
	}
	*outClass = dwClass;
	*outLevel = lvl;
	return true;
}

static int32_t HookedOperatePortal(void* a1, void* a2, void* a3, void* a4) {
	LogOperateCall("ServerOperatePortal(fn15)", a1, a2, a3, a4);

	// Locate the portal Unit* whether passed inside D2ObjOperateFnStrc* (a1[+0x08]) or directly in a2/a3
	void* candidates[4] = { nullptr, a2, a3, a1 };
	if (a1 && reinterpret_cast<uintptr_t>(a1) > 0x10000) {
		uintptr_t f1 = 0;
		if (SafeReadPtr(reinterpret_cast<const uint8_t*>(a1) + 0x08, &f1)) {
			candidates[0] = reinterpret_cast<void*>(f1);
		}
	}
	for (void* cand : candidates) {
		uint32_t cls = 0;
		int32_t lvl = -1;
		if (TryGetPortalUnitLevel(cand, &cls, &lvl)) {
			if (cls == 59 && lvl > 0 && !IsTownLevel(lvl)) {
				LogLine("  -> [EXPEDITION] BLOCKED Field->Town Totem portal (classId=59, level=%d)!", lvl);
				return 0;
			}
			LogLine("  -> [EXPEDITION] ALLOWED portal (classId=%u, level=%d, town=%d)", cls, lvl, IsTownLevel(lvl) ? 1 : 0);
			break;
		}
	}
	return gOrigPortal ? gOrigPortal(a1, a2, a3, a4) : 0;
}

static int32_t HookedOperateWP(void* a1, void* a2, void* a3, void* a4) {
	LogOperateCall("OperateWP(fn23)", a1, a2, a3, a4);
	return gOrigWP ? gOrigWP(a1, a2, a3, a4) : 0;
}

static bool SwapTableSlot(uintptr_t* slot, void* replacement, void** outOrig) {
	DWORD oldProt = 0;
	if (!VirtualProtect(slot, sizeof(uintptr_t), PAGE_READWRITE, &oldProt)) {
		return false;
	}
	*outOrig = reinterpret_cast<void*>(*slot);
	*slot = reinterpret_cast<uintptr_t>(replacement);
	VirtualProtect(slot, sizeof(uintptr_t), oldProt, &oldProt);
	return true;
}

static void ScanSectionForTables(const char* secName, uintptr_t start, size_t size, uintptr_t lo, uintptr_t hi) {
	if (!start || size < 75 * 8) return;
	size_t i = 0;
	int found = 0;
	while (i + 70 * 8 < size && found < 30) {
		size_t n = 0, nz = 0;
		while (i + n * 8 < size && n < 120) {
			uintptr_t q = 0;
			if (!SafeReadPtr(reinterpret_cast<const void*>(start + i + n * 8), &q)) break;
			if (q == 0) {
				++n;
			} else if (q >= lo && q < hi) {
				++n;
				++nz;
			} else {
				break;
			}
		}
		if (n >= 70 && nz >= 60) {
			while (n > 0) {
				uintptr_t q = 0;
				SafeReadPtr(reinterpret_cast<const void*>(start + i + (n - 1) * 8), &q);
				if (q == 0) --n; else break;
			}
			if (n >= 70 && n <= 90) {
				uintptr_t q0 = 0, q15 = 0, q23 = 0;
				SafeReadPtr(reinterpret_cast<const void*>(start + i + 0 * 8), &q0);
				SafeReadPtr(reinterpret_cast<const void*>(start + i + 15 * 8), &q15);
				SafeReadPtr(reinterpret_cast<const void*>(start + i + 23 * 8), &q23);
				LogLine("  [%s] table RVA=0x%llx len=%zu nz=%zu fn0=0x%llx fn15=0x%llx fn23=0x%llx",
					secName, (unsigned long long)(start + i - gBase), n, nz,
					q0 ? (unsigned long long)(q0 - gBase) : 0ULL,
					q15 ? (unsigned long long)(q15 - gBase) : 0ULL,
					q23 ? (unsigned long long)(q23 - gBase) : 0ULL);
				++found;
			}
			i += (n > 0 ? n : 1) * 8;
		} else {
			i += 8;
		}
	}
}

static void ScanStride16Tables(const char* secName, uintptr_t start, size_t size, uintptr_t lo, uintptr_t hi) {
	if (!start || size < 70 * 16) return;
	size_t i = 0;
	int found = 0;
	while (i + 70 * 16 < size && found < 15) {
		size_t n = 0, nz = 0;
		while (i + n * 16 < size && n < 200) {
			uintptr_t q0 = 0, q1 = 0;
			if (!SafeReadPtr(reinterpret_cast<const void*>(start + i + n * 16), &q0)) break;
			if (!SafeReadPtr(reinterpret_cast<const void*>(start + i + n * 16 + 8), &q1)) break;
			bool fnOk = (q0 == 0) || (q0 >= lo && q0 < hi);
			bool metaOk = (q1 <= 512) || (q1 == 0xFFFFFFFFULL) || ((q1 & 0xFFFFFFFFULL) <= 512);
			if (fnOk && metaOk) {
				++n;
				if (q0 != 0) ++nz;
			} else {
				break;
			}
		}
		if (n >= 70 && nz >= 40) {
			uintptr_t f13 = 0, s13 = 0, f15 = 0, f23 = 0;
			SafeReadPtr(reinterpret_cast<const void*>(start + i + 0x13 * 16), &f13);
			SafeReadPtr(reinterpret_cast<const void*>(start + i + 0x13 * 16 + 8), &s13);
			SafeReadPtr(reinterpret_cast<const void*>(start + i + 15 * 16), &f15);
			SafeReadPtr(reinterpret_cast<const void*>(start + i + 23 * 16), &f23);
			LogLine("  [%s] stride16 RVA=0x%llx len=%zu nz=%zu [0x13]=0x%llx(sz=%llu) [15]=0x%llx [23]=0x%llx",
				secName, (unsigned long long)(start + i - gBase), n, nz,
				f13 ? (unsigned long long)(f13 - gBase) : 0ULL, (unsigned long long)(s13 & 0xFFFFFFFFULL),
				f15 ? (unsigned long long)(f15 - gBase) : 0ULL,
				f23 ? (unsigned long long)(f23 - gBase) : 0ULL);
			++found;
			i += n * 16;
		} else {
			i += 8;
		}
	}
}

static bool InitPlugin(const D2RL::PluginContext* ctx) {
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	gLogFile = std::fopen("mods/castalia/d2rloader/logs/castalia-expedition.log", "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.2.2 init: D2R base=0x%llx", (unsigned long long)gBase);

	auto* table = reinterpret_cast<uintptr_t*>(gBase + kRvaOperateTable);
	uintptr_t fn13 = 0;
	if (SafeReadPtr(&table[0x13], &fn13) && (fn13 - gBase) == kRvaPkt13) {
		bool ok13 = SwapTableSlot(&table[0x13], reinterpret_cast<void*>(&HookedOperateWP), reinterpret_cast<void**>(&gOrigWP));
		gHooked = ok13;
		LogLine("Hooked 0x238eac0[0x13] (0x571400): ok=%d", ok13 ? 1 : 0);
	}

	auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(gBase);
	auto* nt  = reinterpret_cast<const IMAGE_NT_HEADERS64*>(gBase + dos->e_lfanew);
	auto* sec = IMAGE_FIRST_SECTION(nt);
	const uintptr_t d2gLo = gBase + 0x380000;
	const uintptr_t d2gHi = gBase + 0x680000;
	for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
		char sname[9] = {};
		std::memcpy(sname, sec[i].Name, 8);
		if (std::strcmp(sname, ".rdata") == 0 || std::strcmp(sname, ".data") == 0) {
			ScanStride16Tables(sname, gBase + sec[i].VirtualAddress, sec[i].Misc.VirtualSize, d2gLo, d2gHi);
		}
	}
	return true;
}

static void ShutdownPlugin() {
	if (gHooked && gBase != 0) {
		auto* table = reinterpret_cast<uintptr_t*>(gBase + kRvaOperateTable);
		void* dummy = nullptr;
		if (gOrigPortal) SwapTableSlot(&table[15], reinterpret_cast<void*>(gOrigPortal), &dummy);
		if (gOrigWP)     SwapTableSlot(&table[0x13], reinterpret_cast<void*>(gOrigWP), &dummy);
		gHooked = false;
	}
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
