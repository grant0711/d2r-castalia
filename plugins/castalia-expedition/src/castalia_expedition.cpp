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

// Verified D2R 3.4.95032 live RVAs
static constexpr uintptr_t kRvaOperateTable   = 0x1d2a840;
static constexpr uintptr_t kRvaOperatePortal  = 0x4b3780;  // table[15]
static constexpr uintptr_t kRvaOperateWP      = 0x4ad5a0;  // table[23]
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

static int32_t HookedOperatePortal(void* a1, void* a2, void* a3, void* a4) {
	LogOperateCall("OperatePortal(fn15)", a1, a2, a3, a4);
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

static bool InitPlugin(const D2RL::PluginContext* ctx) {
	gCtx = ctx;
	gBase = ctx->exeBase ? static_cast<uintptr_t>(ctx->exeBase) : reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

	gLogFile = std::fopen("mods/castalia/d2rloader/logs/castalia-expedition.log", "w");
	if (!gLogFile) {
		gLogFile = std::fopen("castalia-expedition.log", "w");
	}
	LogLine("castalia-expedition v0.1.1 init: D2R base=0x%llx", (unsigned long long)gBase);

	// 1. Verify .text is decrypted by checking kUnitRoom (0x34b440) first 4 bytes (expected 40 53 48 83)
	uint32_t unitRoomSig = 0;
	SafeReadU32(reinterpret_cast<const void*>(gBase + kRvaUnitRoom), &unitRoomSig);
	LogLine("kUnitRoom (0x34b440) bytes=0x%08x (expected 0x83485340)", unitRoomSig);

	// 2. Parse PE sections from live gBase and scan .rdata for D2Game OperateFn/InitFn tables
	auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(gBase);
	auto* nt  = reinterpret_cast<const IMAGE_NT_HEADERS64*>(gBase + dos->e_lfanew);
	auto* sec = IMAGE_FIRST_SECTION(nt);
	uintptr_t rdataStart = 0, rdataSize = 0;
	uintptr_t textStart = 0, textEnd = 0;
	for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
		char sname[9] = {};
		std::memcpy(sname, sec[i].Name, 8);
		if (std::strcmp(sname, ".text") == 0) {
			textStart = gBase + sec[i].VirtualAddress;
			textEnd   = textStart + sec[i].Misc.VirtualSize;
		} else if (std::strcmp(sname, ".rdata") == 0) {
			rdataStart = gBase + sec[i].VirtualAddress;
			rdataSize  = sec[i].Misc.VirtualSize;
		}
	}
	LogLine("Live PE: .text=0x%llx..0x%llx, .rdata=0x%llx (sz=0x%llx)",
		(unsigned long long)(textStart - gBase), (unsigned long long)(textEnd - gBase),
		(unsigned long long)(rdataStart - gBase), (unsigned long long)rdataSize);

	// Scan .rdata around 0x1d28000..0x1d2e000 for adjacent object tables (len >= 40)
	const uintptr_t d2gLo = gBase + 0x3d0000;
	const uintptr_t d2gHi = gBase + 0x600000;
	if (rdataStart && rdataSize > 0x80000) {
		size_t startOff = (0x1d28000 > (rdataStart - gBase)) ? (0x1d28000 - (rdataStart - gBase)) : 0;
		size_t endOff   = (0x1d2e000 > (rdataStart - gBase)) ? (0x1d2e000 - (rdataStart - gBase)) : 0;
		if (endOff > rdataSize) endOff = rdataSize;
		size_t i = startOff;
		while (i + 40 * 8 < endOff) {
			size_t n = 0, nz = 0;
			while (i + n * 8 < endOff && n < 220) {
				uintptr_t q = *reinterpret_cast<const uintptr_t*>(rdataStart + i + n * 8);
				if (q == 0) {
					++n;
				} else if (q >= d2gLo && q < d2gHi) {
					++n;
					++nz;
				} else {
					break;
				}
			}
			if (n >= 40 && nz >= 35) {
				while (n > 0 && *reinterpret_cast<const uintptr_t*>(rdataStart + i + (n - 1) * 8) == 0) --n;
				uintptr_t q0  = *reinterpret_cast<const uintptr_t*>(rdataStart + i + 0 * 8);
				uintptr_t q15 = (n > 15) ? *reinterpret_cast<const uintptr_t*>(rdataStart + i + 15 * 8) : 0;
				uintptr_t q23 = (n > 23) ? *reinterpret_cast<const uintptr_t*>(rdataStart + i + 23 * 8) : 0;
				LogLine("  Nearby table RVA=0x%llx len=%zu nz=%zu fn0=0x%llx fn15=0x%llx fn23=0x%llx",
					(unsigned long long)(rdataStart + i - gBase), n, nz,
					q0 ? (unsigned long long)(q0 - gBase) : 0ULL,
					q15 ? (unsigned long long)(q15 - gBase) : 0ULL,
					q23 ? (unsigned long long)(q23 - gBase) : 0ULL);
				i += (n > 0 ? n : 1) * 8;
			} else {
				i += 8;
			}
		}
	}

	// Hook live table 0x1d2a840[15] & [23] (diagnostic passthrough)
	auto* table = reinterpret_cast<uintptr_t*>(gBase + kRvaOperateTable);
	uintptr_t fn15 = 0, fn23 = 0;
	if (SafeReadPtr(&table[15], &fn15) && SafeReadPtr(&table[23], &fn23) &&
		(fn15 - gBase) == kRvaOperatePortal && (fn23 - gBase) == kRvaOperateWP) {
		bool ok15 = SwapTableSlot(&table[15], reinterpret_cast<void*>(&HookedOperatePortal), reinterpret_cast<void**>(&gOrigPortal));
		bool ok23 = SwapTableSlot(&table[23], reinterpret_cast<void*>(&HookedOperateWP), reinterpret_cast<void**>(&gOrigWP));
		gHooked = ok15 && ok23;
		LogLine("Hook installed on 0x1d2a840: fn15=%d fn23=%d", ok15 ? 1 : 0, ok23 ? 1 : 0);
	}
	return true;
}

static void ShutdownPlugin() {
	if (gHooked && gBase != 0) {
		auto* table = reinterpret_cast<uintptr_t*>(gBase + kRvaOperateTable);
		void* dummy = nullptr;
		if (gOrigPortal) SwapTableSlot(&table[15], reinterpret_cast<void*>(gOrigPortal), &dummy);
		if (gOrigWP)     SwapTableSlot(&table[23], reinterpret_cast<void*>(gOrigWP), &dummy);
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
