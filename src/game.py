import os
import sys
import json
import math
import inspect
from datetime import datetime
import pygame
from pygame.locals import *

from .settings import ASSETS_PATH, FONT_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FPS, ROOM_COLOR_DEFAULT, FLOOR_H, play_sfx
from .player import Player

# --- Boss-room system ---
from .BossRoom import make_boss_room, update_boss_room, draw_boss_room_entities, BossInRoom
from .Combat import update_save_on_boss_defeat, BOSS_ORDER, BOSS_MUSIC, per_boss_intro_lines

# --- Save Room system ---
from .SaveRoom import (
    SAVE_ROOM_LAYOUT, NPC, NPC_DIALOG_BY_BOSSCOUNT, setup_save_room_npc_dialog, get_boss_count,
    spawn_shards_for_stage, play_save_chime, load_local_slot, save_local_slot, _try_load_from_backend,
    _try_sync_to_backend, pause_menu, select_save_slot, show_intro_screen, load_options, save_options, on_shard_collected,
    BOSS_DOOR_RECT, _BOSS_TRIGGER_COOLDOWN_MS, BOSS_DOOR_WORLD, _draw_boss_door_placeholder_outlined,
    _clamp_player_to_screen, update_save_room, load_spritesheet, scale_frames, _draw_npc_rune_menu
)


try:
    from . import backend_client
except Exception:
    backend_client = None

SELECTED_SAVE_SLOT = 1
last_boss_enter_time = 0
_last_boss_trigger_time = 0

# -------------------- Utility helpers --------------------

def draw_map(surface, room, cam, offset_x=0, offset_y=0):
    surface.fill((0, 0, 0))

    bg_file = None
    if isinstance(room, dict):
        bg_name = room.get("bg_image")
        if bg_name:
            for folder in ("Background", "Backgrounds"):
                candidate = os.path.join(ASSETS_PATH, folder, bg_name)
                if os.path.exists(candidate):
                    bg_file = candidate
                    break
            if not bg_file:
                candidate_root = os.path.join(ASSETS_PATH, bg_name)
                if os.path.exists(candidate_root):
                    bg_file = candidate_root
    else:
        return

    if not bg_file or not os.path.exists(bg_file):
        return

    try:
        if "_bg_img_orig" not in room:
            room["_bg_img_orig"] = pygame.image.load(bg_file).convert_alpha()
        orig = room["_bg_img_orig"]
        iw, ih = orig.get_size()
        vw = surface.get_width()
        vh = surface.get_height()

        scale = max(vw / max(1, iw), vh / max(1, ih))
        new_w = max(1, int(round(iw * scale)))
        new_h = max(1, int(round(ih * scale)))
        bg_scaled = pygame.transform.smoothscale(orig, (new_w, new_h))

        if "_bg_transparent_key" not in room:
            try:
                sample_h = min(8, ih)
                pixels = pygame.PixelArray(orig)
                color_count = {}
                for y in range(ih - sample_h, ih):
                    for x in range(0, iw):
                        c = orig.unmap_rgb(pixels[x, y])[:3]
                        color_count[c] = color_count.get(c, 0) + 1
                del pixels
                if color_count:
                    key_color = max(color_count.items(), key=lambda it: it[1])[0]
                    room["_bg_transparent_key"] = key_color
                else:
                    room["_bg_transparent_key"] = None
            except Exception:
                room["_bg_transparent_key"] = None

        key = room.get("_bg_transparent_key")
        if room.get("name") == "BossRoom":
            key = None

        blit_surface = bg_scaled
        if key:
            try:
                tmp = bg_scaled.copy()
                tmp.set_colorkey(key)
                blit_surface = tmp.convert_alpha()
            except Exception:
                blit_surface = bg_scaled

        dest_x = (vw - new_w) // 2
        dest_y = vh - new_h
        surface.blit(blit_surface, (dest_x, dest_y))
    except Exception:
        return
    draw_game_floor = False
    if draw_game_floor:
        try:
            floor_y = surface.get_height() - FLOOR_H
            pygame.draw.rect(surface, (60,40,30), (0, floor_y, surface.get_width(), FLOOR_H))
        except Exception:
            pygame.draw.rect(surface, (60,40,30), (0, SCREEN_HEIGHT - FLOOR_H, SCREEN_WIDTH, FLOOR_H))

def draw_full_ground_save(screen):
    """Draw a full ground strip for the SaveRoom using the game's FLOOR_H."""
    ground_y = SCREEN_HEIGHT - FLOOR_H
    pygame.draw.rect(screen, (120, 40, 40), (0, ground_y, SCREEN_WIDTH, FLOOR_H))
    pygame.draw.rect(screen, (160, 60, 60), (0, ground_y, SCREEN_WIDTH, 6))



# -------------------- Layouts (no Tiled) --------------------

BOSS_ROOM_LAYOUT = {
    "name": "BossRoom",
    "map_width_px": 1024,
    "map_height_px": 576,
    "tile_width": 32,
    "tile_height": 32,
    "collisions": [pygame.Rect(0, 544, 1024, 32)],
    "objects": {"spawn": pygame.Rect(128, 480, 32, 32), "boss": pygame.Rect(800, 448, 64, 96)},
}

def make_room_from_layout(layout):
    """Create a room dict from a layout dict, mapping collisions to walls."""
    room = layout.copy()
    room["walls"] = layout.get("collisions", [])
    return room


# -------------------- UI: pause + slot select --------------------


_PREVIEW_CACHE = {}
_PREVIEW_CACHE_TIME = {}
_PREVIEW_THROTTLE_MS = 5000 

def _read_slot_preview(slot):
    now = pygame.time.get_ticks()
    last_ts = _PREVIEW_CACHE_TIME.get(slot, 0)
    if slot in _PREVIEW_CACHE and now - last_ts < _PREVIEW_THROTTLE_MS:
        return _PREVIEW_CACHE[slot]

    local = load_local_slot(slot)
    if local:
        preview = {"shard_count": local.get("shard_count", 0),
                   "bosses_defeated": len(local.get("bosses_defeated", [])),
                   "runes": len(local.get("runes", [])),
                   "timestamp": local.get("timestamp")}
        _PREVIEW_CACHE[slot] = preview
        _PREVIEW_CACHE_TIME[slot] = now
        return preview

    try:
        data = _try_load_from_backend(slot)
        if not data:
            _PREVIEW_CACHE[slot] = None
            _PREVIEW_CACHE_TIME[slot] = now
            return None
        preview = {"shard_count": data.get("shard_count", 0),
                   "bosses_defeated": len(data.get("bosses_defeated", [])),
                   "runes": len(data.get("runes", [])),
                   "timestamp": data.get("timestamp")}
        _PREVIEW_CACHE[slot] = preview
        _PREVIEW_CACHE_TIME[slot] = now
        return preview
    except Exception:
        _PREVIEW_CACHE[slot] = None
        _PREVIEW_CACHE_TIME[slot] = now
        return None


BACKEND_THROTTLE_MS = globals().get('BACKEND_THROTTLE_MS', 5000)

def _confirm_delete(screen, clock, slot):
    """Show confirmation dialog for deleting a slot."""
    try:
        font = pygame.font.Font(FONT_PATH, 24)
        small_font = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        font = pygame.font.SysFont(None, 24)
        small_font = pygame.font.SysFont(None, 16)

    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    screen.blit(overlay, (0, 0))

    title = font.render(f"Delete Slot {slot}?", True, (255, 255, 255))
    screen.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 60)))

    msg = small_font.render("This action cannot be undone.", True, (220, 220, 220))
    screen.blit(msg, msg.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 20)))

    yes_txt = small_font.render("Yes", True, (255, 255, 255))
    no_txt = small_font.render("No", True, (255, 255, 255))

    yes_rect = yes_txt.get_rect(center=(SCREEN_WIDTH // 2 - 60, SCREEN_HEIGHT // 2 + 40))
    no_rect = no_txt.get_rect(center=(SCREEN_WIDTH // 2 + 60, SCREEN_HEIGHT // 2 + 40))

    pygame.draw.rect(screen, (40, 120, 40), yes_rect.inflate(20, 10))
    pygame.draw.rect(screen, (120, 40, 40), no_rect.inflate(20, 10))

    screen.blit(yes_txt, yes_rect)
    screen.blit(no_txt, no_rect)

    pygame.display.flip()

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RETURN or e.key == pygame.K_y:
                    return True
                if e.key == pygame.K_ESCAPE or e.key == pygame.K_n:
                    return False
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                mx, my = pygame.mouse.get_pos()
                if yes_rect.collidepoint(mx, my):
                    return True
                if no_rect.collidepoint(mx, my):
                    return False
        clock.tick(60)

def _delete_slot(slot):
    """Delete the save file for the given slot."""
    try:
        path = os.path.join(ASSETS_PATH, "saves", f"slot{int(slot)}.json")
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

# -------------------- Boss Intro Screen --------------------
def show_boss_intro_screen(screen, clock, boss_name):
    try:
        font = pygame.font.Font(FONT_PATH, 36)
    except Exception:
        font = pygame.font.SysFont(None, 36)

    intro_lines = per_boss_intro_lines.get(boss_name, [f"You have entered {boss_name}'s Chamber", "Prepare thyself..."])

    try:
        skip_font = pygame.font.Font(FONT_PATH, 24)
    except Exception:
        skip_font = pygame.font.SysFont(None, 24)
    skip_text = "press e to skip"
    skip_surf = skip_font.render(skip_text, True, (255, 255, 255))

    skip_alpha = 255
    skip_alpha_dir = -1

    for text in intro_lines:
        skip_to_next = False

        import textwrap
        max_chars = 40
        wrapped_lines = textwrap.wrap(text, width=max_chars)
        if not wrapped_lines:
            wrapped_lines = [text]

        line_height = font.get_height()
        total_height = len(wrapped_lines) * line_height
        start_y = (SCREEN_HEIGHT - total_height) // 2

        start_time = pygame.time.get_ticks()
        fade_duration = 2000  
        while True:
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                    skip_to_next = True
                    break

            if skip_to_next:
                break

            elapsed = pygame.time.get_ticks() - start_time
            if elapsed > fade_duration:
                break
            alpha = min(255, int(255 * (elapsed / fade_duration)))
            screen.fill((0, 0, 0))

            y = start_y
            for line in wrapped_lines:
                line_surf = font.render(line, True, (255, 255, 255))
                line_surf.set_alpha(alpha)
                line_x = max(0, (SCREEN_WIDTH - line_surf.get_width()) // 2)
                screen.blit(line_surf, (line_x, y))
                y += line_height

            skip_alpha += skip_alpha_dir * 5
            if skip_alpha <= 100:
                skip_alpha = 100
                skip_alpha_dir = 1
            if skip_alpha >= 255:
                skip_alpha = 255
                skip_alpha_dir = -1
            temp_skip = skip_surf.copy()
            temp_skip.set_alpha(int(skip_alpha))
            skip_x = (SCREEN_WIDTH - temp_skip.get_width()) // 2
            skip_y = SCREEN_HEIGHT - temp_skip.get_height() - 20
            screen.blit(temp_skip, (skip_x, skip_y))

            pygame.display.flip()
            clock.tick(60)

        if skip_to_next:
            continue

        hold_start = pygame.time.get_ticks()
        while pygame.time.get_ticks() - hold_start < 1000:
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                    skip_to_next = True
                    break

            if skip_to_next:
                break

            screen.fill((0, 0, 0))

            y = start_y
            for line in wrapped_lines:
                line_surf = font.render(line, True, (255, 255, 255))
                line_x = max(0, (SCREEN_WIDTH - line_surf.get_width()) // 2)
                screen.blit(line_surf, (line_x, y))
                y += line_height

            skip_alpha += skip_alpha_dir * 5
            if skip_alpha <= 100:
                skip_alpha = 100
                skip_alpha_dir = 1
            if skip_alpha >= 255:
                skip_alpha = 255
                skip_alpha_dir = -1
            temp_skip = skip_surf.copy()
            temp_skip.set_alpha(int(skip_alpha))
            skip_x = (SCREEN_WIDTH - temp_skip.get_width()) // 2
            skip_y = SCREEN_HEIGHT - temp_skip.get_height() - 20
            screen.blit(temp_skip, (skip_x, skip_y))

            pygame.display.flip()
            clock.tick(60)

        if skip_to_next:
            continue

        fade_out_start = pygame.time.get_ticks()
        fade_out_duration = 1000  # 1 second
        while True:
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                    skip_to_next = True
                    break

            if skip_to_next:
                break

            elapsed = pygame.time.get_ticks() - fade_out_start
            if elapsed > fade_out_duration:
                break
            alpha = max(0, int(255 * (1.0 - (elapsed / fade_out_duration))))
            screen.fill((0, 0, 0))

            y = start_y
            for line in wrapped_lines:
                line_surf = font.render(line, True, (255, 255, 255))
                line_surf.set_alpha(alpha)
                line_x = max(0, (SCREEN_WIDTH - line_surf.get_width()) // 2)
                screen.blit(line_surf, (line_x, y))
                y += line_height

            skip_alpha += skip_alpha_dir * 5
            if skip_alpha <= 100:
                skip_alpha = 100
                skip_alpha_dir = 1
            if skip_alpha >= 255:
                skip_alpha = 255
                skip_alpha_dir = -1
            temp_skip = skip_surf.copy()
            temp_skip.set_alpha(int(skip_alpha))
            skip_x = (SCREEN_WIDTH - temp_skip.get_width()) // 2
            skip_y = SCREEN_HEIGHT - temp_skip.get_height() - 20
            screen.blit(temp_skip, (skip_x, skip_y))

            pygame.display.flip()
            clock.tick(60)

        if skip_to_next:
            continue


# -------------------- UI: pause + slot select --------------------
def select_save_slot(screen, clock, default_slot=1):
    """Select save slot UI — robust, defensive, throttled preview refresh."""
    global SELECTED_SAVE_SLOT
    try:
        title_font = pygame.font.Font(FONT_PATH, 24)
        small = pygame.font.Font(FONT_PATH, 16)
        ts_font = pygame.font.Font(FONT_PATH, 10)
        footer_font = pygame.font.Font(FONT_PATH, 12)
    except Exception:
        title_font = pygame.font.SysFont(None, 24)
        small = pygame.font.SysFont(None, 16)
        ts_font = pygame.font.SysFont(None, 10)
        footer_font = pygame.font.SysFont(None, 12)

    selected_slot = default_slot - 1 if default_slot and 1 <= default_slot <= 3 else 0
    previews = [_read_slot_preview(i + 1) for i in range(3)]
    if not isinstance(previews, list) or len(previews) < 3:
        previews = (previews or [])[:3] + [None] * max(0, 3 - (len(previews or [])))
    pulse_freq = 1.6
    alpha_min, alpha_max = 120, 255

    last_preview_refresh = pygame.time.get_ticks()

    mode = "select_slot"  
    selected_action = 0  
    actions = []  
    final_slot = 0  

    while True:
        mx, my = pygame.mouse.get_pos()
        w, h, gap = 240, 150, 48
        total_w = 3 * w + 2 * gap
        start_x = max(0, (SCREEN_WIDTH - total_w) // 2)
        y = max(0, (SCREEN_HEIGHT - h) // 2 - 40)
        hovered = None
        rects = [pygame.Rect(start_x + i * (w + gap), y, w, h) for i in range(3)]

        for i, r in enumerate(rects):
            if r.collidepoint(mx, my):
                hovered = i

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if mode == "select_slot":
                    if e.key == pygame.K_ESCAPE:
                        return None
                    if e.key == pygame.K_LEFT:
                        selected_slot = (selected_slot - 1) % 3
                    if e.key == pygame.K_RIGHT:
                        selected_slot = (selected_slot + 1) % 3
                    if e.key == pygame.K_RETURN:
                        final_slot = hovered if hovered is not None else selected_slot
                        slot_has_data = previews[final_slot] is not None
                        if slot_has_data:
                            actions = ["Load Game", "Delete Save", "Cancel"]
                            mode = "select_action"
                            selected_action = 0
                        else:
                            SELECTED_SAVE_SLOT = final_slot + 1
                            return SELECTED_SAVE_SLOT
                elif mode == "select_action":
                    if e.key == pygame.K_ESCAPE:
                        mode = "select_slot"
                    if e.key == pygame.K_UP:
                        selected_action = (selected_action - 1) % len(actions)
                    if e.key == pygame.K_DOWN:
                        selected_action = (selected_action + 1) % len(actions)
                    if e.key == pygame.K_RETURN:
                        action = actions[selected_action]
                        if action == "Load Game" or action == "New Game":
                            SELECTED_SAVE_SLOT = final_slot + 1
                            return SELECTED_SAVE_SLOT
                        elif action == "Delete Save":
                            if _confirm_delete(screen, clock, final_slot + 1):
                                _delete_slot(final_slot + 1)
                                previews[final_slot] = None
                                _PREVIEW_CACHE.pop(final_slot + 1, None)
                                _PREVIEW_CACHE_TIME.pop(final_slot + 1, None)
                            mode = "select_slot"
                        elif action == "Cancel":
                            mode = "select_slot"
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if mode == "select_slot" and hovered is not None:
                    selected_slot = hovered
                    final_slot = hovered
                    slot_has_data = previews[final_slot] is not None
                    if slot_has_data:
                        actions = ["Load Game", "Delete Save", "Cancel"]
                        mode = "select_action"
                        selected_action = 0
                    else:
                        SELECTED_SAVE_SLOT = final_slot + 1
                        return SELECTED_SAVE_SLOT
                elif mode == "select_action":
                    action_y = 120
                    for i, act in enumerate(actions):
                        rect = pygame.Rect(0, action_y + i * 56 + 12, SCREEN_WIDTH, 36)  # approximate rect
                        if rect.collidepoint(mx, my):
                            selected_action = i
                            action = actions[selected_action]
                            if action == "Load Game" or action == "New Game":
                                SELECTED_SAVE_SLOT = final_slot + 1
                                return SELECTED_SAVE_SLOT
                            elif action == "Delete Save":
                                if _confirm_delete(screen, clock, final_slot + 1):
                                    _delete_slot(final_slot + 1)
                                    previews[final_slot] = None
                                    _PREVIEW_CACHE.pop(final_slot + 1, None)
                                    _PREVIEW_CACHE_TIME.pop(final_slot + 1, None)
                                mode = "select_slot"
                            elif action == "Cancel":
                                mode = "select_slot"

        display_sel = hovered if hovered is not None else selected_slot
        if display_sel is None:
            display_sel = 0

        screen.fill((18, 18, 30))
        if mode == "select_slot":
            title = title_font.render("Select Save Slot", True, (240, 240, 240))
        else:
            title = title_font.render(f"Slot {final_slot + 1} Options", True, (240, 240, 240))
        screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 40))

        if mode == "select_slot":
            now = pygame.time.get_ticks()
            if now - last_preview_refresh > BACKEND_THROTTLE_MS:
                try:
                    new_previews = [_read_slot_preview(i + 1) for i in range(3)]
                    if isinstance(new_previews, list) and len(new_previews) >= 3:
                        previews = new_previews
                    else:
                        previews = (new_previews or [])[:3] + [None] * max(0, 3 - (len(new_previews or [])))
                except Exception:
                    pass
                last_preview_refresh = now

            for i, r in enumerate(rects):
                bg = pygame.Surface((w, h))
                bg.fill((28, 28, 44))
                screen.blit(bg, (r.x, r.y))
                col = (200, 180, 110) if i == display_sel else (80, 80, 100)
                pygame.draw.rect(screen, col, r, 3)

                t = title_font.render(f"Slot {i + 1}", True, (230, 230, 230))
                screen.blit(t, (r.x + 12, r.y + 10))
                p = previews[i] if i < len(previews) else None

                if p:
                    rc = p.get('runes', 0) if isinstance(p, dict) else 0
                    bd = p.get('bosses_defeated', 0) if isinstance(p, dict) else 0
                    s1 = small.render(f"Runes: {rc}", True, (210, 210, 210))
                    s2 = small.render(f"Bosses: {bd}", True, (210, 210, 210))
                    screen.blit(s1, (r.x + 12, r.y + 50))
                    screen.blit(s2, (r.x + 12, r.y + 70))
                    ts_val = None
                    try:
                        ts_val = p.get("timestamp")
                    except Exception:
                        ts_val = None
                    if ts_val:
                        try:
                            dt = datetime.fromisoformat(ts_val)
                            ts_str = dt.strftime("%b %d, %Y %H:%M")
                        except Exception:
                            ts_str = str(ts_val)[:16]
                        try:
                            ts = ts_font.render(ts_str, True, (160, 160, 160))
                            screen.blit(ts, (r.x + 12, r.y + 110))
                        except Exception:
                            pass
                else:
                    try:
                        empty_font = pygame.font.Font(FONT_PATH, 12)
                    except Exception:
                        empty_font = pygame.font.SysFont(None, 12)
                    empty = empty_font.render("Empty — New Game", True, (190, 190, 190))
                    screen.blit(empty, (r.x + 12, r.y + 78))

            hint_text = "Press Enter"
            hint_surf = small.render(hint_text, True, (220, 220, 220))
            tsec = pygame.time.get_ticks() / 1000.0
            sine = math.sin(2 * math.pi * pulse_freq * tsec) * 0.5 + 0.5
            alpha = int(alpha_min + (alpha_max - alpha_min) * sine)
            hint_bg = pygame.Surface((hint_surf.get_width() + 16, hint_surf.get_height() + 12), pygame.SRCALPHA)
            hint_bg.fill((40, 40, 50, 220))
            try:
                hint_bg.set_alpha(alpha)
            except Exception:
                pass
            sel_rect = rects[display_sel] if 0 <= display_sel < len(rects) else rects[0]
            hx = sel_rect.centerx - hint_bg.get_width() // 2
            hy = sel_rect.bottom + 12
            screen.blit(hint_bg, (hx, hy))
            screen.blit(hint_surf, (hx + (hint_bg.get_width() - hint_surf.get_width()) // 2, hy + 6))

            footer = footer_font.render("Use arrow keys and press Enter", True, (150, 150, 160))
            screen.blit(footer, (SCREEN_WIDTH // 2 - footer.get_width() // 2, SCREEN_HEIGHT - 70))
        else:
            action_y = 120
            for i, act in enumerate(actions):
                col = (255, 220, 120) if i == selected_action else (220, 220, 220)
                txt = title_font.render(act, True, col)
                screen.blit(txt, txt.get_rect(center=(SCREEN_WIDTH // 2, action_y + i * 56 + 24)))

            footer = footer_font.render("↑↓ to navigate • Enter select • Esc back", True, (150, 150, 160))
            screen.blit(footer, (SCREEN_WIDTH // 2 - footer.get_width() // 2, SCREEN_HEIGHT - 70))

        pygame.display.flip()
        clock.tick(FPS)

# Main game loop (Da feared big boi loop)
def play():
    global _last_boss_trigger_time
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception:
        pass
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Iono's Journey")
    clock = pygame.time.Clock()
    try:
        font = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        font = pygame.font.SysFont(None, 16)
    try:
        options = load_options()
    except NameError:
        from .SaveRoom import load_options
        options = load_options()
    try:
        pygame.mixer.music.set_volume(options.get("music_volume", 0.8))
    except Exception:
        pass
    chosen = select_save_slot(screen, clock)
    if chosen is None:
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        return
    SELECTED_SAVE_SLOT = chosen

    show_intro_screen(screen, clock)

    save_music_path = os.path.join(ASSETS_PATH, "Music", "Resonance (Save Room).mp3")
    if os.path.exists(save_music_path):
        pygame.mixer.music.load(save_music_path)
        pygame.mixer.music.play(loops=-1)

    saved = load_local_slot(SELECTED_SAVE_SLOT)

    if not saved:
        saved = {}
    room = make_room_from_layout(SAVE_ROOM_LAYOUT)
    try:
        room["bg_image"] = "saveroom_bg.png"
        room["save_point"] = room["objects"]["statue"]
    except Exception:
        pass
    boss_count = get_boss_count(saved)
    setup_save_room_npc_dialog(room, boss_count, saved)
    room["_boss_count"] = boss_count
    room["_hud_enabled"] = False

    current_room = room
    cam = [0, 0]
    map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
    offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
    offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0

    save_room = room
    current_room = save_room

    def enter_room_setup(room, from_room=None):
        """Call when you transition into a room. Behavior: - Spawns shards and enables HUD if the room is the 2nd platformer room (heuristic: name contains 'platform' or type=='platformer', and index==2). - Otherwise, ensures shards list exists and HUD is disabled."""
        rname = (room.get("name") or "").lower()
        rtype = (room.get("type") or "").lower()
        rindex = int(room.get("index", 0) or 0)

        room["_hud_enabled"] = False

        if (("platform" in rname or rtype == "platformer") and rindex == 2) or rname.endswith("platformer2") or rname.endswith("platformer_2"):
            stage = int(room.get("_boss_count", 0))
            spawn_shards_for_stage(room, stage)
            room["_hud_enabled"] = True

        room.setdefault("shards", [])

        npc_rect = room["objects"].get("npc")
        if npc_rect:
            npc_sheet = os.path.join(ASSETS_PATH, "Character sprites", "NPC", "NPC Idle.png")
            npc_x = npc_rect.x + npc_rect.width // 2
            npc_y = npc_rect.y + npc_rect.height
            npc_obj = NPC(npc_x, npc_y, spritesheet_path=npc_sheet, frame_w=32, frame_h=32)
        if "_npc_dialog_pending" in room:
            try:
                npc_obj.dialog = room.pop("_npc_dialog_pending")
                if room.pop("_npc_rune_offer_pending", False):
                    npc_obj.rune_offer_mode = True
            except Exception:
                pass

        try:
            tile_h = room.get("tile_height", 32)
            scale = (tile_h * 3.0) / 32.0
            if scale != 1:
                npc_obj.frames = scale_frames(npc_obj.frames, scale)
                npc_obj.image = npc_obj.frames[npc_obj.frame_index]
                npc_obj.rect = npc_obj.image.get_rect(midbottom=(npc_x, npc_y))
        except Exception:
            pass
        room["npc"] = npc_obj

    enter_room_setup(room, None)

    anim_dir = os.path.join(ASSETS_PATH, "Character sprites", "Iono [C]")
    def load_anim_file(fname):
        p = os.path.join(anim_dir, fname)
        return load_spritesheet(p, 32, 32) if os.path.exists(p) else []

    iono_animations = {
        "idle": load_anim_file("Iono [Sword IDLE].png"),
        "left": load_anim_file("Iono [Left].png"),
        "right": load_anim_file("Iono [Right].png"),
        "draw": load_anim_file("Iono [Sword Draw].png"),
        "sheathe": load_anim_file("Iono [Sword Sheathe].png"),
        "jump": load_anim_file("Iono [Jump].png"),
    }

    for k, v in iono_animations.items():
        if not v:
            surf = pygame.Surface((32, 32), pygame.SRCALPHA)
            iono_animations[k] = [surf]

    tile_h = room.get("tile_height", 32)
    sprite_scale = (tile_h * 3.0) / 32.0  # enlarge player sprites ~2x
    for k in iono_animations:
        iono_animations[k] = scale_frames(iono_animations[k], sprite_scale)

    spawn_rect = room["objects"]["spawn"]
    player = Player(spawn_rect.x, spawn_rect.y, iono_animations, validate=True)
    if saved:
        player.hp = saved.get("hp", player.hp)
        player.runes = saved.get("runes", [])
        player.bosses_defeated = saved.get("bosses_defeated", [])
    else:
        player.bosses_defeated = []

    player.max_hp = 80 + 15 * len(player.bosses_defeated)
    player.hp = min(player.hp, player.max_hp)

    if len(player.bosses_defeated) == len(BOSS_ORDER):
        from .end import show_ending_cutscene
        show_ending_cutscene(screen, clock, font)
        pygame.mixer.music.stop()
        from .menu import main_menu
        main_menu(screen)
        return
    spawn_center_x = spawn_rect.x + spawn_rect.width // 2
    try:
        from .BossRoom import align_actor_to_floor
    except Exception:
        align_actor_to_floor = None
    player.rect.midbottom = (spawn_center_x, spawn_rect.y + spawn_rect.height)
    player.rect.y -= 8
    if align_actor_to_floor:
        align_actor_to_floor(player, x=spawn_center_x)
    player.vel_y = 0
    player.grounded = True

    cam = [0, 0]
    save_flash_start = 0
    save_flash_duration = 1200
    statue_saved = False

    running = True
    while running:
        dt = clock.tick(FPS)
        events = []
        for event in pygame.event.get():
            events.append(event)
            if event.type == QUIT:
                running = False
            elif event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    pygame.mixer.music.fadeout(2000)
                    res = pause_menu(screen, clock)
                    if res == 'quit':
                        running = False
                        break
                    elif res == "main_menu":
                        running = False
                        try:
                            pygame.mixer.music.stop()
                            from .menu import main_menu
                            main_menu(screen)
                        except Exception as e:
                            print("Failed to return to main menu:", e)
                    else:
                        # Restart music after pause
                        if current_room.get("name") == "SaveRoom":
                            save_music_path = os.path.join(ASSETS_PATH, "Music", "Resonance (Save Room).mp3")
                            if os.path.exists(save_music_path):
                                pygame.mixer.music.load(save_music_path)
                                pygame.mixer.music.play(loops=-1)
                        # BossRoom: no music
                if event.key == K_c:
                    on_shard_collected(player, current_room)
                if event.key == K_e:
                    # Play E click sound
                    play_sfx("E_Click.mp3", 0.7)
                    npc = current_room.get('npc')
                    if npc:
                        proximity_rect = npc.rect.inflate(60, 20)
                        if player.rect.colliderect(proximity_rect):
                            # 1. If Sanctuary Shrine modal is currently open -> close it
                            if current_room.get("_npc_menu_active"):
                                current_room["_npc_menu_active"] = False
                            # 2. If dialogue is currently active -> advance line-by-line
                            elif getattr(npc, '_dialog_active', False):
                                try:
                                    npc.advance_dialog()
                                except Exception:
                                    idx = getattr(npc, '_dialog_index', 0) + 1
                                    if idx >= len(getattr(npc, 'dialog', [])):
                                        npc._dialog_active = False
                                        npc._dialog_index = 0
                                        npc.dialog_finished = True
                                    else:
                                        npc._dialog_index = idx
                            # 3. If dialogue has not been completed yet -> start dialogue first!
                            elif not getattr(npc, 'dialog_finished', False):
                                try:
                                    npc.start_dialog()
                                except Exception:
                                    npc._dialog_active = True
                                    npc._dialog_index = 0
                            # 4. Only after dialogue is finished -> open Sanctuary Shrine!
                            else:
                                current_room["_npc_menu_active"] = True
                                current_room.setdefault("_npc_menu_tab", 0)
                                current_room.setdefault("_npc_pane", 0)
                                current_room.setdefault("_npc_slot_idx", 0)
                                current_room.setdefault("_npc_catalog_idx", 0)
                                current_room.setdefault("_npc_rune_idx", 0)
                elif event.key == pygame.K_t:
                    # Press T to talk / re-read Keeper lore anytime
                    npc = current_room.get('npc')
                    if npc:
                        proximity_rect = npc.rect.inflate(60, 20)
                        if player.rect.colliderect(proximity_rect) and not current_room.get("_npc_menu_active"):
                            npc.dialog_finished = False
                            npc.start_dialog()
                            play_sfx("E_Click.mp3", 0.7)
                elif event.key == pygame.K_y or event.key == pygame.K_n:
                    pass
                if event.key == K_F4:
                    options["sfx_volume"] = 0.0 if options.get("sfx_volume", 0.6) > 0 else 0.6
                    save_options(options)
                    try:
                        if options["sfx_volume"] > 0:
                            play_save_chime()
                    except Exception:
                        pass

        # ---- Unified boss-door trigger: feet must overlap the on-screen door AND player must press E ----
        if current_room.get("name") == "SaveRoom":
            now = pygame.time.get_ticks()
            if now - _last_boss_trigger_time >= _BOSS_TRIGGER_COOLDOWN_MS:
                cam_x, cam_y = cam[0], cam[1]
                player_screen_rect = player.rect.move(-cam_x + offset_x, -cam_y + offset_y)

                feet_height = 8
                feet_rect = pygame.Rect(player_screen_rect.left, player_screen_rect.bottom - feet_height,
                                        player_screen_rect.width, feet_height)

                keys_now = pygame.key.get_pressed()
                if feet_rect.colliderect(BOSS_DOOR_RECT) and keys_now[pygame.K_e]:
                    _last_boss_trigger_time = now

                    boss_count = get_boss_count(saved)
                    if boss_count < len(BOSS_ORDER):
                        play_sfx("Door.mp3", 1.0)
                        pygame.mixer.music.stop()
                        from .TrialRoom import make_trial_room
                        current_room = make_trial_room(boss_count, saved)
                        sp_x, sp_y = current_room["spawn_pos"]
                        player.rect.topleft = (sp_x, sp_y)
                        player.vel_x = 0
                        player.vel_y = 0
                        player.grounded = True
                        cam = [0, 0]
                        map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
                        offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
                        offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0

        keys = pygame.key.get_pressed()
        player.handle_input(keys)

        # Save room update
        if current_room.get("name") == "SaveRoom":
            update_save_room(current_room, player, dt, keys, SELECTED_SAVE_SLOT, screen, clock)

        # Trial room update
        if current_room.get("name") == "TrialRoom":
            from .TrialRoom import update_trial_room
            trial_res = update_trial_room(current_room, dt * 1000, player, events, screen, font, clock, SELECTED_SAVE_SLOT)
            if isinstance(trial_res, tuple):
                action, extra = trial_res
                if action == "return_to_save":
                    current_room = room
                    spawn_rect = current_room["objects"]["spawn"]
                    player.rect.midbottom = (spawn_rect.x + spawn_rect.width // 2, spawn_rect.y + spawn_rect.height)
                    player.rect.y -= 8
                    player.vel_y = 0
                    player.grounded = True
                    cam = [0, 0]
                    map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
                    offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
                    offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0
                    # Restart save room music
                    pygame.mixer.music.stop()
                    save_music_path = os.path.join(ASSETS_PATH, "Music", "Resonance (Save Room).mp3")
                    if os.path.exists(save_music_path):
                        pygame.mixer.music.load(save_music_path)
                        pygame.mixer.music.play(loops=-1)
                elif action == "enter_boss":
                    play_sfx("Door.mp3", 1.0)
                    pygame.mixer.music.stop()
                    current_room = make_boss_room(saved)
                    boss_name = current_room.get("_boss_name", "the Boss")
                    show_boss_intro_screen(screen, clock, boss_name)
                    spawn_rect = current_room["objects"]["spawn"]
                    player.rect.midbottom = (spawn_rect.x + spawn_rect.width // 2, spawn_rect.y + spawn_rect.height)
                    player.vel_y = 0
                    player.grounded = True
                    try:
                        from .BossRoom import align_actor_to_floor
                        align_actor_to_floor(player, x=player.rect.midbottom[0])
                    except Exception:
                        pass
                    cam = [0, 0]
                    map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
                    offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
                    offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0

        # Boss room update
        if current_room.get("name") == "BossRoom":
            result = update_boss_room(current_room, dt, player, events, screen, font, clock, SELECTED_SAVE_SLOT)
            if isinstance(result, tuple) and result[1] == "return_to_save":
                current_room = room
                spawn_rect = current_room["objects"]["spawn"]
                player.rect.midbottom = (spawn_rect.x + spawn_rect.width // 2, spawn_rect.y + spawn_rect.height)
                player.rect.y -= 8
                player.vel_y = 0
                player.grounded = True
                cam = [0, 0]
                map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
                offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
                offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0

                # Restart save room music
                pygame.mixer.music.stop()
                save_music_path = os.path.join(ASSETS_PATH, "Music", "Resonance (Save Room).mp3")
                if os.path.exists(save_music_path):
                    pygame.mixer.music.load(save_music_path)
                    pygame.mixer.music.play(loops=-1)

                try:
                    saved = load_local_slot(SELECTED_SAVE_SLOT) or {}
                except Exception:
                    saved = {}

                player.bosses_defeated = saved.get("bosses_defeated", [])
                player.runes = saved.get("runes", [])

                if len(player.bosses_defeated) == len(BOSS_ORDER):

                    from .end import show_ending_cutscene
                    show_ending_cutscene(screen, clock, font)
                    pygame.mixer.music.stop()
                    from .menu import main_menu
                    main_menu(screen)
                    return

                try:
                    boss_count = get_boss_count(saved)
                    setup_save_room_npc_dialog(room, boss_count, saved=saved)
                    if room.get("npc"):
                        npc_obj = room["npc"]
                        npc_obj.dialog = getattr(npc_obj, "dialog", npc_obj.dialog)
                except Exception:
                    pass

                player.hp = player.max_hp
            elif isinstance(result, tuple) and result[1] == "quit_to_menu":
                pygame.mixer.music.stop()
                try:
                    from .menu import main_menu
                    main_menu(screen)
                    return  # or set running False etc
                except Exception:
                    pygame.quit(); raise SystemExit
        

        # Physics
        player.apply_gravity()


        player.move_and_collide(current_room["walls"])
        player.update(dt)



        # Camera
        cam[0] = player.rect.centerx - SCREEN_WIDTH // 2
        cam[1] = max(0, min(player.rect.centery - SCREEN_HEIGHT // 2, current_room["map_height_px"] - SCREEN_HEIGHT))
        map_w, map_h = current_room["map_width_px"], current_room["map_height_px"]
        cam[0] = max(0, min(cam[0], map_w - SCREEN_WIDTH))
        cam[1] = max(0, min(cam[1], map_h - SCREEN_HEIGHT))
        offset_x = (SCREEN_WIDTH - map_w) // 2 if map_w < SCREEN_WIDTH else 0
        offset_y = (SCREEN_HEIGHT - map_h) if map_h < SCREEN_HEIGHT else 0

        if current_room.get("name") == "TrialRoom":
            from .TrialRoom import draw_trial_room
            draw_trial_room(screen, current_room, player, font, cam=cam, offset=(offset_x, offset_y))
            try:
                player.draw(screen, offset=(cam[0] - offset_x, cam[1] - offset_y))
            except Exception:
                px = int(player.rect.x - cam[0] + offset_x)
                py = int(player.rect.y - cam[1] + offset_y)
                screen.blit(player.image, (px, py))
        else:
            draw_map(screen, current_room, cam, offset_x, offset_y)

            try:
                from .BossRoom import draw_full_ground
            except Exception:
                draw_full_ground = None
            if draw_full_ground and current_room.get("name") == "SaveRoom":
                draw_full_ground(screen)

            # Draw room-specific elements 
            if current_room.get("name") == "SaveRoom":
                _draw_boss_door_placeholder_outlined(screen)
                from .SaveRoom import draw_save_message
                draw_save_message(screen, font)
            elif current_room.get("name") == "BossRoom":
                try:
                    from .BossRoom import draw_full_ground, draw_boss_room_entities
                except Exception:
                    draw_full_ground = None
                    draw_boss_room_entities = None
                if draw_full_ground:
                    draw_full_ground(screen)
                if draw_boss_room_entities:
                    draw_boss_room_entities(current_room, screen, font, cam=(cam[0], cam[1]), offset=(offset_x, offset_y))

            # Draw walls 
            for c in current_room.get("walls", []):
                sx = int(c.x - cam[0] + offset_x)
                sy = int(c.y - cam[1] + offset_y)

                # Detect main floor
                is_floor = (c.height >= globals().get("FLOOR_H", 64) and (c.y >= screen.get_height() - globals().get("FLOOR_H", 64) - 8))

                # Detect side barrier
                is_side_barrier = (c.width <= 80 and c.height >= screen.get_height() * 0.7)

                if current_room.get("name") == "BossRoom" and c.y >= screen.get_height() - 100 and c.height <= 64:
                    is_floor = True

                if is_floor or is_side_barrier:
                    continue

                try:
                    pygame.draw.rect(screen, (120, 60, 60), (sx, sy, c.width, c.height))
                except Exception:
                    pass

            for name, rect in current_room.get("objects", {}).items():
                if name in ("spawn", "npc", "statue"):
                    continue
                sx = int(rect.x - cam[0] + offset_x)
                sy = int(rect.y - cam[1] + offset_y)
                try:
                    pass
                except Exception:
                    pass

            # NPC draw (suppressed if shrine modal is active)
            npc = current_room.get('npc')
            if npc and not current_room.get("_npc_menu_active"):
                try:
                    npc.draw(screen, cam_offset=(cam[0] - offset_x, cam[1] - offset_y))
                except Exception:
                    pass

            # player draw (suppressed if shrine modal is active)
            if not current_room.get("_npc_menu_active"):
                try:
                    player.draw(screen, offset=(cam[0] - offset_x, cam[1] - offset_y))
                except Exception:
                    px = int(player.rect.x - cam[0] + offset_x)
                    py = int(player.rect.y - cam[1] + offset_y)
                    screen.blit(player.image, (px, py))

        # -------------------- Statue Interaction (render + input debounced) --------------------
        statue_rect = None
        if not current_room.get("_npc_menu_active"):
            if "save_point" in current_room and current_room["save_point"]:
                statue_rect = current_room["save_point"]
            elif "statue" in current_room.get("objects", {}):
                statue_rect = current_room["objects"]["statue"]

        if statue_rect:
            current_room.setdefault("_statue_stage", 0)     
            current_room.setdefault("_statue_e_down", False)

            near_statue = player.rect.colliderect(statue_rect.inflate(60, 20))

            if near_statue:
                try:
                    font = pygame.font.Font(FONT_PATH, 18)
                except Exception:
                    font = pygame.font.SysFont(None, 18)
                e_surf = font.render("E", True, (255, 255, 255))
                e_bg = pygame.Surface((e_surf.get_width() + 8, e_surf.get_height() + 6), pygame.SRCALPHA)
                pygame.draw.rect(e_bg, (60, 60, 60, 220), e_bg.get_rect(), border_radius=4)
                pygame.draw.rect(e_bg, (220, 220, 220), e_bg.get_rect(), 1, border_radius=4)
                e_bg.blit(e_surf, (4, 3))

                e_x = statue_rect.centerx - cam[0] + offset_x - e_bg.get_width() // 2
                e_y = statue_rect.top - cam[1] + offset_y - e_bg.get_height() - 10
                e_x = max(4, min(e_x, SCREEN_WIDTH - e_bg.get_width() - 4))
                e_y = max(4, min(e_y, SCREEN_HEIGHT - e_bg.get_height() - 4))
                screen.blit(e_bg, (e_x, e_y))

                keys = pygame.key.get_pressed()
                if keys[pygame.K_e]:
                    if not current_room["_statue_e_down"]:
                        play_sfx("E_Click.mp3", 0.7)
                        if current_room["_statue_stage"] == 0:
                            current_room["_statue_stage"] = 1
                        elif current_room["_statue_stage"] == 1:
                            current_room["_statue_stage"] = 2
                        elif current_room["_statue_stage"] == 2:
                            # perform save
                            saved = load_local_slot(SELECTED_SAVE_SLOT) or {}
                            saved.update({
                                "pos_x": player.rect.x,
                                "pos_y": player.rect.y,
                                "shard_count": getattr(player, "shard_count", 0),
                                "runes": getattr(player, "runes", []),
                                "bosses_defeated": player.bosses_defeated,
                                "hp": getattr(player, "hp", None),
                                "max_hp": getattr(player, "max_hp", None),
                                "timestamp": datetime.now().isoformat(),
                            })

                            save_local_slot(SELECTED_SAVE_SLOT, saved)
                            _try_sync_to_backend(saved)
                            play_save_chime()
                            statue_saved = True
                            save_flash_start = pygame.time.get_ticks()
                            current_room["_statue_stage"] = 0
                        current_room["_statue_e_down"] = True
                else:
                    current_room["_statue_e_down"] = False

                if current_room["_statue_stage"] in (1, 2):
                    dialog_lines = {
                        1: "A tall statue of a lost hero.",
                        2: "Would you like to save?",
                    }
                    msg = dialog_lines[current_room["_statue_stage"]]
                    try:
                        fnt = pygame.font.Font(FONT_PATH, 18)
                    except Exception:
                        fnt = pygame.font.SysFont(None, 18)
                    surf = fnt.render(msg, True, (255, 255, 255))
                    box_w, box_h = surf.get_width() + 24, surf.get_height() + 16
                    bx = statue_rect.centerx - cam[0] + offset_x - box_w // 2
                    by = statue_rect.top - cam[1] + offset_y - box_h - 40
                    bx = max(6, min(bx, SCREEN_WIDTH - box_w - 6))
                    by = max(6, min(by, SCREEN_HEIGHT - box_h - 6))
                    bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
                    bg.fill((0, 0, 0, 180))
                    screen.blit(bg, (bx, by))
                    pygame.draw.rect(screen, (180, 150, 60), (bx, by, box_w, box_h), 2)
                    screen.blit(surf, (bx + 12, by + 8))
            else:
                current_room["_statue_stage"] = 0
                current_room["_statue_e_down"] = False

        # UI overlays
        if statue_saved or (save_flash_start and pygame.time.get_ticks() - save_flash_start < save_flash_duration):
            elapsed = pygame.time.get_ticks() - save_flash_start
            alpha = 255 if elapsed <= 400 else int(255 * (1.0 - min(1.0, (elapsed - 400) / (save_flash_duration - 400))))
            try:
                font = pygame.font.Font(FONT_PATH, 22)
            except Exception:
                font = pygame.font.SysFont(None, 22)
            msg = font.render("Game Saved!", True, (160, 255, 160))
            box = msg.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 40))
            bg = pygame.Surface((box.width + 36, box.height + 18), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 160))
            bg.set_alpha(alpha)
            screen.blit(bg, (box.x - 18, box.y - 9))
            msg_surf = msg.copy()
            msg_surf.set_alpha(alpha)
            screen.blit(msg_surf, box)



        # Sanctuary Shrine Modal (rendered as topmost overlay over ALL entities)
        if current_room.get("name") == "SaveRoom" and current_room.get("_npc_menu_active"):
            _draw_npc_rune_menu(screen, current_room, cam_offset=(cam[0]-offset_x, cam[1]-offset_y), save_slot=SELECTED_SAVE_SLOT)

        pygame.display.flip()
    pygame.quit()

if __name__ == "__main__":
    play()
