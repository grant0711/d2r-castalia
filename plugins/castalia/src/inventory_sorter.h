#pragma once

#include "sort_item_table.h"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace CastaliaSort {

inline constexpr int kInvVisibleWidth  = 10; // Visible Inventory cols 0..9 (col 10 is hidden Castalia Core)
inline constexpr int kInvVisibleHeight = 4;
inline constexpr int kCubeWidth        = 3;
inline constexpr int kCubeHeight       = 4;
inline constexpr size_t kCategoryCount = 10;

enum class SortContainer : uint8_t {
    Inventory = 0,
    Cube      = 1,
};

enum class SortDirection : uint8_t {
    LeftFirst  = 0,
    RightFirst = 1,
};

struct SortConfig {
    SortDirection direction = SortDirection::LeftFirst;
    std::array<SortCategory, kCategoryCount> order = {
        SortCategory::Cube,
        SortCategory::SummoningStone,
        SortCategory::TomesKeys,
        SortCategory::HpPots,
        SortCategory::MpPots,
        SortCategory::OtherPots,
        SortCategory::Runes,
        SortCategory::Gems,
        SortCategory::Jewelry,
        SortCategory::Equipment,
    };
};

struct SortInputItem {
    uint64_t      handle    = 0;
    uint32_t      code      = 0;
    SortContainer container = SortContainer::Inventory;
    int           x         = 0;
    int           y         = 0;
    uint8_t       quality   = 0; // higher = rarer (Unique > Set > Rare > Crafted > Magic > Normal)
    uint32_t      itemLevel = 0;
};

struct SortPlacement {
    uint64_t      handle    = 0;
    SortContainer container = SortContainer::Inventory;
    int           x         = 0;
    int           y         = 0;
    bool          changed   = false; // true iff (container, x, y) differs from input
};

struct SortPlan {
    bool                       success = false;
    bool                       usedFallbackPack = false;
    std::vector<SortPlacement> placements; // all sortable items (filter .changed for minimal moves)
    std::string                error;
};

// O(log N) binary search into kSortItemTable. Unknown codes default to 1x1 Equipment.
SortItemMeta LookupItemMeta(uint32_t code) noexcept;

// Parse simple key=value config (direction=left|right, order=cube,summoning_stone,...).
// Missing or unrecognized keys gracefully fall back to defaults.
SortConfig ParseSortConfig(const std::string& iniText);

// Compute a validated, zero-loss sort plan across Inventory (10x4, cols 0..9) + Cube (3x4 spillover).
// - Items in Inventory col >= 10 or with SortCategory::PinnedCore (cc1..cc4) are never touched.
// - If allowCubeSpillover is false (e.g. player does not own a Horadric Cube), all items stay in Inventory.
// - The Horadric Cube ('box') is never placed inside SortContainer::Cube.
SortPlan ComputeSortPlan(const std::vector<SortInputItem>& items,
                         const SortConfig& cfg,
                         bool allowCubeSpillover);

// Standalone dry-run validator (also called internally by ComputeSortPlan).
bool ValidateSortPlan(const std::vector<SortInputItem>& sortableItems,
                      const std::vector<SortPlacement>& placements,
                      bool allowCubeSpillover,
                      std::string* outError = nullptr);

} // namespace CastaliaSort
