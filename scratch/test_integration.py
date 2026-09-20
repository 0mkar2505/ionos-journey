import os
import sys
sys.path.insert(0, os.path.abspath("."))
import pygame

# Set headless dummy video driver before pygame init
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame
pygame.init()
screen = pygame.display.set_mode((1280, 720))

from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT
from src.battle_system import (
    MASTER_PLAYER_MOVES,
    RUNE_TO_UNLOCKED_MOVES,
    get_unlocked_move_ids,
    get_equipped_move_ids,
    save_equipped_moves,
    create_player_moves_for_save,
    get_type_effectiveness,
    calculate_attack,
    create_battle_actor_for_player,
    create_battle_actor_for_boss,
    ELEMENT_WRATH,
    ELEMENT_SLOTH,
    ELEMENT_GREED,
    ELEMENT_GLUTTONY,
    ELEMENT_LUST,
    ELEMENT_PRIDE,
    ELEMENT_ENVY,
    ELEMENT_ASTRAL,
)
from src.TrialRoom import make_trial_room, update_trial_room
from src.SaveRoom import load_local_slot, save_local_slot, draw_sanctuary_shrine_menu

print("=== STARTING INTEGRATION TEST ===")

# --- 1. Move Catalog & Progression Test ---
print("\n[Test 1] Starter Moves & Progression")
starter_save = {"bosses_defeated": [], "runes": []}
starter_unlocked = get_unlocked_move_ids(starter_save)
assert "crescent_slash" in starter_unlocked, "Starter move crescent_slash missing"
assert "aegis_guard" in starter_unlocked, "Starter move aegis_guard missing"
assert len(starter_unlocked) == 2, f"Expected 2 starter moves, got {len(starter_unlocked)}"
print("  [PASS] Starter moves verified: Crescent Slash & Aegis Guard.")

# Simulate defeating Sloth (Stage 1)
sloth_save = {
    "bosses_defeated": ["Sloth"],
    "runes": [{"id": "rune_sloth", "name": "Rune of Sloth", "equipped": True}]
}
sloth_unlocked = get_unlocked_move_ids(sloth_save)
assert "frost_lance" in sloth_unlocked, "Sloth counter-move frost_lance missing"
assert "chillbreaker" in sloth_unlocked, "Sloth counter-move chillbreaker missing"
assert len(sloth_unlocked) == 4, f"Expected 4 moves after Sloth, got {len(sloth_unlocked)}"
print("  [PASS] Sloth defeat unlocked 2 counter-moves: Frost Lance & Chillbreaker.")

# Custom 4-Move Equipping Test
custom_equipped = ["frost_lance", "chillbreaker", "crescent_slash", "aegis_guard"]
sloth_save["equipped_moves"] = custom_equipped
equipped_active = get_equipped_move_ids(sloth_save)
assert equipped_active == custom_equipped, f"Equipped moves mismatch: {equipped_active}"
player_moves = create_player_moves_for_save(sloth_save)
assert len(player_moves) == 4, f"Expected 4 active moves, got {len(player_moves)}"
assert [m.id for m in player_moves] == custom_equipped
print("  [PASS] Player 4-move active loadout customization verified.")

# --- 2. Elemental Counter Hierarchy Test ---
print("\n[Test 2] Elemental Hierarchy Counter Cycle Multipliers")
# Wrath > Sloth
assert get_type_effectiveness(ELEMENT_WRATH, ELEMENT_SLOTH) == 2.0, "Wrath vs Sloth must be 2.0x"
# Sloth > Wrath
assert get_type_effectiveness(ELEMENT_SLOTH, ELEMENT_WRATH) == 2.0, "Sloth vs Wrath must be 2.0x"
# Greed > Gluttony
assert get_type_effectiveness(ELEMENT_GREED, ELEMENT_GLUTTONY) == 2.0, "Greed vs Gluttony must be 2.0x"
# Gluttony > Lust
assert get_type_effectiveness(ELEMENT_GLUTTONY, ELEMENT_LUST) == 2.0, "Gluttony vs Lust must be 2.0x"
# Lust > Pride
assert get_type_effectiveness(ELEMENT_LUST, ELEMENT_PRIDE) == 2.0, "Lust vs Pride must be 2.0x"
# Pride > Envy
assert get_type_effectiveness(ELEMENT_PRIDE, ELEMENT_ENVY) == 2.0, "Pride vs Envy must be 2.0x"
# Envy > Greed
assert get_type_effectiveness(ELEMENT_ENVY, ELEMENT_GREED) == 2.0, "Envy vs Greed must be 2.0x"
# Astral > All
for sin in [ELEMENT_SLOTH, ELEMENT_GREED, ELEMENT_GLUTTONY, ELEMENT_LUST, ELEMENT_WRATH, ELEMENT_PRIDE, ELEMENT_ENVY]:
    assert get_type_effectiveness(ELEMENT_ASTRAL, sin) == 2.0, f"Astral vs {sin} must be 2.0x"
print("  [PASS] Full 7-Sin Elemental Counter Cycle verified with 2.0x super-effective bonuses.")

# --- 3. Damage Calculation with Type Multiplier ---
print("\n[Test 3] Damage Calculation with Super-Effective Combat")
player_actor = create_battle_actor_for_player("Iono", 100, 100, sloth_save)
boss_actor = create_battle_actor_for_boss("Sloth", 200, 200)

# Frost lance is Sloth vs Sloth (not effective / resistance)
dmg_same = calculate_attack(player_actor, boss_actor, MASTER_PLAYER_MOVES["frost_lance"])
# Astral Nova is Astral vs Sloth (super effective 2.0x)
dmg_super = calculate_attack(player_actor, boss_actor, MASTER_PLAYER_MOVES["astral_nova"])
assert dmg_super.multiplier == 2.0, f"Expected 2.0x multiplier, got {dmg_super.multiplier}"
assert "super effective" in dmg_super.message.lower()
print(f"  [PASS] Astral Nova vs Sloth triggered: {dmg_super.message} (Damage: {dmg_super.damage})")

# --- 4. Castle Trial Chamber Test ---
print("\n[Test 4] Castle Trial Chamber Parkour & Gateway")
trial_room = make_trial_room(0, starter_save)
assert trial_room["name"] == "TrialRoom"
assert len(trial_room["platforms"]) >= 5, "Trial room must have multiple platforms"
assert not trial_room["keystone_collected"], "Keystone must start uncollected"

# Simulate Mock Player
class MockPlayer(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        self.rect = pygame.Rect(x, y, 32, 48)
        self.vel_x = 0
        self.vel_y = 0
        self.grounded = True
        self.image = pygame.Surface((32, 48))

mock_player = MockPlayer(trial_room["spawn_pos"][0], trial_room["spawn_pos"][1])

# Fall Recovery Check: Drop player into abyss
mock_player.rect.y = SCREEN_HEIGHT + 50
clock = pygame.time.Clock()
res = update_trial_room(trial_room, 16, mock_player, [], screen, pygame.font.SysFont(None, 16), clock, 1)
assert mock_player.rect.topleft == trial_room["spawn_pos"], "Fall recovery should reset player to spawn dais"
print("  [PASS] Abyss fall safely triggered recovery to entrance dais without crash.")

# Keystone Retrieval Check
mock_player.rect.center = trial_room["keystone_rect"].center
res = update_trial_room(trial_room, 16, mock_player, [], screen, pygame.font.SysFont(None, 16), clock, 1)
assert trial_room["keystone_collected"] == True, "Keystone should be collected when touched"
print("  [PASS] Runic Keystone collected successfully.")

# Door / Gate Interaction Check
trial_room["entry_cooldown_ms"] = 0  # Cooldown finished
mock_player.rect.center = trial_room["boss_gate"].center
e_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e)
res = update_trial_room(trial_room, 16, mock_player, [e_event], screen, pygame.font.SysFont(None, 16), clock, 1)
assert res == ("enter_boss", None), f"Expected enter_boss transition, got {res}"
print("  [PASS] Boss Gate opened and triggered transition to Boss Room.")

# --- 5. Sanctuary Shrine Rendering Test ---
print("\n[Test 5] Sanctuary Shrine 1280x720 Rendering")
mock_room = {
    "_npc_menu_active": True,
    "_npc_menu_tab": 0,
    "_npc_pane": 0,
    "_npc_slot_idx": 0,
    "_npc_catalog_idx": 0,
    "_npc_rune_idx": 0,
}
# Render Tab 0
draw_sanctuary_shrine_menu(screen, mock_room, save_slot=1)
# Render Tab 1
mock_room["_npc_menu_tab"] = 1
draw_sanctuary_shrine_menu(screen, mock_room, save_slot=1)
# Render Tab 2
mock_room["_npc_menu_tab"] = 2
draw_sanctuary_shrine_menu(screen, mock_room, save_slot=1)
# Render Tab 3
mock_room["_npc_menu_tab"] = 3
draw_sanctuary_shrine_menu(screen, mock_room, save_slot=1)
print("  [PASS] All 4 Sanctuary Shrine tabs rendered without exception on 1280x720.")

print("\n=== ALL TESTS PASSED SUCCESSFULLY! ===")
