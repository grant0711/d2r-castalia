// Castalia Auto-Host & In-Game Host/Join Guide Plugin (D2RLoader PluginSDK ABI 4, MIT)
// - Reads mods/castalia/d2rloader/config/castalia_launch_intent.json written by Castalia Launcher.
// - On D2RLoader 1.3.2+ (WidgetService setters): auto-fills D2RLoaderMultiplayerPanel fields.
// - On D2RLoader 1.3.1-beta: opens a clean in-game Castalia Host/Join Guide panel right inside
//   fullscreen D2R when Multiplayer opens so players never have to alt-tab to see instructions.

#include "castalia_modules.h"
#include <D2RLPlugin/api.h>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace {

struct LaunchIntent {
	bool        loaded           = false;
	std::string mode;            // "host" | "join"
	std::string gameName;
	std::string description;
	std::string password;
	int         difficulty       = 0; // 0=Normal, 1=Nightmare, 2=Hell
	bool        unlisted         = true;
	bool        lanOnly          = false;
	int         maxPlayers       = 5;
	bool        levelDiffEnabled = false;
	std::string gameId;
	int         gamePort         = 4000;
};

static const D2RL::PluginContext*   gCtx       = nullptr;
static const D2RL::WidgetService*   gWidgets   = nullptr;
static const D2RL::ThreadService*   gThreads   = nullptr;
static const D2RL::PanelService*    gPanels    = nullptr;
static const D2RL::ResourceService* gResources = nullptr;

static D2RL::Panels::RegistrationHandle    gGuidePanel      = D2RL::Panels::InvalidHandle;
static D2RL::Resources::RegistrationHandle gGuideResource   = D2RL::Resources::InvalidHandle;
static std::string                         gGuideJson;
static D2RL::Panels::RegistrationHandle    gBlockerPanel    = D2RL::Panels::InvalidHandle;
static D2RL::Resources::RegistrationHandle gBlockerResource = D2RL::Resources::InvalidHandle;
static std::string                         gBlockerJson;

static LaunchIntent      gIntent {};
static std::atomic<bool> gRunning        { false };
static std::atomic<bool> gApplied        { false };
static std::atomic<bool> gGuideShown     { false };
static std::atomic<bool> gBlockerShown   { false };
static std::atomic<bool> gMenuBtnLogged  { false };
static std::thread       gWatcher;

static auto EscapeJson(const std::string& s) -> std::string {
	std::string out;
	out.reserve(s.size() + 8);
	for (char c : s) {
		if (c == '"' || c == '\\') out.push_back('\\');
		else if (c == '\n') { out += "\\n"; continue; }
		else if (c == '\r') continue;
		out.push_back(c);
	}
	return out;
}

static auto ExtractJsonString(const std::string& json, const char* key) -> std::string {
	const std::string needle = std::string("\"") + key + "\"";
	auto pos = json.find(needle);
	if (pos == std::string::npos) return {};
	pos = json.find(':', pos + needle.size());
	if (pos == std::string::npos) return {};
	pos = json.find('"', pos + 1);
	if (pos == std::string::npos) return {};
	++pos;
	std::string out;
	while (pos < json.size() && json[pos] != '"') {
		if (json[pos] == '\\' && pos + 1 < json.size()) ++pos;
		out.push_back(json[pos++]);
	}
	return out;
}

static auto ExtractJsonInt(const std::string& json, const char* key, int fallback) -> int {
	const std::string needle = std::string("\"") + key + "\"";
	auto pos = json.find(needle);
	if (pos == std::string::npos) return fallback;
	pos = json.find(':', pos + needle.size());
	if (pos == std::string::npos) return fallback;
	++pos;
	while (pos < json.size() && (json[pos] == ' ' || json[pos] == '\t')) ++pos;
	try { return std::stoi(json.substr(pos)); } catch (...) { return fallback; }
}

static auto ExtractJsonBool(const std::string& json, const char* key, bool fallback) -> bool {
	const std::string needle = std::string("\"") + key + "\"";
	auto pos = json.find(needle);
	if (pos == std::string::npos) return fallback;
	pos = json.find(':', pos + needle.size());
	if (pos == std::string::npos) return fallback;
	++pos;
	while (pos < json.size() && (json[pos] == ' ' || json[pos] == '\t')) ++pos;
	if (json.compare(pos, 4, "true") == 0) return true;
	if (json.compare(pos, 5, "false") == 0) return false;
	return fallback;
}

static auto LoadLaunchIntent() -> LaunchIntent {
	LaunchIntent intent {};
	const char* candidates[] = {
		"mods/castalia/d2rloader/config/castalia_launch_intent.json",
		"d2rloader/config/castalia_launch_intent.json",
	};
	std::string raw;
	for (const char* path : candidates) {
		std::ifstream f(path);
		if (f.is_open()) {
			std::ostringstream ss;
			ss << f.rdbuf();
			raw = ss.str();
			break;
		}
	}
	if (raw.empty()) return intent;

	intent.loaded           = true;
	intent.mode             = ExtractJsonString(raw, "mode");
	intent.gameName         = ExtractJsonString(raw, "game_name");
	intent.description      = ExtractJsonString(raw, "description");
	intent.password         = ExtractJsonString(raw, "password");
	intent.difficulty       = ExtractJsonInt(raw, "difficulty", 0);
	intent.unlisted         = ExtractJsonBool(raw, "unlisted", true);
	intent.lanOnly          = ExtractJsonBool(raw, "lan_only", false);
	intent.maxPlayers       = ExtractJsonInt(raw, "max_players", 5);
	intent.levelDiffEnabled = ExtractJsonBool(raw, "level_diff_enabled", false);
	intent.gameId           = ExtractJsonString(raw, "game_id");
	intent.gamePort         = ExtractJsonInt(raw, "game_port", 4000);
	return intent;
}

static auto DifficultyName(int d) -> const char* {
	if (d == 1) return "Nightmare";
	if (d == 2) return "Hell";
	return "Normal";
}

static auto BuildGuidePanelJson(const LaunchIntent& intent) -> std::string {
	std::string heading;
	std::string body;
	if (intent.mode == "host") {
		heading = "CASTALIA HOST GUIDE";
		body =
			"1. Uncheck 'LAN Only' AND uncheck 'Unlisted'\n"
			"2. Click Game Name -> Ctrl+V:  " + intent.gameName + "\n"
			"3. Difficulty: " + std::string(DifficultyName(intent.difficulty)) +
			"   |   Max Players: " + std::to_string(intent.maxPlayers) + "\n"
			"4. Leave Password & Level Diff blank -> Create Game";
	} else {
		heading = "CASTALIA JOIN GUIDE";
		const std::string addr = intent.gameId.empty() ? "(check Launcher)" : intent.gameId;
		const std::string portNote = (intent.gamePort > 0 && intent.gamePort != 4000)
			? ("   (Port " + std::to_string(intent.gamePort) + " auto-configured!)\n")
			: "\n";
		body =
			"1. Click 'Browse Games' at the top\n"
			"2. Click 'Direct Join' on the lower left\n"
			"3. Paste Host Address (Ctrl+V):\n"
			"   " + addr + portNote +
			"4. Click Join Game";
	}

	std::ostringstream ss;
	ss << R"json({
	"type": "Panel", "name": "castalia/HostGuidePanel",
	"fields": {
		"anchor": { "x": 1.0, "y": 0.5 },
		"priority": 999999
	},
	"children": [
		{
			"type": "ImageWidget", "name": "Frame",
			"fields": {
				"rect": { "x": -1160, "y": -260 },
				"filename": "Panel\\Modals\\Modal_No_Title_BG"
			},
			"children": [
				{
					"type": "TextBoxWidget", "name": "Heading",
					"fields": {
						"rect": { "x": 65, "y": 42, "width": 920, "height": 54 },
						"text": ")json" << EscapeJson(heading) << R"json(",
						"style": "$StyleSettingsTitle"
					}
				},
				{
					"type": "ButtonWidget", "name": "CloseBtn",
					"fields": {
						"rect": { "x": 1030, "y": 28 },
						"filename": "PANEL\\closebtn_4x",
						"hoveredFrame": 3,
						"onClickMessage": "PanelManager:ClosePanel:castalia/HostGuidePanel"
					}
				},
				{
					"type": "TextBoxWidget", "name": "Steps",
					"fields": {
						"rect": { "x": 65, "y": 110, "width": 1020, "height": 340 },
						"text": ")json" << EscapeJson(body) << R"json(",
						"style": "$StyleModalDialogDescription"
					}
				}
			]
		}
	]
})json";
	return ss.str();
}

static auto BuildCoopPlayBlockerJson() -> std::string {
	// Pixel-exact overlay over MainMenuPanel's QuickPlayButton (fitToParent=true, anchor x=0.5,
	// onlinePlayButtonPosition x=-624, y=1865 when D2RLoader's TCP/Multiplayer button is beside it).
	// Intercepts accidental muscle-memory clicks on Play and opens D2RLoaderMultiplayerPanel instead.
	return R"json({
	"type": "Panel", "name": "castalia/CoopPlayBlocker",
	"fields": {
		"fitToParent": true,
		"priority": 999998
	},
	"children": [
		{
			"type": "ButtonWidget", "name": "CoopRedirectButton",
			"fields": {
				"anchor": { "x": 0.5 },
				"rect": { "x": -624, "y": 1865 },
				"filename": "FrontEnd\\HD\\Final\\FrontEnd_ButtonLarge",
				"textString": "CO-OP ONLY",
				"onClickMessage": "PanelManager:OpenPanel:D2RLoaderMultiplayerPanel",
				"text/style": "$StyleFEButtonText",
				"pointSize": "$ExtraLargeFontSize",
				"textColor": "$FontColorGray",
				"hoveredFrame": 2,
				"disabledFrame": 2,
				"sound": "cursor_launch_game_hd"
			}
		}
	]
})json";
}

static auto FindFirstWidget(const D2RL::PluginContext* ctx, D2RL::Widgets::WidgetHandle panel, const std::vector<const char*>& names, const char** matchedName) noexcept -> D2RL::Widgets::WidgetHandle {
	for (const char* name : names) {
		D2RL::Widgets::WidgetHandle h = D2RL::Widgets::InvalidHandle;
		if (gWidgets->findWidget(ctx, panel, name, &h) == D2RL::Widgets::Result::Success && h != D2RL::Widgets::InvalidHandle) {
			if (matchedName) *matchedName = name;
			return h;
		}
	}
	return D2RL::Widgets::InvalidHandle;
}

static void TrySetInput(const D2RL::PluginContext* ctx, D2RL::Widgets::WidgetHandle panel, const char* label, const std::vector<const char*>& names, const std::string& val) noexcept {
	if (val.empty() || !D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceSetInputTextFieldEnd)) return;
	const char* hit = nullptr;
	const auto h = FindFirstWidget(ctx, panel, names, &hit);
	if (h != D2RL::Widgets::InvalidHandle) {
		const auto r = gWidgets->setInputText(ctx, h, val.c_str());
		D2RL::LogInfoF(ctx, "[castalia-autohost] SetInput %s (%s)='%s' -> %u", label, hit, val.c_str(), static_cast<unsigned>(r));
	}
}

static void TrySetToggle(const D2RL::PluginContext* ctx, D2RL::Widgets::WidgetHandle panel, const char* label, const std::vector<const char*>& names, bool state) noexcept {
	if (!D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceSetToggleStateFieldEnd)) return;
	const char* hit = nullptr;
	const auto h = FindFirstWidget(ctx, panel, names, &hit);
	if (h != D2RL::Widgets::InvalidHandle) {
		const auto r = gWidgets->setToggleState(ctx, h, state);
		D2RL::LogInfoF(ctx, "[castalia-autohost] SetToggle %s (%s)=%d -> %u", label, hit, state ? 1 : 0, static_cast<unsigned>(r));
	}
}

static void TrySetDropdown(const D2RL::PluginContext* ctx, D2RL::Widgets::WidgetHandle panel, const char* label, const std::vector<const char*>& names, uint32_t idx) noexcept {
	if (!D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceSetDropdownSelectionFieldEnd)) return;
	const char* hit = nullptr;
	const auto h = FindFirstWidget(ctx, panel, names, &hit);
	if (h != D2RL::Widgets::InvalidHandle) {
		const auto r = gWidgets->setDropdownSelection(ctx, h, idx);
		D2RL::LogInfoF(ctx, "[castalia-autohost] SetDropdown %s (%s)=%u -> %u", label, hit, idx, static_cast<unsigned>(r));
	}
}

static void EnforceMainMenuModeButtons(const D2RL::PluginContext* ctx, bool mpVisible) noexcept {
	if (ctx == nullptr || gWidgets == nullptr || !gIntent.loaded) return;
	const bool isCoop = (gIntent.mode == "host" || gIntent.mode == "join");
	const bool isSolo = (gIntent.mode == "solo");
	if (!isCoop && !isSolo) return;

	D2RL::Widgets::WidgetHandle mainMenu = D2RL::Widgets::InvalidHandle;
	bool mainMenuOpen = false;
	if (gWidgets->findPanel(ctx, "MainMenuPanel", &mainMenu) == D2RL::Widgets::Result::Success &&
		mainMenu != D2RL::Widgets::InvalidHandle) {
		mainMenuOpen = true;
		if (D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceGetWidgetStateFieldEnd)) {
			D2RL::Widgets::State st {};
			if (gWidgets->getWidgetState(ctx, mainMenu, &st) == D2RL::Widgets::Result::Success) {
				mainMenuOpen = st.visible;
			}
		}
	}

	if (isCoop) {
		if (gPanels != nullptr && gBlockerPanel != D2RL::Panels::InvalidHandle) {
			const bool wantBlocker = mainMenuOpen && !mpVisible;
			if (wantBlocker && !gBlockerShown.load()) {
				const auto r = gPanels->openPanel(ctx, gBlockerPanel);
				if (r == D2RL::Panels::Result::Success) gBlockerShown.store(true);
				if (!gMenuBtnLogged.exchange(true)) {
					D2RL::Widgets::WidgetHandle playBtn = D2RL::Widgets::InvalidHandle;
					D2RL::Widgets::Rect pr {};
					if (gWidgets->findWidget(ctx, mainMenu, "QuickPlayButton", &playBtn) == D2RL::Widgets::Result::Success &&
						playBtn != D2RL::Widgets::InvalidHandle) {
						gWidgets->getWidgetRect(ctx, playBtn, &pr);
					}
					D2RL::LogInfoF(ctx, "[castalia-autohost] MainMenuPanel mode='%s': opened CoopPlayBlocker -> %u (QuickPlayButton rect=%d,%d %dx%d)",
						gIntent.mode.c_str(), static_cast<unsigned>(r), pr.x, pr.y, pr.width, pr.height);
				}
			} else if (!wantBlocker && gBlockerShown.load()) {
				gPanels->closePanel(ctx, gBlockerPanel);
				gBlockerShown.store(false);
			}
		}
		return;
	}

	if (!mainMenuOpen) return;

	// Solo mode: hide & disable D2RLoader's Multiplayer button ("TCP")
	const char* hit = nullptr;
	auto mpBtn = FindFirstWidget(ctx, mainMenu, { "TCP", "SecondaryContextButton", "MultiplayerButton" }, &hit);
	if (mpBtn == D2RL::Widgets::InvalidHandle) {
		D2RL::Widgets::WidgetHandle playBtn = D2RL::Widgets::InvalidHandle;
		if (gWidgets->findWidget(ctx, mainMenu, "QuickPlayButton", &playBtn) == D2RL::Widgets::Result::Success &&
			playBtn != D2RL::Widgets::InvalidHandle) {
			mpBtn = FindFirstWidget(ctx, playBtn, { "TCP" }, &hit);
		}
	}
	if (mpBtn == D2RL::Widgets::InvalidHandle) return;

	const auto rEn  = gWidgets->setWidgetEnabled(ctx, mpBtn, false);
	const auto rVis = gWidgets->setWidgetVisible(ctx, mpBtn, false);
	if (!gMenuBtnLogged.exchange(true)) {
		D2RL::LogInfoF(ctx, "[castalia-autohost] MainMenuPanel mode='solo': hid '%s' (enabled->%u, visible->%u)",
			hit ? hit : "?", static_cast<unsigned>(rEn), static_cast<unsigned>(rVis));
	}
}

static void ApplyIntentOnUiThread(const D2RL::PluginContext* ctx, void*) noexcept {
	if (ctx == nullptr || gWidgets == nullptr || !gIntent.loaded) return;

	D2RL::Widgets::WidgetHandle mpPanel = D2RL::Widgets::InvalidHandle;
	bool mpVisible = false;
	if ((gIntent.mode == "host" || gIntent.mode == "join") &&
		gWidgets->findPanel(ctx, "D2RLoaderMultiplayerPanel", &mpPanel) == D2RL::Widgets::Result::Success &&
		mpPanel != D2RL::Widgets::InvalidHandle) {
		mpVisible = true;
		if (D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceGetWidgetStateFieldEnd)) {
			D2RL::Widgets::State st {};
			if (gWidgets->getWidgetState(ctx, mpPanel, &st) == D2RL::Widgets::Result::Success) {
				mpVisible = st.visible;
			}
		}
	}

	// Enforce Solo vs Co-Op button visibility/interception on Character Select / MainMenuPanel
	EnforceMainMenuModeButtons(ctx, mpVisible);

	if (gIntent.mode != "host" && gIntent.mode != "join") return;

	// Auto-close the guide panel as soon as Multiplayer closes or player enters game
	if (!mpVisible) {
		if (gGuideShown.load() && gPanels != nullptr && gGuidePanel != D2RL::Panels::InvalidHandle) {
			gPanels->closePanel(ctx, gGuidePanel);
			gGuideShown.store(false);
		}
		return;
	}

	if (gApplied.load()) return;

	const bool canAutoFill = D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceSetInputTextFieldEnd);
	D2RL::LogInfoF(ctx, "[castalia-autohost] D2RLoaderMultiplayerPanel open! mode='%s' canAutoFill=%d serviceSize=%u",
		gIntent.mode.c_str(), canAutoFill ? 1 : 0, gWidgets->serviceSize);

	if (canAutoFill) {
		if (gIntent.mode == "host") {
			TrySetToggle(ctx, mpPanel, "LanOnly", { "LanOnly", "LanOnlyToggle", "LanOnlyCheckbox", "LocalOnly" }, gIntent.lanOnly);
			TrySetToggle(ctx, mpPanel, "Unlisted", { "Unlisted", "UnlistedToggle", "UnlistedCheckbox", "UnlistedGame" }, gIntent.unlisted);
			TrySetInput(ctx, mpPanel, "GameName", { "GameName", "GameNameInput", "GameNameTextBox" }, gIntent.gameName);
			TrySetInput(ctx, mpPanel, "Description", { "GameDescription", "Description", "DescriptionInput" }, gIntent.description);
			TrySetInput(ctx, mpPanel, "Password", { "GamePassword", "Password", "PasswordInput" }, gIntent.password);
			TrySetInput(ctx, mpPanel, "MaxPlayers", { "MaxPlayers", "MaxPlayersInput", "PlayerCount" }, std::to_string(gIntent.maxPlayers));
			TrySetDropdown(ctx, mpPanel, "Difficulty", { "Difficulty", "DifficultyDropdown", "HostDifficulty" }, static_cast<uint32_t>(gIntent.difficulty < 0 ? 0 : gIntent.difficulty));
			TrySetToggle(ctx, mpPanel, "LevelDiff", { "LevelDifference", "LevelDiffToggle", "MaxLevelDiff" }, gIntent.levelDiffEnabled);
		} else if (gIntent.mode == "join") {
			TrySetInput(ctx, mpPanel, "GameId", { "GameId", "GameIdInput", "DirectJoinInput", "JoinGameId" }, gIntent.gameId);
		}
	} else if (gPanels != nullptr && gGuidePanel != D2RL::Panels::InvalidHandle) {
		const auto r = gPanels->openPanel(ctx, gGuidePanel);
		if (r == D2RL::Panels::Result::Success) gGuideShown.store(true);
		D2RL::LogInfoF(ctx, "[castalia-autohost] Opened in-game Host/Join Guide panel -> %u", static_cast<unsigned>(r));
	}

	gApplied.store(true);
}

static auto CmdToggleGuide(D2R::Game::Client*, const D2RL::ConsoleCommandContext* cmd, void*) noexcept -> D2RL::ConsoleCommandResult {
	if (cmd == nullptr || cmd->plugin == nullptr || gPanels == nullptr || gGuidePanel == D2RL::Panels::InvalidHandle) {
		return D2RL::ConsoleCommandResult::Failed;
	}
	return gPanels->togglePanel(cmd->plugin, gGuidePanel) == D2RL::Panels::Result::Success
		? D2RL::ConsoleCommandResult::Handled
		: D2RL::ConsoleCommandResult::Failed;
}

static void WatcherLoop() {
	while (gRunning.load()) {
		std::this_thread::sleep_for(std::chrono::milliseconds(400));
		if (gRunning.load() && gCtx != nullptr && gThreads != nullptr && gIntent.loaded) {
			gThreads->runOnUiThread(gCtx, ApplyIntentOnUiThread, nullptr);
		}
	}
}

} // namespace

namespace castalia {

bool AutoHost_Load(const D2RL::PluginContext* context) noexcept {
	if (context == nullptr) return false;
	gCtx = context;

	if (context->QueryService(&gWidgets) != D2RL::ServiceQueryResult::Success ||
		!D2RL::HasWidgetServiceField(gWidgets, D2RL::WidgetServiceRequiredSize)) {
		context->LogError("[castalia-autohost] WidgetService unavailable.");
		return false;
	}
	if (context->QueryService(&gThreads) != D2RL::ServiceQueryResult::Success ||
		!D2RL::HasThreadServiceField(gThreads, D2RL::ThreadServiceRequiredSize)) {
		context->LogError("[castalia-autohost] ThreadService unavailable.");
		return false;
	}

	gIntent = LoadLaunchIntent();
	if (!gIntent.loaded) {
		context->LogInfo("[castalia-autohost] Loaded (no castalia_launch_intent.json present).");
		return true;
	}

	// Register in-game Host/Join Guide panel for Co-Op launches (host/join)
	if ((gIntent.mode == "host" || gIntent.mode == "join") &&
		context->QueryService(&gResources) == D2RL::ServiceQueryResult::Success &&
		D2RL::HasResourceServiceField(gResources, D2RL::ResourceServiceRequiredSize) &&
		context->QueryService(&gPanels) == D2RL::ServiceQueryResult::Success &&
		D2RL::HasPanelServiceField(gPanels, D2RL::PanelServiceRequiredSize)) {
		gGuideJson = BuildGuidePanelJson(gIntent);
		const D2RL::Resources::ResourceRegistration res {
			.structSize = D2RL::Resources::ResourceRegistrationSize,
			.path       = "data/global/ui/layouts/castalia/HostGuidePanelhd.json",
			.bytes      = gGuideJson.data(),
			.byteCount  = gGuideJson.size(),
		};
		const auto resResult = gResources->registerResource(context, &res, &gGuideResource);
		if (resResult == D2RL::Resources::Result::Success) {
			const D2RL::Panels::PanelRegistration reg {
				.structSize = D2RL::Panels::PanelRegistrationSize,
				.flags      = D2RL::Panels::PanelFlags::CloseOnEscape,
				.localId    = "HostGuidePanel",
			};
			const auto panelResult = gPanels->registerPanel(context, &reg, &gGuidePanel);
			if (panelResult == D2RL::Panels::Result::Success) {
				context->RegisterConsoleCommand("castalia_guide", CmdToggleGuide, "Toggle the in-game Castalia Host/Join Guide panel.");
				context->LogInfo("[castalia-autohost] Registered in-game HostGuidePanel.");
			} else {
				D2RL::LogInfoF(context, "[castalia-autohost] ERROR: registerPanel failed -> %u", static_cast<unsigned>(panelResult));
			}
		} else {
			D2RL::LogInfoF(context, "[castalia-autohost] ERROR: registerResource failed -> %u", static_cast<unsigned>(resResult));
		}

		// Register Co-Op Play-button blocker overlay (intercepts accidental clicks on QuickPlayButton -> opens Multiplayer)
		gBlockerJson = BuildCoopPlayBlockerJson();
		const D2RL::Resources::ResourceRegistration bRes {
			.structSize = D2RL::Resources::ResourceRegistrationSize,
			.path       = "data/global/ui/layouts/castalia/CoopPlayBlockerhd.json",
			.bytes      = gBlockerJson.data(),
			.byteCount  = gBlockerJson.size(),
		};
		if (gResources->registerResource(context, &bRes, &gBlockerResource) == D2RL::Resources::Result::Success) {
			const D2RL::Panels::PanelRegistration bReg {
				.structSize = D2RL::Panels::PanelRegistrationSize,
				.flags      = D2RL::Panels::PanelFlags::None,
				.localId    = "CoopPlayBlocker",
			};
			if (gPanels->registerPanel(context, &bReg, &gBlockerPanel) == D2RL::Panels::Result::Success) {
				context->LogInfo("[castalia-autohost] Registered CoopPlayBlocker overlay.");
			}
		}
	}

	D2RL::LogInfoF(context, "[castalia-autohost] Loaded launch intent: mode=%s game='%s' diff=%d max=%d",
		gIntent.mode.c_str(), gIntent.gameName.c_str(), gIntent.difficulty, gIntent.maxPlayers);
	gApplied.store(false);
	gBlockerShown.store(false);
	gMenuBtnLogged.store(false);
	gRunning.store(true);
	gWatcher = std::thread(WatcherLoop);
	return true;
}

void AutoHost_Unload() noexcept {
	gRunning.store(false);
	if (gWatcher.joinable()) gWatcher.join();
	gCtx       = nullptr;
	gWidgets   = nullptr;
	gThreads   = nullptr;
	gPanels    = nullptr;
	gResources = nullptr;
	gGuidePanel      = D2RL::Panels::InvalidHandle;
	gGuideResource   = D2RL::Resources::InvalidHandle;
	gBlockerPanel    = D2RL::Panels::InvalidHandle;
	gBlockerResource = D2RL::Resources::InvalidHandle;
}

} // namespace castalia
