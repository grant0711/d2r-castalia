#include "inventory_sorter.h"

#include <algorithm>
#include <cctype>
#include <sstream>

namespace CastaliaSort {

namespace {

constexpr uint32_t kBoxCode = 0x20786F62u; // "box "

std::string TrimLower(const std::string& s) {
    size_t start = 0;
    while (start < s.size() && std::isspace(static_cast<unsigned char>(s[start]))) ++start;
    size_t end = s.size();
    while (end > start && std::isspace(static_cast<unsigned char>(s[end - 1]))) --end;
    std::string out;
    out.reserve(end - start);
    for (size_t i = start; i < end; ++i) {
        out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(s[i]))));
    }
    return out;
}

bool ParseCategoryName(const std::string& token, SortCategory* out) {
    if (token == "cube") { *out = SortCategory::Cube; return true; }
    if (token == "summoning_stone" || token == "stone") { *out = SortCategory::SummoningStone; return true; }
    if (token == "tomes_keys" || token == "tomes" || token == "keys") { *out = SortCategory::TomesKeys; return true; }
    if (token == "hp_pots" || token == "healing") { *out = SortCategory::HpPots; return true; }
    if (token == "mp_pots" || token == "mana") { *out = SortCategory::MpPots; return true; }
    if (token == "other_pots" || token == "elixirs") { *out = SortCategory::OtherPots; return true; }
    if (token == "runes") { *out = SortCategory::Runes; return true; }
    if (token == "gems") { *out = SortCategory::Gems; return true; }
    if (token == "jewelry" || token == "jewels") { *out = SortCategory::Jewelry; return true; }
    if (token == "equipment" || token == "gear") { *out = SortCategory::Equipment; return true; }
    return false;
}

struct Grid {
    int width  = 0;
    int height = 0;
    std::vector<uint8_t> occ;

    Grid(int w, int h) : width(w), height(h), occ(static_cast<size_t>(w * h), 0) {}

    bool CanPlace(int x, int y, int w, int h) const noexcept {
        if (x < 0 || y < 0 || w <= 0 || h <= 0) return false;
        if (x + w > width || y + h > height) return false;
        for (int dy = 0; dy < h; ++dy) {
            for (int dx = 0; dx < w; ++dx) {
                if (occ[static_cast<size_t>((y + dy) * width + (x + dx))] != 0) return false;
            }
        }
        return true;
    }

    void Mark(int x, int y, int w, int h) noexcept {
        for (int dy = 0; dy < h; ++dy) {
            for (int dx = 0; dx < w; ++dx) {
                occ[static_cast<size_t>((y + dy) * width + (x + dx))] = 1;
            }
        }
    }

    bool FindSlot(int w, int h, SortDirection dir, int* outX, int* outY) const noexcept {
        if (dir == SortDirection::LeftFirst) {
            for (int x = 0; x <= width - w; ++x) {
                for (int y = 0; y <= height - h; ++y) {
                    if (CanPlace(x, y, w, h)) {
                        *outX = x;
                        *outY = y;
                        return true;
                    }
                }
            }
        } else {
            for (int x = width - w; x >= 0; --x) {
                for (int y = 0; y <= height - h; ++y) {
                    if (CanPlace(x, y, w, h)) {
                        *outX = x;
                        *outY = y;
                        return true;
                    }
                }
            }
        }
        return false;
    }
};

struct EnrichedItem {
    SortInputItem input;
    SortItemMeta  meta;
    int           catRank = 0;
};

bool TryPack(const std::vector<EnrichedItem>& ordered,
             SortDirection dir,
             bool allowCubeSpillover,
             std::vector<SortPlacement>* outPlacements) {
    Grid invGrid(kInvVisibleWidth, kInvVisibleHeight);
    Grid cubeGrid(kCubeWidth, kCubeHeight);

    outPlacements->clear();
    outPlacements->reserve(ordered.size());

    for (const auto& item : ordered) {
        const int w = item.meta.width;
        const int h = item.meta.height;
        int dstX = 0, dstY = 0;
        SortContainer dstCont = SortContainer::Inventory;

        if (invGrid.FindSlot(w, h, dir, &dstX, &dstY)) {
            invGrid.Mark(dstX, dstY, w, h);
            dstCont = SortContainer::Inventory;
        } else if (allowCubeSpillover && item.input.code != kBoxCode &&
                   cubeGrid.FindSlot(w, h, dir, &dstX, &dstY)) {
            cubeGrid.Mark(dstX, dstY, w, h);
            dstCont = SortContainer::Cube;
        } else {
            return false;
        }

        const bool changed = (dstCont != item.input.container) ||
                             (dstX != item.input.x) ||
                             (dstY != item.input.y);
        outPlacements->push_back(SortPlacement{
            item.input.handle,
            dstCont,
            dstX,
            dstY,
            changed,
        });
    }
    return true;
}

} // namespace

SortItemMeta LookupItemMeta(uint32_t code) noexcept {
    const SortItemMeta* begin = kSortItemTable;
    const SortItemMeta* end   = kSortItemTable + kSortItemTableCount;
    const SortItemMeta* it = std::lower_bound(
        begin, end, code,
        [](const SortItemMeta& entry, uint32_t target) { return entry.code < target; });
    if (it != end && it->code == code) {
        return *it;
    }
    return SortItemMeta{ code, 1u, 1u, SortCategory::Equipment, 999u };
}

SortConfig ParseSortConfig(const std::string& iniText) {
    SortConfig cfg;
    std::istringstream iss(iniText);
    std::string line;
    while (std::getline(iss, line)) {
        const auto hashPos = line.find('#');
        if (hashPos != std::string::npos) line.resize(hashPos);
        const auto semiPos = line.find(';');
        if (semiPos != std::string::npos) line.resize(semiPos);
        const auto eqPos = line.find('=');
        if (eqPos == std::string::npos) continue;

        const std::string key = TrimLower(line.substr(0, eqPos));
        const std::string val = TrimLower(line.substr(eqPos + 1));

        if (key == "direction") {
            if (val == "right" || val == "right_first") {
                cfg.direction = SortDirection::RightFirst;
            } else if (val == "left" || val == "left_first") {
                cfg.direction = SortDirection::LeftFirst;
            }
        } else if (key == "order") {
            std::vector<SortCategory> parsed;
            std::array<bool, kCategoryCount> seen{};
            std::istringstream vss(val);
            std::string tok;
            while (std::getline(vss, tok, ',')) {
                SortCategory c{};
                if (ParseCategoryName(TrimLower(tok), &c)) {
                    const auto idx = static_cast<size_t>(c);
                    if (idx < kCategoryCount && !seen[idx]) {
                        seen[idx] = true;
                        parsed.push_back(c);
                    }
                }
            }
            // Append any omitted categories in default order so all 10 are always present
            const SortConfig defaults;
            for (SortCategory c : defaults.order) {
                const auto idx = static_cast<size_t>(c);
                if (!seen[idx]) {
                    seen[idx] = true;
                    parsed.push_back(c);
                }
            }
            for (size_t i = 0; i < kCategoryCount; ++i) {
                cfg.order[i] = parsed[i];
            }
        }
    }
    return cfg;
}

bool ValidateSortPlan(const std::vector<SortInputItem>& sortableItems,
                      const std::vector<SortPlacement>& placements,
                      bool allowCubeSpillover,
                      std::string* outError) {
    if (placements.size() != sortableItems.size()) {
        if (outError) *outError = "placement count mismatch";
        return false;
    }

    Grid invGrid(kInvVisibleWidth, kInvVisibleHeight);
    Grid cubeGrid(kCubeWidth, kCubeHeight);

    for (const auto& p : placements) {
        auto it = std::find_if(sortableItems.begin(), sortableItems.end(),
                               [&](const SortInputItem& s) { return s.handle == p.handle; });
        if (it == sortableItems.end()) {
            if (outError) *outError = "unknown item handle in plan";
            return false;
        }
        const SortItemMeta meta = LookupItemMeta(it->code);
        if (p.container == SortContainer::Cube) {
            if (!allowCubeSpillover) {
                if (outError) *outError = "cube spillover used when disallowed";
                return false;
            }
            if (it->code == kBoxCode) {
                if (outError) *outError = "horadric cube placed inside cube";
                return false;
            }
            if (!cubeGrid.CanPlace(p.x, p.y, meta.width, meta.height)) {
                if (outError) *outError = "cube overlap or out-of-bounds";
                return false;
            }
            cubeGrid.Mark(p.x, p.y, meta.width, meta.height);
        } else {
            if (!invGrid.CanPlace(p.x, p.y, meta.width, meta.height)) {
                if (outError) *outError = "inventory overlap or out-of-bounds";
                return false;
            }
            invGrid.Mark(p.x, p.y, meta.width, meta.height);
        }
    }
    return true;
}

SortPlan ComputeSortPlan(const std::vector<SortInputItem>& items,
                         const SortConfig& cfg,
                         bool allowCubeSpillover) {
    SortPlan plan;

    std::array<int, kCategoryCount> catRankMap{};
    for (size_t i = 0; i < kCategoryCount; ++i) {
        catRankMap[static_cast<size_t>(cfg.order[i])] = static_cast<int>(i);
    }

    std::vector<SortInputItem> sortable;
    std::vector<EnrichedItem> enriched;
    sortable.reserve(items.size());
    enriched.reserve(items.size());

    for (const auto& it : items) {
        // Hard-pin hidden Column 10 (Castalia Core cc1..cc4) — never move or inspect
        if (it.container == SortContainer::Inventory && it.x >= kInvVisibleWidth) {
            continue;
        }
        const SortItemMeta meta = LookupItemMeta(it.code);
        if (meta.category == SortCategory::PinnedCore) {
            continue;
        }
        sortable.push_back(it);
        const int rank = catRankMap[static_cast<size_t>(meta.category)];
        enriched.push_back(EnrichedItem{ it, meta, rank });
    }

    // Deterministic comparator within user's chosen category order
    auto userOrderCmp = [](const EnrichedItem& a, const EnrichedItem& b) {
        if (a.catRank != b.catRank) return a.catRank < b.catRank;
        if (a.meta.category == SortCategory::Equipment) {
            const int areaA = a.meta.width * a.meta.height;
            const int areaB = b.meta.width * b.meta.height;
            if (areaA != areaB) return areaA > areaB;
            if (a.meta.height != b.meta.height) return a.meta.height > b.meta.height;
            if (a.meta.width != b.meta.width) return a.meta.width > b.meta.width;
            if (a.input.quality != b.input.quality) return a.input.quality > b.input.quality;
            if (a.input.itemLevel != b.input.itemLevel) return a.input.itemLevel > b.input.itemLevel;
        } else {
            if (a.meta.subRank != b.meta.subRank) return a.meta.subRank < b.meta.subRank;
            if (a.meta.height != b.meta.height) return a.meta.height > b.meta.height;
            if (a.meta.width != b.meta.width) return a.meta.width > b.meta.width;
            if (a.input.quality != b.input.quality) return a.input.quality > b.input.quality;
        }
        if (a.input.code != b.input.code) return a.input.code < b.input.code;
        return a.input.handle < b.input.handle;
    };

    std::sort(enriched.begin(), enriched.end(), userOrderCmp);

    // Pass 2 (Largest-First Tetris Fallback):
    // Keeps user's preferred side intact! Items whose category is earlier than Equipment (Cube, Stone, Tomes, etc.)
    // pack on the primary side (`dir`), large Equipment packs from the OPPOSITE side (`!dir`) so big gear sits
    // cleanly at the far edge without pushing Potions away from the Cube, and 1x1 items fill in exact user order
    // from the primary side (`dir`) right next to the Cube.
    auto tryTetrisFallback = [&](bool allowCube, std::vector<SortPlacement>* out) -> bool {
        Grid invGrid(kInvVisibleWidth, kInvVisibleHeight);
        Grid cubeGrid(kCubeWidth, kCubeHeight);
        const SortDirection oppDir = (cfg.direction == SortDirection::LeftFirst)
                                         ? SortDirection::RightFirst
                                         : SortDirection::LeftFirst;
        const int equipRank = catRankMap[static_cast<size_t>(SortCategory::Equipment)];

        // Partition into:
        //  1) Anchor multi-cell items before Equipment (e.g. Cube, Summoning Stone, Tomes) -> primary side (dir)
        //  2) Multi-cell items at/after Equipment (e.g. 2x4, 2x3, 2x2 gear) -> opposite side (oppDir), largest-first
        //  3) All 1x1 items -> primary side (dir) in exact user category + tier order
        std::vector<EnrichedItem> anchorMulti, farMulti, singles;
        for (const auto& item : enriched) {
            const int area = item.meta.width * item.meta.height;
            if (area <= 1) {
                singles.push_back(item);
            } else if (item.input.code == kBoxCode || item.catRank < equipRank) {
                anchorMulti.push_back(item);
            } else {
                farMulti.push_back(item);
            }
        }
        auto largestFirstCmp = [&](const EnrichedItem& a, const EnrichedItem& b) {
            const int areaA = a.meta.width * a.meta.height;
            const int areaB = b.meta.width * b.meta.height;
            if (areaA != areaB) return areaA > areaB;
            if (a.meta.height != b.meta.height) return a.meta.height > b.meta.height;
            return userOrderCmp(a, b);
        };
        std::sort(farMulti.begin(), farMulti.end(), largestFirstCmp);

        out->clear();
        out->reserve(enriched.size());
        auto placeGroup = [&](const std::vector<EnrichedItem>& grp, SortDirection d) -> bool {
            for (const auto& item : grp) {
                const int w = item.meta.width;
                const int h = item.meta.height;
                int dstX = 0, dstY = 0;
                SortContainer dstCont = SortContainer::Inventory;
                if (invGrid.FindSlot(w, h, d, &dstX, &dstY)) {
                    invGrid.Mark(dstX, dstY, w, h);
                    dstCont = SortContainer::Inventory;
                } else if (allowCube && item.input.code != kBoxCode &&
                           cubeGrid.FindSlot(w, h, d, &dstX, &dstY)) {
                    cubeGrid.Mark(dstX, dstY, w, h);
                    dstCont = SortContainer::Cube;
                } else {
                    return false;
                }
                const bool changed = (dstCont != item.input.container) ||
                                     (dstX != item.input.x) ||
                                     (dstY != item.input.y);
                out->push_back(SortPlacement{ item.input.handle, dstCont, dstX, dstY, changed });
            }
            return true;
        };

        return placeGroup(anchorMulti, cfg.direction) &&
               placeGroup(farMulti, oppDir) &&
               placeGroup(singles, cfg.direction);
    };

    std::vector<SortPlacement> candidate;
    // Pass 1: Strict user order, Inventory ONLY
    bool packed = TryPack(enriched, cfg.direction, false, &candidate);

    // Pass 2: Opposite-edge Tetris fallback, Inventory ONLY
    if (!packed) {
        packed = tryTetrisFallback(false, &candidate);
        if (packed) plan.usedFallbackPack = true;
    }

    // Pass 3 & 4: Cube spillover (only when allowCubeSpillover is explicitly enabled)
    if (!packed && allowCubeSpillover) {
        packed = TryPack(enriched, cfg.direction, true, &candidate);
        if (!packed) {
            packed = tryTetrisFallback(true, &candidate);
            if (packed) plan.usedFallbackPack = true;
        }
    }

    if (!packed) {
        plan.success = false;
        plan.error = "unable to pack all items into inventory + cube";
        return plan;
    }

    if (!ValidateSortPlan(sortable, candidate, allowCubeSpillover, &plan.error)) {
        plan.success = false;
        return plan;
    }

    plan.success = true;
    plan.placements = std::move(candidate);
    return plan;
}

} // namespace CastaliaSort
