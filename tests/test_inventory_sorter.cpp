#include "../plugins/castalia/src/inventory_sorter.h"

#include <cassert>
#include <cstdio>
#include <vector>

using namespace CastaliaSort;

static constexpr uint32_t Code(const char* s) {
    uint8_t b0 = s[0] ? static_cast<uint8_t>(s[0]) : ' ';
    uint8_t b1 = (s[0] && s[1]) ? static_cast<uint8_t>(s[1]) : ' ';
    uint8_t b2 = (s[0] && s[1] && s[2]) ? static_cast<uint8_t>(s[2]) : ' ';
    uint8_t b3 = (s[0] && s[1] && s[2] && s[3]) ? static_cast<uint8_t>(s[3]) : ' ';
    return static_cast<uint32_t>(b0) | (static_cast<uint32_t>(b1) << 8) |
           (static_cast<uint32_t>(b2) << 16) | (static_cast<uint32_t>(b3) << 24);
}

static void TestMetadata() {
    auto box = LookupItemMeta(Code("box"));
    assert(box.width == 2 && box.height == 2 && box.category == SortCategory::Cube);

    auto est = LookupItemMeta(Code("est"));
    assert(est.width == 1 && est.height == 2 && est.category == SortCategory::SummoningStone);

    auto cc1 = LookupItemMeta(Code("cc1"));
    assert(cc1.category == SortCategory::PinnedCore);

    auto hp1 = LookupItemMeta(Code("hp1"));
    auto hp5 = LookupItemMeta(Code("hp5"));
    assert(hp1.category == SortCategory::HpPots && hp5.category == SortCategory::HpPots);
    assert(hp1.subRank < hp5.subRank);

    auto r01 = LookupItemMeta(Code("r01"));
    auto r33 = LookupItemMeta(Code("r33"));
    assert(r01.category == SortCategory::Runes && r33.category == SortCategory::Runes);
    assert(r01.subRank == 1 && r33.subRank == 33);

    auto gcr = LookupItemMeta(Code("gcr")); // Chipped Ruby
    auto gpr = LookupItemMeta(Code("gpr")); // Perfect Ruby
    auto gcv = LookupItemMeta(Code("gcv")); // Chipped Amethyst
    assert(gcr.category == SortCategory::Gems && gpr.category == SortCategory::Gems);
    assert(gcv.subRank < gcr.subRank && gcr.subRank < gpr.subRank);
}

static void TestConfigParsing() {
    auto cfg = ParseSortConfig(
        "# User config\n"
        "direction = right\n"
        "order = runes, gems, cube\n"
    );
    assert(cfg.direction == SortDirection::RightFirst);
    assert(cfg.order[0] == SortCategory::Runes);
    assert(cfg.order[1] == SortCategory::Gems);
    assert(cfg.order[2] == SortCategory::Cube);
    // Remaining 7 categories auto-appended without duplicates
    for (size_t i = 0; i < kCategoryCount; ++i) {
        for (size_t j = i + 1; j < kCategoryCount; ++j) {
            assert(cfg.order[i] != cfg.order[j]);
        }
    }
}

static void TestCol10ProtectionAndOrder() {
    SortConfig cfg; // Default LeftFirst: cube, stone, tomes, hp, mp, other, runes, gems, jewelry, equip
    std::vector<SortInputItem> items = {
        { 1, Code("cc1"), SortContainer::Inventory, 10, 0, 7, 1 }, // Hidden Castalia Core -> MUST BE IGNORED
        { 2, Code("r10"), SortContainer::Inventory,  0, 0, 2, 1 },
        { 3, Code("r01"), SortContainer::Inventory,  5, 2, 2, 1 },
        { 4, Code("box"), SortContainer::Inventory,  8, 2, 2, 1 },
        { 5, Code("est"), SortContainer::Inventory,  4, 0, 7, 1 },
        { 6, Code("hp5"), SortContainer::Inventory,  9, 3, 2, 1 },
        { 7, Code("hp1"), SortContainer::Inventory,  7, 1, 2, 1 },
    };

    auto plan = ComputeSortPlan(items, cfg, true);
    assert(plan.success);
    assert(plan.placements.size() == 6); // cc1 excluded!

    // Cube (2x2) at (0,0), Summoning Stone (1x2) at (0,2), hp1 at (1,2), hp5 at (1,3), r01 at (2,0), r10 at (2,1)
    for (const auto& p : plan.placements) {
        assert(p.handle != 1); // cc1 never touched
        assert(p.container == SortContainer::Inventory);
        if (p.handle == 4) { assert(p.x == 0 && p.y == 0); } // box
        if (p.handle == 5) { assert(p.x == 0 && p.y == 2); } // est
        if (p.handle == 7) { assert(p.x == 1 && p.y == 2); } // hp1
        if (p.handle == 6) { assert(p.x == 1 && p.y == 3); } // hp5
        if (p.handle == 3) { assert(p.x == 2 && p.y == 0); } // r01
        if (p.handle == 2) { assert(p.x == 2 && p.y == 1); } // r10
    }

    // Idempotence: applying the plan and sorting again should produce 0 changed moves
    std::vector<SortInputItem> after;
    for (const auto& it : items) {
        SortInputItem copy = it;
        for (const auto& p : plan.placements) {
            if (p.handle == it.handle) {
                copy.container = p.container;
                copy.x = p.x;
                copy.y = p.y;
            }
        }
        after.push_back(copy);
    }
    auto plan2 = ComputeSortPlan(after, cfg, true);
    assert(plan2.success);
    for (const auto& p : plan2.placements) {
        assert(!p.changed);
    }
}

static void TestRightFirstAndCubeSpillover() {
    SortConfig cfg;
    cfg.direction = SortDirection::RightFirst;

    std::vector<SortInputItem> items;
    uint64_t h = 1;
    // Horadric Cube (2x2 = 4 cells)
    items.push_back({ h++, Code("box"), SortContainer::Inventory, 0, 0, 2, 1 });
    // 44 runes (1x1 each): 36 fit in remaining Inventory cells, 8 MUST spill into Cube (3x4 = 12 cells)!
    for (int i = 0; i < 44; ++i) {
        const char* rc = (i % 2 == 0) ? "r01" : "r02";
        SortContainer srcC = (i < 36) ? SortContainer::Inventory : SortContainer::Cube;
        items.push_back({ h++, Code(rc), srcC, 0, 0, 2, 1 });
    }

    auto plan = ComputeSortPlan(items, cfg, true);
    assert(plan.success);
    assert(plan.placements.size() == 45);

    int invCount = 0, cubeCount = 0;
    for (const auto& p : plan.placements) {
        if (p.handle == 1) {
            // Horadric Cube MUST be in Inventory, top-right at (8, 0)
            assert(p.container == SortContainer::Inventory && p.x == 8 && p.y == 0);
        }
        if (p.container == SortContainer::Inventory) ++invCount;
        else ++cubeCount;
    }
    assert(invCount == 37); // 1 Cube (4 cells) + 36 Runes (36 cells) = 40/40 cells full!
    assert(cubeCount == 8); // Remaining 8 Runes cleanly spilled into Cube!
}

static void TestTetrisFallbackPacking() {
    // 4x 2x4 polearms (32 cells) + 1x 2x2 cube (4 cells) + 4x 1x1 pots (4 cells) = 40/40 cells!
    // Putting pots first in user order would fragment the 10x4 grid; Pass 2 fallback MUST pack all 40 cells cleanly.
    SortConfig cfg = ParseSortConfig("direction=left\norder=hp_pots,cube,equipment\n");
    std::vector<SortInputItem> items;
    uint64_t h = 1;
    for (int i = 0; i < 4; ++i) items.push_back({ h++, Code("hp5"), SortContainer::Inventory, 0, 0, 2, 1 });
    items.push_back({ h++, Code("box"), SortContainer::Inventory, 0, 0, 2, 1 });
    for (int i = 0; i < 4; ++i) items.push_back({ h++, Code("hal"), SortContainer::Inventory, 0, 0, 6, 50 }); // 2x4 Halberd

    auto plan = ComputeSortPlan(items, cfg, false);
    assert(plan.success);
    assert(plan.placements.size() == 9);
    // Verify opposite-edge Tetris packing: Cube at (0,0), 4x pots right under Cube in cols 0..1, 4x Halberds on the RIGHT (cols 2..9)!
    for (const auto& p : plan.placements) {
        if (p.handle == 5) { // box
            assert(p.x == 0 && p.y == 0);
        } else if (p.handle >= 1 && p.handle <= 4) { // hp5 pots
            assert(p.x <= 1); // packed right next to/under the Cube on the left!
        } else { // 2x4 Halberds
            assert(p.x >= 2); // packed cleanly on the right opposite the Cube!
        }
    }

    // Regression test: 1x1 items + 2x2 Circlet that physically fit in Inventory MUST NOT spill into Cube!
    // 1x box (4) + 31x hp5 (31) + 1x ci0 Circlet (4) = 39/40 cells -> 0 items in Cube!
    SortConfig defCfg;
    std::vector<SortInputItem> circletTest;
    h = 1;
    circletTest.push_back({ h++, Code("box"), SortContainer::Inventory, 0, 0, 2, 1 });
    for (int i = 0; i < 31; ++i) {
        circletTest.push_back({ h++, Code("hp5"), SortContainer::Inventory, 0, 0, 2, 1 });
    }
    circletTest.push_back({ h++, Code("ci0"), SortContainer::Inventory, 8, 2, 6, 80 });
    auto cplan = ComputeSortPlan(circletTest, defCfg, true);
    assert(cplan.success);
    for (const auto& p : cplan.placements) {
        assert(p.container == SortContainer::Inventory); // Zero Cube spillover!
    }
}

int main() {
    TestMetadata();
    TestConfigParsing();
    TestCol10ProtectionAndOrder();
    TestRightFirstAndCubeSpillover();
    TestTetrisFallbackPacking();
    std::printf("All inventory_sorter C++ unit tests PASSED!\n");
    return 0;
}
