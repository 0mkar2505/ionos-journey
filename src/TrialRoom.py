"""
Castle Trial Chamber Module for Iono's Journey.

Provides parkour and obstacle puzzle chambers that the player must traverse
before reaching each Sin Boss fight:
- Platforming challenges tailored to each Sin trial.
- Runic Keystone retrieval to unlock the Boss Chamber Gateway.
- Hazard / fall recovery (smooth checkpoint respawn without harsh game overs).
- Smooth camera and 1280x720 framing.
"""

import os
import math
import random
import pygame
from .settings import ASSETS_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FONT_PATH, play_sfx
from .Combat import BOSS_ORDER
from .battle_system import TYPE_COLORS

TRIAL_METADATA = {
    "Sloth": {
        "title": "TRIAL OF SLOTH: THE FROZEN CHASM",
        "subtitle": "Traverse the sub-zero spires and awaken the Keystone.",
        "element": "SLOTH",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),    # Entrance dais (x:30..300, y:580)
            pygame.Rect(340, 520, 130, 24),   # Step 1 (rise 60px, gap 40px)
            pygame.Rect(510, 460, 130, 24),   # Step 2 (rise 60px, gap 40px)
            pygame.Rect(680, 395, 160, 24),   # Apex / Keystone dais (rise 65px, gap 40px)
            pygame.Rect(880, 460, 130, 24),   # Step 3 (drop 65px, gap 40px)
            pygame.Rect(1050, 520, 200, 32),  # Boss Gate dais (drop 60px, gap 40px)
        ],
        "keystone_pos": (760, 345),
    },
    "Greed": {
        "title": "TRIAL OF GREED: GILDED SPAN",
        "subtitle": "Cross the treacherous hoard to claim the Key of Gold.",
        "element": "GREED",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 520, 130, 24),
            pygame.Rect(510, 455, 130, 24),
            pygame.Rect(680, 395, 160, 24),
            pygame.Rect(880, 455, 130, 24),
            pygame.Rect(1050, 520, 200, 32),
        ],
        "keystone_pos": (760, 345),
    },
    "Gluttony": {
        "title": "TRIAL OF GLUTTONY: CORROSIVE VAULT",
        "subtitle": "Leap across rotting stone pillars above the acidic mist.",
        "element": "GLUTTONY",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 520, 130, 24),
            pygame.Rect(510, 460, 130, 24),
            pygame.Rect(680, 400, 160, 24),
            pygame.Rect(880, 460, 130, 24),
            pygame.Rect(1050, 520, 200, 32),
        ],
        "keystone_pos": (760, 350),
    },
    "Lust": {
        "title": "TRIAL OF LUST: TERRACE OF DESIRE",
        "subtitle": "Navigate the lofty chandeliers and illusory terraces.",
        "element": "LUST",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 515, 130, 24),
            pygame.Rect(510, 450, 130, 24),
            pygame.Rect(680, 390, 160, 24),
            pygame.Rect(880, 450, 130, 24),
            pygame.Rect(1050, 515, 200, 32),
        ],
        "keystone_pos": (760, 340),
    },
    "Wrath": {
        "title": "TRIAL OF WRATH: INFERNAL SPIRES",
        "subtitle": "Ascend through blistering embers to conquer blind rage.",
        "element": "WRATH",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 520, 130, 24),
            pygame.Rect(510, 460, 130, 24),
            pygame.Rect(680, 395, 160, 24),
            pygame.Rect(880, 460, 130, 24),
            pygame.Rect(1050, 520, 200, 32),
        ],
        "keystone_pos": (760, 345),
    },
    "Pride": {
        "title": "TRIAL OF PRIDE: SOVEREIGN BUTTRESSES",
        "subtitle": "Only those who transcend hubris may pass through the arch.",
        "element": "PRIDE",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 515, 130, 24),
            pygame.Rect(510, 450, 130, 24),
            pygame.Rect(680, 390, 160, 24),
            pygame.Rect(880, 450, 130, 24),
            pygame.Rect(1050, 515, 200, 32),
        ],
        "keystone_pos": (760, 340),
    },
    "Envy": {
        "title": "TRIAL OF ENVY: SHADOW APEX",
        "subtitle": "Confront the elusive reflection atop the darkened sanctuary.",
        "element": "ENVY",
        "platforms": [
            pygame.Rect(30, 580, 270, 32),
            pygame.Rect(340, 520, 130, 24),
            pygame.Rect(510, 460, 130, 24),
            pygame.Rect(680, 395, 160, 24),
            pygame.Rect(880, 460, 130, 24),
            pygame.Rect(1050, 520, 200, 32),
        ],
        "keystone_pos": (760, 345),
    },
}

_TRIAL_BG_CACHE = None

def get_trial_background(screen_size=(1280, 720)):
    global _TRIAL_BG_CACHE
    if _TRIAL_BG_CACHE is not None:
        return _TRIAL_BG_CACHE

    bg_path = os.path.join(ASSETS_PATH, "Backgrounds", "trialroom_bg.png")
    if os.path.exists(bg_path):
        try:
            img = pygame.image.load(bg_path).convert()
            _TRIAL_BG_CACHE = pygame.transform.scale(img, screen_size)
            return _TRIAL_BG_CACHE
        except Exception:
            pass

    # Fallback procedural atmospheric background
    surf = pygame.Surface(screen_size)
    surf.fill((14, 16, 26))
    _TRIAL_BG_CACHE = surf
    return _TRIAL_BG_CACHE


def make_trial_room(boss_index: int, saved_state=None):
    """Creates a complete Castle Trial Chamber room layout for the given boss index."""
    boss_name = BOSS_ORDER[max(0, min(boss_index, len(BOSS_ORDER) - 1))]
    meta = TRIAL_METADATA.get(boss_name, TRIAL_METADATA["Sloth"])

    platforms = [p.copy() for p in meta["platforms"]]

    # Boundary walls (left and right)
    walls = list(platforms)
    walls.append(pygame.Rect(-32, 0, 32, SCREEN_HEIGHT))
    walls.append(pygame.Rect(SCREEN_WIDTH, 0, 32, SCREEN_HEIGHT))

    # Spawn position: Placed safely away from the return door on the entrance dais!
    first_plat = platforms[0]
    spawn_pos = (first_plat.x + 160, first_plat.y - 48)  # x=190, y=532

    # Return door (far left of dais, back to Save Room)
    return_door_rect = pygame.Rect(first_plat.x + 10, first_plat.y - 70, 44, 70)  # x=40..84

    # Boss gate (on the last dais, right side)
    last_plat = platforms[-1]
    boss_gate_rect = pygame.Rect(last_plat.right - 80, last_plat.y - 84, 60, 84)

    # Keystone interactive object
    kx, ky = meta["keystone_pos"]
    keystone_rect = pygame.Rect(kx - 16, ky - 16, 32, 32)

    return {
        "name": "TrialRoom",
        "boss_index": boss_index,
        "boss_name": boss_name,
        "title": meta["title"],
        "subtitle": meta["subtitle"],
        "element": meta["element"],
        "map_width_px": SCREEN_WIDTH,
        "map_height_px": SCREEN_HEIGHT,
        "platforms": platforms,
        "collisions": walls,
        "walls": walls,
        "spawn_pos": spawn_pos,
        "return_door": return_door_rect,
        "boss_gate": boss_gate_rect,
        "keystone_rect": keystone_rect,
        "keystone_collected": False,
        "floating_texts": [],
        "screen_shake": 0,
        "tick": 0,
        "entry_cooldown_ms": 800,  # Prevent accidental instant re-trigger of return door on room entry
    }


def update_trial_room(room, dt_ms, player, events, screen, font, clock, save_slot):
    """Updates TrialRoom physics, parkour checks, keystone collection, and door transitions."""
    room["tick"] = room.get("tick", 0) + 1
    tick = room["tick"]

    # Decrement entry cooldown
    room["entry_cooldown_ms"] = max(0, room.get("entry_cooldown_ms", 0) - dt_ms)

    # 1. Fall Recovery / Abyss Check
    if player.rect.top > SCREEN_HEIGHT - 20:
        sp_x, sp_y = room["spawn_pos"]
        player.rect.topleft = (sp_x, sp_y)
        player.vel_x = 0
        player.vel_y = 0
        player.grounded = True
        room["screen_shake"] = 6
        room["entry_cooldown_ms"] = 600
        play_sfx("Jumping.mp3", 0.4)
        _add_trial_floating_text(room, "- RETRY PLATFORMS -", sp_x + 16, sp_y - 20, (120, 220, 255))

    # 2. Keystone Collection Check
    k_rect = room["keystone_rect"]
    if not room["keystone_collected"]:
        # Check collision with player
        if player.rect.colliderect(k_rect.inflate(20, 20)):
            room["keystone_collected"] = True
            room["screen_shake"] = 8
            sfx_path = os.path.join(ASSETS_PATH, "SFX", "collect_shard.wav")
            if os.path.exists(sfx_path):
                play_sfx("collect_shard.wav", 0.7)
            else:
                play_sfx("save_chime.wav", 0.7)
            _add_trial_floating_text(room, "KEYSTONE UNLOCKED! BOSS GATE OPEN!",
                                     k_rect.centerx, k_rect.centery - 40, (255, 225, 80), size="large")

    # 3. Handle Events (Door and Gate interactions)
    if room["entry_cooldown_ms"] <= 0:
        for ev in events:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_e:
                # Check Return Door (left) - strict overlap, no wide inflation
                if player.rect.colliderect(room["return_door"]):
                    play_sfx("Door.mp3", 0.7)
                    return ("return_to_save", None)

                # Check Boss Gate (right)
                if player.rect.colliderect(room["boss_gate"]):
                    if room["keystone_collected"]:
                        play_sfx("Door.mp3", 0.8)
                        return ("enter_boss", None)
                    else:
                        play_sfx("E_Click.mp3", 0.4)
                        _add_trial_floating_text(room, "LOCKED: Retrieve the Keystone first!",
                                                 room["boss_gate"].centerx, room["boss_gate"].top - 20, (255, 90, 90))

    return None


def _add_trial_floating_text(room, text, x, y, color=(255, 255, 255), size="med"):
    room["floating_texts"].append({
        "text": str(text),
        "x": float(x),
        "y": float(y),
        "color": color,
        "life": 1.0,
        "vy": -1.2,
        "size": size,
    })


def draw_trial_room(screen, room, player, font, cam=(0, 0), offset=(0, 0)):
    """Draws the atmospheric Castle Trial Chamber, platforms, keystone, and doors."""
    sw, sh = screen.get_size()
    tick = room.get("tick", 0)

    # Shake offset
    ox, oy = 0, 0
    if room.get("screen_shake", 0) > 0:
        ox = random.randint(-room["screen_shake"], room["screen_shake"])
        oy = random.randint(-room["screen_shake"], room["screen_shake"])
        room["screen_shake"] -= 1

    # 1. Background
    bg = get_trial_background((sw, sh))
    screen.blit(bg, (ox, oy))

    # 2. Draw Floating Platforms
    elem_color = TYPE_COLORS.get(room.get("element", "SLOTH"), (140, 180, 240))
    for p in room["platforms"]:
        px = p.x + ox
        py = p.y + oy
        # Platform shadow
        pygame.draw.rect(screen, (0, 0, 0, 120), (px + 4, py + 6, p.width, p.height), border_radius=4)
        # Stone base
        pygame.draw.rect(screen, (32, 36, 48), (px, py, p.width, p.height), border_radius=4)
        # Top runic glow rim
        pygame.draw.rect(screen, elem_color, (px, py, p.width, 4), border_radius=2)
        # Decorative support brackets
        bracket_w = min(14, p.width // 4)
        pygame.draw.polygon(screen, (22, 24, 34), [(px + 8, py + p.height), (px + 8 + bracket_w, py + p.height), (px + 8, py + p.height + 8)])
        pygame.draw.polygon(screen, (22, 24, 34), [(px + p.width - 8, py + p.height), (px + p.width - 8 - bracket_w, py + p.height), (px + p.width - 8, py + p.height + 8)])

    # 3. Draw Return Door (Left)
    r_door = room["return_door"]
    rd_x, rd_y = r_door.x + ox, r_door.y + oy
    pygame.draw.rect(screen, (20, 24, 36), (rd_x, rd_y, r_door.width, r_door.height), border_radius=6)
    pygame.draw.rect(screen, (80, 110, 160), (rd_x, rd_y, r_door.width, r_door.height), 2, border_radius=6)
    # Portal arch inner glow
    pygame.draw.ellipse(screen, (60, 120, 200, 120), (rd_x + 6, rd_y + 8, r_door.width - 12, r_door.height - 16))
    if player.rect.colliderect(r_door.inflate(30, 20)):
        p_txt = font.render("[ E ] Return to Sanctuary", True, (200, 220, 255))
        screen.blit(p_txt, (rd_x + r_door.width // 2 - p_txt.get_width() // 2, rd_y - 24))

    # 4. Draw Boss Gate (Right)
    bg_gate = room["boss_gate"]
    gx, gy = bg_gate.x + ox, bg_gate.y + oy
    is_open = room["keystone_collected"]
    gate_col = elem_color if is_open else (90, 90, 100)

    # Outer Arch
    pygame.draw.rect(screen, (24, 26, 38), (gx, gy, bg_gate.width, bg_gate.height), border_radius=10)
    pygame.draw.rect(screen, gate_col, (gx, gy, bg_gate.width, bg_gate.height), 3, border_radius=10)

    # Swirling inner portal if open
    if is_open:
        pulse_alpha = int(140 + math.sin(tick * 0.1) * 60)
        portal_surf = pygame.Surface((bg_gate.width - 12, bg_gate.height - 14), pygame.SRCALPHA)
        portal_surf.fill((*elem_color, pulse_alpha))
        screen.blit(portal_surf, (gx + 6, gy + 7))

        # Floating prompt
        if player.rect.colliderect(bg_gate.inflate(30, 20)):
            p_txt = font.render("[ E ] Enter Boss Chamber", True, (255, 255, 255))
            screen.blit(p_txt, (gx + bg_gate.width // 2 - p_txt.get_width() // 2, gy - 26))
    else:
        # Lock icon / chain
        lock_txt = font.render("LOCKED", True, (220, 70, 70))
        screen.blit(lock_txt, lock_txt.get_rect(center=(gx + bg_gate.width // 2, gy + bg_gate.height // 2)))
        if player.rect.colliderect(bg_gate.inflate(30, 20)):
            p_txt = font.render("[ Keystone Required ]", True, (255, 120, 120))
            screen.blit(p_txt, (gx + bg_gate.width // 2 - p_txt.get_width() // 2, gy - 26))

    # 5. Draw Runic Keystone (Floating Bobbing Item)
    if not room["keystone_collected"]:
        kx, ky = room["keystone_rect"].center
        float_y = ky + int(math.sin(tick * 0.08) * 8) + oy
        float_x = kx + ox

        # Radial glow aura
        glow_size = 40 + int(math.sin(tick * 0.12) * 6)
        glow_surf = pygame.Surface((glow_size * 2, glow_size * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow_surf, (*elem_color, 70), (glow_size, glow_size), glow_size)
        pygame.draw.circle(glow_surf, (*elem_color, 160), (glow_size, glow_size), glow_size // 2)
        screen.blit(glow_surf, (float_x - glow_size, float_y - glow_size))

        # Diamond Keystone Core
        pts = [
            (float_x, float_y - 14),
            (float_x + 14, float_y),
            (float_x, float_y + 14),
            (float_x - 14, float_y)
        ]
        pygame.draw.polygon(screen, (255, 255, 255), pts)
        pygame.draw.polygon(screen, elem_color, pts, 2)

        # Proximity Prompt
        if player.rect.colliderect(room["keystone_rect"].inflate(80, 80)):
            k_txt = font.render("[ Collect Keystone ]", True, (255, 240, 120))
            screen.blit(k_txt, (float_x - k_txt.get_width() // 2, float_y - 36))

    # 6. Top HUD Banner (Clean, Safe 1280x720 Framing)
    hud_w = 680
    hud_h = 52
    hud_x = (sw - hud_w) // 2
    hud_y = 18
    hud_surf = pygame.Surface((hud_w, hud_h), pygame.SRCALPHA)
    pygame.draw.rect(hud_surf, (14, 16, 24, 230), (0, 0, hud_w, hud_h), border_radius=8)
    pygame.draw.rect(hud_surf, elem_color, (0, 0, hud_w, hud_h), 2, border_radius=8)
    screen.blit(hud_surf, (hud_x, hud_y))

    # Title
    t_surf = font.render(room["title"], True, (255, 255, 255))
    screen.blit(t_surf, (hud_x + 18, hud_y + 8))

    # Subtitle / Objective
    if room["keystone_collected"]:
        obj_str = "GATE OPENED - Proceed to the Boss Gate ►"
        obj_col = (80, 240, 120)
    else:
        obj_str = "OBJECTIVE: Ascend the spires to claim the Keystone"
        obj_col = (235, 195, 60)
    try:
        sub_font = pygame.font.Font(FONT_PATH, 14)
    except Exception:
        sub_font = pygame.font.SysFont(None, 14)
    s_surf = sub_font.render(obj_str, True, obj_col)
    screen.blit(s_surf, (hud_x + 18, hud_y + 30))

    # 7. Floating Texts
    active_texts = []
    for ft in room["floating_texts"]:
        ft["y"] += ft["vy"]
        ft["life"] -= 0.02
        if ft["life"] > 0:
            active_texts.append(ft)
            alpha = int(255 * max(0.0, min(1.0, ft["life"] * 1.5)))
            f_use = font
            ts = f_use.render(ft["text"], True, ft["color"])
            ts.set_alpha(alpha)
            t_shadow = f_use.render(ft["text"], True, (10, 10, 10))
            t_shadow.set_alpha(alpha)
            tr = ts.get_rect(center=(int(ft["x"]), int(ft["y"])))
            screen.blit(t_shadow, (tr.x + 2, tr.y + 2))
            screen.blit(ts, tr)
    room["floating_texts"] = active_texts
