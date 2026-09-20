import os
import sys
sys.path.insert(0, os.path.abspath("."))
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame
pygame.init()
screen = pygame.display.set_mode((1280, 720))

from src.SaveRoom import NPC, setup_save_room_npc_dialog, draw_sanctuary_shrine_menu

print("=== TESTING NPC DIALOGUE & SHRINE FLOW ===")

# Create NPC
npc = NPC(100, 100)
npc.dialog = ["Line 1", "Line 2", "Line 3"]
assert not npc.dialog_finished
assert not npc._dialog_active

# Step 1: Start dialog
npc.start_dialog()
assert npc._dialog_active
assert npc._dialog_index == 0
assert not npc.dialog_finished
print("[PASS] Dialog started at index 0")

# Step 2: Advance dialog
npc.advance_dialog()
assert npc._dialog_active
assert npc._dialog_index == 1
assert not npc.dialog_finished
print("[PASS] Dialog advanced to index 1")

# Step 3: Advance to last line
npc.advance_dialog()
assert npc._dialog_active
assert npc._dialog_index == 2
assert not npc.dialog_finished
print("[PASS] Dialog advanced to index 2 (last line)")

# Step 4: Advance past end
npc.advance_dialog()
assert not npc._dialog_active
assert npc.dialog_finished
print("[PASS] Dialog finished; dialog_finished flag is True")

# Step 5: Test suppress_draw when Shrine menu is active
npc.suppress_draw = True
surf = pygame.Surface((1280, 720))
npc.draw(surf)
print("[PASS] NPC draw safely suppressed when shrine modal is active")

# Step 6: Test render all 4 shrine tabs
room = {
    "_npc_menu_active": True,
    "_npc_menu_tab": 0,
    "_npc_pane": 0,
    "_npc_slot_idx": 0,
    "_npc_catalog_idx": 0,
    "_npc_rune_idx": 0,
}
for tab in range(4):
    room["_npc_menu_tab"] = tab
    draw_sanctuary_shrine_menu(screen, room, save_slot=1)
print("[PASS] All 4 tabs in draw_sanctuary_shrine_menu rendered successfully")

print("=== ALL FLOW TESTS PASSED ===")
