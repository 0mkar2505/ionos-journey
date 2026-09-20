import inspect
import sys
import os
import json
import math
import time
from datetime import datetime
import pygame
from pygame.locals import *
import textwrap

from .settings import ASSETS_PATH, FONT_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FPS, ROOM_COLOR_DEFAULT, play_sfx
from .player import Player
from .battle_system import (
    MASTER_PLAYER_MOVES,
    RUNE_TO_UNLOCKED_MOVES,
    get_unlocked_move_ids,
    get_equipped_move_ids,
    save_equipped_moves,
    SIN_HIERARCHY_INFO,
    TYPE_COLORS,
    TYPE_CHART,
)
from .Combat import BOSS_ORDER

try:
    from . import backend_client
except Exception:
    backend_client = None

# ---------- Save message state ----------
_SAVE_MSG = ""            
_SAVE_MSG_UTC = 0         
_SAVE_MSG_MS = 1500       
SELECTED_SAVE_SLOT = 1

def _show_temp_popup(screen, clock, text, duration_ms=1300, font_size=18):
    """
    Small centered popup for a short duration.
    """
    try:
        from .settings import FONT_PATH
        f = pygame.font.Font(FONT_PATH, font_size)
    except Exception:
        f = pygame.font.SysFont(None, font_size)
    surf = f.render(text, True, (240,240,240))
    bg = pygame.Surface((surf.get_width()+20, surf.get_height()+16), pygame.SRCALPHA)
    bg.fill((30,30,40,220))
    bg.blit(surf, (10,8))
    cx = screen.get_width()//2 - bg.get_width()//2
    cy = screen.get_height()//2 - bg.get_height()//2
    t_end = pygame.time.get_ticks() + duration_ms
    while pygame.time.get_ticks() < t_end:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); raise SystemExit
        screen.blit(bg, (cx, cy))
        pygame.display.flip()
        clock.tick(60)

def set_save_message(msg="Game Saved", duration_ms=None):
    """Call this when the game is saved to show an on-screen message."""
    global _SAVE_MSG, _SAVE_MSG_UTC, _SAVE_MSG_MS
    if duration_ms is not None:
        _SAVE_MSG_MS = int(duration_ms)
    _SAVE_MSG = str(msg)
    _SAVE_MSG_UTC = pygame.time.get_ticks() + _SAVE_MSG_MS

def draw_save_message(screen, font):
    """Call every frame (in draw path) to render the active save message."""
    global _SAVE_MSG, _SAVE_MSG_UTC
    if not _SAVE_MSG:
        return
    now = pygame.time.get_ticks()
    if now > _SAVE_MSG_UTC:
        # expired
        _SAVE_MSG = ""
        return
    w, h = screen.get_size()
    txt = font.render(_SAVE_MSG, True, (255,255,255))
    pad = 12
    rect = txt.get_rect(center=(w // 2, 60))
    bg = pygame.Rect(rect.left - pad, rect.top - pad, rect.width + pad*2, rect.height + pad*2)
    pygame.draw.rect(screen, (0,0,0), bg, border_radius=6)
    pygame.draw.rect(screen, (200,50,50), bg, width=2, border_radius=6)
    # text shadow
    screen.blit(font.render(_SAVE_MSG, True, (0,0,0)), (rect.x + 2, rect.y + 2))
    screen.blit(txt, rect)

def wrap_text(text, font, max_width):
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        test = cur + (" " if cur else "") + w
        if font.size(test)[0] <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
# -------------------- Utility helpers --------------------

def _coerce_color(c):
    if not c:
        return ROOM_COLOR_DEFAULT
    if isinstance(c, (tuple, list)) and len(c) >= 3:
        try:
            return (int(c[0]) & 255, int(c[1]) & 255, int(c[2]) & 255)
        except Exception:
            return ROOM_COLOR_DEFAULT
    try:
        col = pygame.Color(c)
        return (col.r, col.g, col.b)
    except Exception:
        return ROOM_COLOR_DEFAULT


def load_spritesheet(path, frame_w, frame_h):
    """Load a spritesheet and return list of frames (surfaces)."""
    if not path or not os.path.exists(path):
        return []
    img = pygame.image.load(path).convert_alpha()
    sw, sh = img.get_size()
    frames = []
    for y in range(0, sh, frame_h):
        for x in range(0, sw, frame_w):
            try:
                frames.append(img.subsurface(pygame.Rect(x, y, frame_w, frame_h)).copy())
            except Exception:
                pass
    return frames


def scale_frames(frames, scale):
    if not frames or scale == 1:
        return frames
    out = []
    for f in frames:
        try:
            w, h = f.get_size()
            nw = max(1, int(round(w * scale)))
            nh = max(1, int(round(h * scale)))
            out.append(pygame.transform.scale(f, (nw, nh)))
        except Exception:
            out.append(f)
    return out

# -------------------- Layouts --------------------
MAP_W = SCREEN_WIDTH
MAP_H = SCREEN_HEIGHT
FLOOR_H = 64

SAVE_ROOM_LAYOUT = {
    "name": "SaveRoom",
    "map_width_px": MAP_W,
    "map_height_px": MAP_H,
    "tile_width": 32,
    "tile_height": 32,
    "collisions": [pygame.Rect(0, MAP_H - FLOOR_H, MAP_W, FLOOR_H)],
    "objects": {
        "spawn": pygame.Rect(96, MAP_H - FLOOR_H - 32, 32, 32),
        "statue": pygame.Rect((MAP_W - 128) // 2, MAP_H - FLOOR_H - 320, 128, 320),
        "npc": pygame.Rect(int(MAP_W * 0.66), MAP_H - FLOOR_H - 64, 32, 64),
    }
}

class NPC(pygame.sprite.Sprite):
    """
    Sanctuary NPC (The Weir Keeper).
    - If dialog has not been read, shows 'E: Talk' and advances line-by-line.
    - When all dialog is completed, dialog_finished becomes True.
    - Once dialog_finished is True, prompt becomes 'E: Sanctum Shrine'.
    - Pressing T allows re-reading lore anytime.
    - When the Sanctuary Shrine modal is open, dialogue is suppressed completely.
    """
    def __init__(self, x, y, spritesheet_path=None, frame_w=32, frame_h=32, dialog=None):
        super().__init__()
        frames = []
        if spritesheet_path and os.path.exists(spritesheet_path):
            frames = load_spritesheet(spritesheet_path, frame_w, frame_h)
        if not frames:
            surf = pygame.Surface((frame_w, frame_h), pygame.SRCALPHA)
            frames = [surf]
        self.frames = frames
        self.frame_index = 0
        self.frame_timer = 0
        self.frame_speed = 8
        self.image = self.frames[self.frame_index]
        self.rect = self.image.get_rect(midbottom=(x, y))
        self.dialog = dialog or ["Hello there."]
        self.show_dialog_prompt = False
        self._dialog_active = False
        self._dialog_index = 0
        self.dialog_finished = False
        self.rune_offer_mode = False
        self.suppress_draw = False

        try:
            self.font = pygame.font.Font(FONT_PATH, 14)
        except Exception:
            self.font = pygame.font.SysFont(None, 14)

    def update(self, dt):
        self.frame_timer += dt
        ms_per_frame = 1000 / max(1, self.frame_speed)
        while self.frame_timer >= ms_per_frame:
            self.frame_timer -= ms_per_frame
            self.frame_index = (self.frame_index + 1) % len(self.frames)
            self.image = self.frames[self.frame_index]

    def start_dialog(self):
        self._dialog_active = True
        self._dialog_index = 0

    def advance_dialog(self):
        if not self._dialog_active:
            return
        self._dialog_index += 1
        if self._dialog_index >= len(self.dialog):
            self._dialog_active = False
            self._dialog_index = 0
            self.dialog_finished = True

    def draw(self, surface, cam_offset=(0, 0)):
        ox, oy = cam_offset
        surface.blit(self.image, (self.rect.x - ox, self.rect.y - oy))

        # When the Sanctuary Shrine modal is open, do not render any dialogue or prompt!
        if getattr(self, "suppress_draw", False):
            return

        if self._dialog_active and self.dialog:
            raw_txt = self.dialog[self._dialog_index]
            is_prompt = (raw_txt == getattr(self, "_rune_prompt_marker", "<RUNE_PROMPT>"))
            display_txt = "A new Rune has been acquired." if is_prompt else raw_txt

            # Wrap dialogue text nicely
            max_line_w = 400
            words = display_txt.split(" ")
            lines = []
            cur_line = ""
            for w in words:
                test = (cur_line + " " + w).strip()
                if self.font.size(test)[0] > max_line_w:
                    if cur_line:
                        lines.append(cur_line)
                    cur_line = w
                else:
                    cur_line = test
            if cur_line:
                lines.append(cur_line)
            if not lines:
                lines = [display_txt]

            line_surfs = [self.font.render(l, True, (245, 245, 255)) for l in lines]
            content_w = max(s.get_width() for s in line_surfs)
            box_w = max(260, content_w + 32)
            box_h = sum(s.get_height() + 4 for s in line_surfs) + 36

            bx = self.rect.centerx - ox - box_w // 2
            by = self.rect.top - oy - box_h - 10
            bx = max(16, min(bx, SCREEN_WIDTH - box_w - 16))
            by = max(16, min(by, SCREEN_HEIGHT - box_h - 16))

            bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            bg.fill((16, 20, 32, 240))
            surface.blit(bg, (bx, by))
            pygame.draw.rect(surface, (200, 165, 70), (bx, by, box_w, box_h), width=2, border_radius=8)

            cy = by + 12
            for s in line_surfs:
                surface.blit(s, (bx + 16, cy))
                cy += s.get_height() + 4

            # Bottom advance indicator
            try:
                f_sub = pygame.font.Font(FONT_PATH, 11)
            except Exception:
                f_sub = pygame.font.SysFont(None, 11)
            is_last = (self._dialog_index >= len(self.dialog) - 1)
            hint_txt = "[E] Finish & Open Shrine ▼" if is_last else "[E] Continue ▼"
            h_surf = f_sub.render(hint_txt, True, (255, 215, 80))
            surface.blit(h_surf, (bx + box_w - h_surf.get_width() - 12, by + box_h - 18))

        elif self.show_dialog_prompt:
            # Show interaction prompt above NPC
            prompt_text = "E: Sanctum Shrine" if getattr(self, "dialog_finished", False) else "E: Talk"
            try:
                f_p = pygame.font.Font(FONT_PATH, 13)
            except Exception:
                f_p = pygame.font.SysFont(None, 13)
            p_surf = f_p.render(prompt_text, True, (255, 235, 140))
            p_bg = pygame.Surface((p_surf.get_width() + 16, p_surf.get_height() + 8), pygame.SRCALPHA)
            pygame.draw.rect(p_bg, (20, 24, 38, 230), p_bg.get_rect(), border_radius=6)
            pygame.draw.rect(p_bg, (255, 215, 80), p_bg.get_rect(), 1, border_radius=6)
            p_bg.blit(p_surf, (8, 4))
            px = self.rect.centerx - ox - p_bg.get_width() // 2
            py = self.rect.top - oy - p_bg.get_height() - 8
            surface.blit(p_bg, (px, py))



def get_boss_count(saved_state):
    """Return integer number of bosses defeated from save or 0 fallback."""
    if not saved_state:
        return 0
    bd = saved_state.get("bosses_defeated", [])
    try:
        return int(len(bd))
    except Exception:
        return 0


# -------------------- Progression: NPC dialog  by boss count --------------------

NPC_DIALOG_BY_BOSSCOUNT = {
    0: [
        "Oh a traveller?",
        "...hmm",
        "Ah it seems you are seeking vengence?",
        "Well I cant help you with that..",
        "Though what I can offer is shetler and guidance..",
        "That Statue there albeit old still holds power..",
        "You can rest here until your mind is clear.",
        "Though i must say..",
        "If its vengeance you desire, you will need more than rage alone...",
        "Learn to *Defend* — for it can turn an *Attack* into your advantage.",
        "Master the *Feint* — it deceives those who choose to *Defend*.",
        "And never forget — an *Attack* cuts through the guise of a *Feint*.",
        "Good luck traveller.",
    ],
    1: [
        "Impressive — the sloth sin has been conquered.",
        "You are stronger than you look.",
        "Keep moving forward and prepare for a tougher fight.",
        "Greed is next, and it won't be easy.",
        "I wish you luck.",
        "Oh Traveller wait..",
        "Is that a rune??",
        "Ah I see you seem to have *ahem*",
        "borrowed *ahem* Sloth's Rune",
        "Well Talk to me once you get more..",
        
    ],
    2: [
        "You've bested the Greed sin, well done.",
        "And you got *borrowed* his rune too..",
        "Do not falter now Gluttony awaits...",
        "I believe in you, traveller.",
        "Ill hold onto your spare Rune",
    ],
    3: [
        "AHA you defeated that monstrous slime.",
        "It seems Lust is up next.",
        "Do not give in to temptation..",
        "oh... another rune?",
        "Traveller this borrowing..",
        "Isn't it a bit excessive...",
    ],
    4: [
        "Lust has been conquered.",
        "Only a few remain.",
        "Wrath awaits you.",
        "Stay calm and focused.",
        "hm? ANOTHER RUNE!!",
    ],
    5: [
        "Wrath is no more.",
        "..and you seem to have gotten his rune",
        "Only two remain.",
        "The path is almost clear.",
        "The Sin of Pride is next. Stay strong.",

    ],
    6: [
        "Pride has Fallen.",
        "and you borrowed another rune *sigh*",
        "Only one remains.",
        "The Sin of Envy is the final challenge.",
        "May the force be with you.",
    ],
}


# Shard placement presets by stage (stage == boss_count)
SHARD_LAYOUTS_BY_STAGE = {
    0: [  # Sloth shards — spread near floor
        (150,  MAP_H - FLOOR_H - 16),
        (300,  MAP_H - FLOOR_H - 16),
        (450,  MAP_H - FLOOR_H - 16),
        (600,  MAP_H - FLOOR_H - 16),
    ],
    1: [  # Pride shards
        (200, MAP_H - FLOOR_H - 80),
        (360, MAP_H - FLOOR_H - 120),
        (520, MAP_H - FLOOR_H - 80),
    ],
    2: [  # Wrath shards
        (220, MAP_H - FLOOR_H - 16),
        (660, MAP_H - FLOOR_H - 16),
    ],
    3: [  # Envy
        (MAP_W // 2 - 40, MAP_H - FLOOR_H - 120),
        (MAP_W // 2 + 40, MAP_H - FLOOR_H - 120),
    ],
    4: [  # Gluttony
        (180, MAP_H - FLOOR_H - 16),
        (360, MAP_H - FLOOR_H - 16),
        (540, MAP_H - FLOOR_H - 16),
    ],
    5: [  # Lust
        (300, MAP_H - FLOOR_H - 80),
        (480, MAP_H - FLOOR_H - 80),
    ],
    6: [  # Greed (final shards before final room)
        (MAP_W // 2 - 80, MAP_H - FLOOR_H - 16),
        (MAP_W // 2, MAP_H - FLOOR_H - 16),
        (MAP_W // 2 + 80, MAP_H - FLOOR_H - 16),
    ],
}

def spawn_shards_for_stage(room, boss_count):
    """Populate room['shards'] with pygame.Rect objects for the stage corresponding to boss_count."""
    stage = int(max(0, min(boss_count, max(SHARD_LAYOUTS_BY_STAGE.keys()))))
    layout = SHARD_LAYOUTS_BY_STAGE.get(stage, [])
    shards = []
    for (sx, sy) in layout:
        # create a small 16x16 shard rect (y provided is top of shard)
        r = pygame.Rect(int(sx), int(sy), 16, 16)
        shards.append(r)
    room["shards"] = shards


def setup_save_room_npc_dialog(room, boss_count, saved=None):
    """Attach NPC dialog lines to the room (applied later to the NPC instance)."""
    lines = NPC_DIALOG_BY_BOSSCOUNT.get(boss_count,
                                        NPC_DIALOG_BY_BOSSCOUNT[max(NPC_DIALOG_BY_BOSSCOUNT.keys())])

    if saved and saved.get("last_obtained_rune"):
        lines = list(lines) + ["<RUNE_PROMPT>"]


    npc_inst = room.get("npc")
    if npc_inst:
        npc_inst.dialog = list(lines)
        if saved and saved.get("last_obtained_rune") and not saved.get("has_seen_rune_dialog", False):
            npc_inst.rune_offer_mode = True
            npc_inst._rune_prompt_marker = "<RUNE_PROMPT>"
    else:
        room["_npc_dialog_pending"] = list(lines)
        if saved and saved.get("last_obtained_rune") and not saved.get("has_seen_rune_dialog", False):
            room["_npc_rune_offer_pending"] = True
            room["_npc_rune_prompt_marker_pending"] = "<RUNE_PROMPT>"


# ============================================================
# Audio Helper
# ============================================================

def play_save_chime():
    """Plays a gentle save chime sound when the statue is used, using sfx_volume from options."""
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception:
        return

    # load options (safe fallback if function missing)
    try:
        opts = load_options()
        vol = float(opts.get("sfx_volume", 0.6))
    except Exception:
        vol = 0.6

    for path in [
        os.path.join(ASSETS_PATH, "Music", "save_chime.wav"),
        os.path.join(ASSETS_PATH, "Music", "save_chime.ogg"),
    ]:
        if os.path.exists(path):
            try:
                s = pygame.mixer.Sound(path)
                # clamp volume 0.0..1.0
                s.set_volume(max(0.0, min(1.0, vol)))
                s.play()
                break
            except Exception:
                continue


# -------------------- Save / Backend --------------------
LOCAL_SAVES_DIR = os.path.join(ASSETS_PATH, "saves")
os.makedirs(LOCAL_SAVES_DIR, exist_ok=True)

def _local_slot_path(slot):
    return os.path.join(LOCAL_SAVES_DIR, f"slot{int(slot)}.json")

def load_local_slot(slot):
    try:
        with open(_local_slot_path(slot), "r", encoding="utf-8") as fh:
            cur = json.load(fh)
            if not cur:
                return None
            return cur
    except Exception:
        return None

def save_local_slot(slot, data):
    try:
        with open(_local_slot_path(slot), "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        return True
    except Exception:
        return False

def _try_load_from_backend(slot):
    if backend_client is None:
        return None
    try:
        func = getattr(backend_client, "load_state")
        sig = inspect.signature(func)
        if "slot" in sig.parameters:
            return func(slot=slot)
        if len(sig.parameters) == 1:
            return func(slot)
        return func()
    except Exception:
        try:
            return backend_client.load_state()
        except Exception:
            return None

def _try_sync_to_backend(state):
    if backend_client is None:
        return False
    try:
        func = getattr(backend_client, "save_state", None)
        if not func:
            return False
        payload = {}
        if "shard_count" in state:
            payload["shard_count"] = state["shard_count"]
        if "bosses_defeated" in state:
            payload["bosses_defeated"] = state["bosses_defeated"]
        func(**payload)
        return True
    except Exception:
        return False

# -------------------- UI: pause + slot select --------------------

def pause_menu(screen, clock):
    try:
        title_font = pygame.font.Font(FONT_PATH, 32)
        small = pygame.font.Font(FONT_PATH, 18)
    except Exception:
        title_font = pygame.font.SysFont(None, 32)
        small = pygame.font.SysFont(None, 18)

    options = ["Resume", "Options", "Main Menu"]
    sel = 0
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 160))

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_r):
                    return "resume"
                if e.key == pygame.K_UP:
                    sel = (sel - 1) % len(options)
                if e.key == pygame.K_DOWN:
                    sel = (sel + 1) % len(options)
                if e.key == pygame.K_RETURN:
                    choice = options[sel]
                    if choice == "Resume":
                        return "resume"
                    elif choice == "Options":
                        try:
                            from .menu import show_options
                            show_options(screen)
                        except Exception:
                            pass
                    elif choice == "Main Menu":
                        return "main_menu"

        screen.blit(overlay, (0, 0))
        title = title_font.render("Paused", True, (255, 255, 255))
        screen.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 120)))

        total_h = len(options) * 56
        start_y = (SCREEN_HEIGHT - total_h) // 2
        for i, opt in enumerate(options):
            col = (255, 220, 120) if i == sel else (220, 220, 220)
            txt = title_font.render(opt, True, col)
            screen.blit(txt, txt.get_rect(center=(SCREEN_WIDTH // 2, start_y + i * 56 + 24)))

        hint = small.render("↑↓ to navigate • Enter select • Esc resume", True, (200, 200, 200))
        screen.blit(hint, hint.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 140)))
        pygame.display.flip()
        clock.tick(FPS)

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
        runes_list = local.get("runes", [])
        runes_count = len(runes_list) if isinstance(runes_list, (list, tuple)) else 0
        preview = {"shard_count": local.get("shard_count", 0),
                   "bosses_defeated": len(local.get("bosses_defeated", [])),
                   "runes_count": runes_count,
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
        runes_list = data.get("runes", [])
        runes_count = len(runes_list) if isinstance(runes_list, (list, tuple)) else 0
        preview = {"shard_count": data.get("shard_count", 0),
                   "bosses_defeated": len(data.get("bosses_defeated", [])),
                   "runes_count": runes_count,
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
        path = _local_slot_path(slot)
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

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
                        else:
                            actions = ["New Game", "Cancel"]
                        mode = "select_action"
                        selected_action = 0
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
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and mode == "select_slot":
                if hovered is not None:
                    selected_slot = hovered
                    final_slot = hovered
                    slot_has_data = previews[final_slot] is not None
                    if slot_has_data:
                        actions = ["Load Game", "Delete Save", "Cancel"]
                    else:
                        actions = ["New Game", "Cancel"]
                    mode = "select_action"
                    selected_action = 0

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
                    sc = p.get('shard_count', 0) if isinstance(p, dict) else 0
                    bd = p.get('bosses_defeated', 0) if isinstance(p, dict) else 0
                    rc = p.get('runes_count', 0) if isinstance(p, dict) else 0
                    s1 = small.render(f"Shards: {sc}", True, (210, 210, 210))
                    s2 = small.render(f"Bosses: {bd}", True, (210, 210, 210))
                    s3 = small.render(f"Runes: {rc}", True, (210, 210, 210))
                    screen.blit(s1, (r.x + 12, r.y + 50))
                    screen.blit(s2, (r.x + 12, r.y + 70))
                    screen.blit(s3, (r.x + 12, r.y + 90))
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

def show_intro_screen(screen, clock):
    """
    Show intro one sentence at a time with fade-in and a flashing prompt.
    Press E/Space/Enter to advance at any time (even before the prompt appears).
    """
    try:
        base_font = pygame.font.Font(FONT_PATH, 28)
        prompt_font = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        base_font = pygame.font.SysFont(None, 28)
        prompt_font = pygame.font.SysFont(None, 16)

    raw_lines = [
        "In a land devoured by darkness...",
        "A cursed castle rises from the ash of fallen kingdoms.",
        "Within its walls dwell the Seven Deadly Sins — each a twisted guardian of corruption.",
        "One knight remains.",
        "No banners. No glory. Only purpose.",
        "Steel in hand, and vengeance in heart...",
        "He ascends."
    ]

    # timings (ms)
    FADE_IN_MS = 550
    DISPLAY_MS = 2200
    FADE_OUT_MS = 400
    PROMPT_DELAY_MS = 300    
    PROMPT_BLINK_MS = 520   
    FPS_TARGET = globals().get("FPS", 60)

    wrap_px = int(SCREEN_WIDTH * 0.75)
    sample_w = base_font.size("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")[0] / 52 or 8
    max_chars = max(20, int(wrap_px / max(1, sample_w)))
    wrapped_blocks = [textwrap.wrap(s, width=max_chars) for s in raw_lines]

    def render_block_surface(lines_block):
        """Return surface, rect for a block of wrapped lines."""
        line_surfs = [base_font.render(l, True, (255, 255, 255)) for l in lines_block]
        if not line_surfs:
            line_surfs = [base_font.render("", True, (255,255,255))]
        width = max(s.get_width() for s in line_surfs)
        height = sum(s.get_height() for s in line_surfs) + (len(line_surfs) - 1) * 6
        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        y = 0
        for s in line_surfs:
            surf.blit(s, (0, y))
            y += s.get_height() + 6
        rect = surf.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2))
        return surf, rect

    blocks = [render_block_surface(b) for b in wrapped_blocks]

    idx = 0
    while idx < len(blocks):
        block_surf, block_rect = blocks[idx]
        start_ts = pygame.time.get_ticks()
        display_start = None
        finished_display = False
        alpha = 0

        while True:
            dt = clock.tick(FPS_TARGET)
            now = pygame.time.get_ticks()

            skip_pressed = False
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit()
                    raise SystemExit()
                if ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_e, pygame.K_SPACE, pygame.K_RETURN):
                        skip_pressed = True

            elapsed = now - start_ts
            if skip_pressed:
                if elapsed < FADE_IN_MS:
                    alpha = 255
                    display_start = now
                    finished_display = True  
                else:
                    
                    finished_display = True
                    display_start = now - DISPLAY_MS  
            else:
                if elapsed < FADE_IN_MS:
                    alpha = int(255 * (elapsed / FADE_IN_MS))
                else:
                    alpha = 255
                    if not finished_display:
                        display_start = now
                        finished_display = True

            screen.fill((0, 0, 0))
            temp = pygame.Surface(block_surf.get_size(), pygame.SRCALPHA)
            temp.blit(block_surf, (0, 0))
            temp.set_alpha(alpha)
            screen.blit(temp, block_rect.topleft)

            show_prompt = False
            if finished_display and display_start is not None:
                if now - display_start >= PROMPT_DELAY_MS:
                    cycle = ((now - display_start) // PROMPT_BLINK_MS) % 2
                    show_prompt = (cycle == 0)

            if show_prompt:
                hint = "Press E / Space to continue"
                hint_surf = prompt_font.render(hint, True, (200, 200, 200))
                hint_shadow = prompt_font.render(hint, True, (0, 0, 0))
                hx = SCREEN_WIDTH // 2
                hy = block_rect.bottom + 36
                hrect = hint_surf.get_rect(center=(hx, hy))
                screen.blit(hint_shadow, (hrect.x + 1, hrect.y + 1))
                screen.blit(hint_surf, hrect)

            pygame.display.flip()


            if skip_pressed and finished_display:
                break

            if finished_display and (now - (display_start or now) >= DISPLAY_MS):
                break

        idx += 1

    end_start = pygame.time.get_ticks()
    while True:
        dt = clock.tick(FPS_TARGET)
        now = pygame.time.get_ticks()
        t = now - end_start
        if t >= FADE_OUT_MS:
            screen.fill((0,0,0))
            pygame.display.flip()
            break
        pct = 1.0 - (t / FADE_OUT_MS)
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        overlay.fill((0,0,0))
        overlay.set_alpha(int((1.0 - pct) * 255))
        screen.fill((0,0,0))
        screen.blit(overlay, (0,0))
        pygame.display.flip()

    pygame.time.delay(120)
    return

def show_transition_screen(screen, clock, title_lines, prompt="E to continue", font_size_title=28):
    try:
        from .settings import FONT_PATH
        title_font = pygame.font.Font(FONT_PATH, font_size_title)
        small_font = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        title_font = pygame.font.SysFont(None, font_size_title)
        small_font = pygame.font.SysFont(None, 16)

    maxw = 0
    surfs = []
    for l in title_lines:
        s = title_font.render(l, True, (240,240,240))
        surfs.append(s)
        maxw = max(maxw, s.get_width())
    total_h = sum(s.get_height() for s in surfs) + 12*(len(surfs)-1)

    block = pygame.Surface((maxw+40, total_h+40), pygame.SRCALPHA)
    block.fill((12,12,20,230))
    y = 20
    for s in surfs:
        block.blit(s, ((block.get_width()-s.get_width())//2, y))
        y += s.get_height() + 12

    waiting = True
    while waiting:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); raise SystemExit
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE):
                waiting = False
        screen.fill((0,0,0))
        screen.blit(block, (screen.get_width()//2 - block.get_width()//2, screen.get_height()//2 - block.get_height()//2))
        
        p = small_font.render(prompt, True, (200,200,200))
        screen.blit(p, (screen.get_width()//2 - p.get_width()//2, screen.get_height() - 80))
        pygame.display.flip()
        clock.tick(60)

def show_boss_intro(screen, clock, boss_name, lines):
    """
    lines: list of strings (short paragraphs). Shows each paragraph centered
    on a black screen, fade-in, and advance on E/Space/Enter.
    """
    try:
        base_font = pygame.font.Font(FONT_PATH, 26)
        prompt_font = pygame.font.Font(FONT_PATH, 14)
    except Exception:
        base_font = pygame.font.SysFont(None, 26)
        prompt_font = pygame.font.SysFont(None, 14)


    wrap_px = int(screen.get_width() * 0.75)
    sample_w = base_font.size("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")[0] / 52 or 8
    max_chars = max(20, int(wrap_px / max(1, sample_w)))

    blocks = [textwrap.wrap(s, width=max_chars) for s in lines]


    for block in blocks:

        line_surfs = [base_font.render(l, True, (255,255,255)) for l in block] or [base_font.render("", True, (255,255,255))]
        total_h = sum(s.get_height() for s in line_surfs) + (len(line_surfs)-1)*6
        block_surf = pygame.Surface((screen.get_width(), total_h), pygame.SRCALPHA)
        y = 0
        for s in line_surfs:
            block_surf.blit(s, (screen.get_width()//2 - s.get_width()//2, y))
            y += s.get_height() + 6


        fade_steps = 12
        for i in range(fade_steps):
            alpha = int(255 * (i+1) / fade_steps)
            screen.fill((0,0,0))
            tmp = block_surf.copy()
            tmp.set_alpha(alpha)
            screen.blit(tmp, (0, screen.get_height()//2 - total_h//2))

            pygame.display.flip()
            clock.tick(60)


        waiting = True
        while waiting:
            clock.tick(60)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); raise SystemExit
                if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE):
                    waiting = False

            screen.fill((0,0,0))
            screen.blit(block_surf, (0, screen.get_height()//2 - total_h//2))

            prompt_text = "E to next  —  SPACE to skip"
            prompt_surface = prompt_font.render(prompt_text, True, (200, 200, 200))
            blink = int(time.time() * 2) % 2  
            if blink:
                screen.blit(
                    prompt_surface,
                    (
                        screen.get_width() // 2 - prompt_surface.get_width() // 2,
                        screen.get_height() - 60,
                    ),
                )
            pygame.display.flip()

# ============================================================
# Options persistence (simple)
# ============================================================

OPTIONS_PATH = os.path.join(LOCAL_SAVES_DIR, "options.json")
DEFAULT_OPTIONS = {
    "music_volume": 0.6,
    "sfx_volume": 0.6,
    "show_debug": False,
    "fullscreen": False,
}

def load_options():
    try:
        if os.path.exists(OPTIONS_PATH):
            with open(OPTIONS_PATH, "r", encoding="utf-8") as fh:
                opts = json.load(fh)
                for k,v in DEFAULT_OPTIONS.items():
                    if k not in opts:
                        opts[k] = v
                return opts
    except Exception:
        pass
    return DEFAULT_OPTIONS.copy()

def save_options(opts):
    try:
        with open(OPTIONS_PATH, "w", encoding="utf-8") as fh:
            json.dump(opts, fh, indent=2)
            return True
    except Exception:
        return False

# ============================================================
# Debug helpers
# ============================================================

def on_shard_collected(player, room, save_slot=None):
    """Debug function to collect all shards in the room."""
    if not room.get("shards"):
        return
    for shard in room["shards"][:]:
        player.shard_count = getattr(player, "shard_count", 0) + 1
        room["shards"].remove(shard)
        # optional sfx
        try:
            from .settings import play_sfx
            play_sfx("collect_shard.wav", 0.6)
        except Exception:
            pass
        # persist shard_count
        try:
            slot = save_slot or SELECTED_SAVE_SLOT
            cur = load_local_slot(slot) or {}
            cur["shard_count"] = player.shard_count
            save_local_slot(slot, cur)
        except Exception:
            pass

# ---------- Boss door: extreme bottom-right fixed position ----------

from .settings import SCREEN_WIDTH, SCREEN_HEIGHT


DOOR_W, DOOR_H = 48, 160
door_x = SCREEN_WIDTH - DOOR_W - 8
door_y = SCREEN_HEIGHT - FLOOR_H - DOOR_H + 55  
BOSS_DOOR_RECT = pygame.Rect(door_x, door_y, DOOR_W, DOOR_H)
_BOSS_TRIGGER_COOLDOWN_MS = 1200  


BOSS_DOOR_WORLD = pygame.Rect(SCREEN_WIDTH - 24, SCREEN_HEIGHT - 24, 8, 8)

def _draw_boss_door_placeholder_outlined(screen):
    """
    Renders an atmospheric gothic archway portal leading to the boss chamber,
    complete with stone pillars, pulsing runic energy, and an animated prompt.
    """
    r = BOSS_DOOR_RECT
    t = pygame.time.get_ticks() / 1000.0

    # Portal energy glow color based on sine cycle or boss aura
    pulse = 0.5 + 0.5 * math.sin(t * 3.0)
    glow_alpha = int(140 + 70 * pulse)

    # 1. Dark background aperture
    aperture_rect = r.inflate(-8, -12)
    aperture = pygame.Surface((aperture_rect.width, aperture_rect.height), pygame.SRCALPHA)
    aperture.fill((12, 10, 18))

    # Inner swirling cosmic glow
    vortex_surf = pygame.Surface((aperture_rect.width, aperture_rect.height), pygame.SRCALPHA)
    vortex_color = (180, 40, 60)  # Runic fiery crimson
    vortex_surf.fill((*vortex_color, glow_alpha // 2))

    # Pulsing core beam
    core_w = max(4, int(aperture_rect.width * (0.35 + 0.25 * pulse)))
    core_rect = pygame.Rect((aperture_rect.width - core_w) // 2, 4, core_w, aperture_rect.height - 8)
    pygame.draw.rect(vortex_surf, (255, 200, 150, glow_alpha), core_rect, border_radius=core_w // 2)

    aperture.blit(vortex_surf, (0, 0))
    screen.blit(aperture, (aperture_rect.x, aperture_rect.y))

    # 2. Stone Arch Structure
    pillar_w = 7
    # Left & Right stone pillars
    left_pillar = pygame.Rect(r.left, r.top + 8, pillar_w, r.height - 8)
    right_pillar = pygame.Rect(r.right - pillar_w, r.top + 8, pillar_w, r.height - 8)
    arch_header = pygame.Rect(r.left, r.top, r.width, 14)
    arch_keystone = pygame.Rect(r.centerx - 6, r.top - 3, 12, 12)

    pillar_color = (65, 60, 70)
    pillar_highlight = (110, 105, 120)
    pillar_shadow = (25, 22, 30)

    for p in (left_pillar, right_pillar):
        pygame.draw.rect(screen, pillar_color, p)
        pygame.draw.line(screen, pillar_highlight, (p.left, p.top), (p.left, p.bottom), 1)
        pygame.draw.line(screen, pillar_shadow, (p.right - 1, p.top), (p.right - 1, p.bottom), 1)

    # Arch header & keystone
    pygame.draw.rect(screen, pillar_color, arch_header, border_radius=3)
    pygame.draw.rect(screen, pillar_highlight, arch_header, 1, border_radius=3)
    pygame.draw.rect(screen, (90, 80, 100), arch_keystone)
    pygame.draw.rect(screen, (220, 180, 80), arch_keystone, 1)

    # 3. Floating Interaction Prompt with smooth bobbing
    bob_y = int(math.sin(t * 4.0) * 4)
    try:
        f = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        f = pygame.font.SysFont(None, 16)
    e_surf = f.render("E", True, (255, 255, 255))
    e_bg = pygame.Surface((e_surf.get_width() + 10, e_surf.get_height() + 6), pygame.SRCALPHA)
    pygame.draw.rect(e_bg, (40, 30, 45, 230), e_bg.get_rect(), border_radius=4)
    pygame.draw.rect(e_bg, (240, 180, 70), e_bg.get_rect(), 1, border_radius=4)
    e_bg.blit(e_surf, (5, 3))
    e_x = r.centerx - e_bg.get_width() // 2
    e_y = r.top - e_bg.get_height() - 14 + bob_y
    screen.blit(e_bg, (e_x, e_y))


# --- Clamp player inside the visible screen so they cannot go off-screen ---

def _clamp_player_to_screen(player):
    """
    Ensures player.rect does not leave the screen rectangle.
    If you have room-specific floor Y, replace SCREEN_HEIGHT with that floor limit.
    """
    # left / right
    if player.rect.left < 0:
        player.rect.left = 0
    if player.rect.right > SCREEN_WIDTH:
        player.rect.right = SCREEN_WIDTH
    # top / bottom
    if player.rect.top < 0:
        player.rect.top = 0
    # keep player's feet inside screen; if you have a room floor Y replace SCREEN_HEIGHT with floor_y
    if player.rect.bottom > SCREEN_HEIGHT:
        player.rect.bottom = SCREEN_HEIGHT

def update_save_room(current_room, player, dt, keys, save_slot, screen=None, clock=None):
    """
    Handles save room logic updates each frame:
    - NPC dialog and proximity checks
    - Save statue interactions
    - Shards pickup
    - Player clamping
    Returns the possibly updated room (for transitions).
    """
    # Update NPC dialog based on current save state (in case player defeated a boss and returned)
    try:
        saved = load_local_slot(save_slot) or {}
        boss_count = get_boss_count(saved)
        setup_save_room_npc_dialog(current_room, boss_count, saved)
    except Exception:
        pass

    # NPC update and proximity
    npc = current_room.get("npc")
    if npc:
        npc.update(dt)
        proximity_rect = npc.rect.inflate(60, 20)
        if player.rect.colliderect(proximity_rect) and not current_room.get("_npc_menu_active"):
            npc.show_dialog_prompt = True
        else:
            npc.show_dialog_prompt = False

    # --- NPC interaction: new-rune notice + rune-inventory UI (E to open) -------------

    current_room.setdefault("_npc_menu_active", False)        
    current_room.setdefault("_npc_menu_index", 0)             
    current_room.setdefault("_npc_seen_last_rune", False)     

    npc = current_room.get("npc")
    try:
        saved = load_local_slot(save_slot) or {}
    except Exception:
        saved = {}

    try:
        saved = load_local_slot(save_slot) or {}
    except Exception:
        saved = {}

    try:
        if not current_room.get("_show_rune_prompt_post_dialog", False):
            npc_obj = current_room.get("npc")
            if npc_obj:
                if (not getattr(npc_obj, "_dialog_active", False)
                        and (load_local_slot(save_slot) or {}).get("last_obtained_rune")
                        and not current_room.get("_npc_seen_last_rune", False)):
                    current_room["_show_rune_prompt_post_dialog"] = True
                    current_room["_npc_seen_last_rune"] = True
                    current_room["_last_obtained_rune_id"] = (load_local_slot(save_slot) or {}).get("last_obtained_rune")
    except Exception:
        pass
    if npc:
        proximity_rect = npc.rect.inflate(70, 30)
        near_npc = player.rect.colliderect(proximity_rect)
        npc.show_dialog_prompt = near_npc and not current_room.get("_npc_menu_active")
        npc.suppress_draw = current_room.get("_npc_menu_active", False)

        # Allow shortcuts M, R, H only if dialog is finished and menu not open
        if near_npc and getattr(npc, "dialog_finished", False) and not current_room.get("_npc_menu_active"):
            if keys[pygame.K_m]:
                current_room["_npc_menu_active"] = True
                current_room["_npc_menu_tab"] = 0
                play_sfx("E_Click.mp3", 0.7)
            elif keys[pygame.K_r]:
                current_room["_npc_menu_active"] = True
                current_room["_npc_menu_tab"] = 1
                play_sfx("E_Click.mp3", 0.7)
            elif keys[pygame.K_h]:
                current_room["_npc_menu_active"] = True
                current_room["_npc_menu_tab"] = 2
                play_sfx("E_Click.mp3", 0.7)

    # --- Sanctuary Shrine Interactive Menu Logic ---
    if current_room.get("_npc_menu_active"):
        current_room.setdefault("_npc_menu_tab", 0)    # 0: Moves, 1: Runes, 2: Sin Hierarchy, 3: Lore
        current_room.setdefault("_npc_pane", 0)        # 0: Equipped Slots, 1: Grimoire Catalog
        current_room.setdefault("_npc_slot_idx", 0)    # 0..3
        current_room.setdefault("_npc_catalog_idx", 0) # 0..len(unlocked)-1
        current_room.setdefault("_npc_rune_idx", 0)    # 0..6

        # 1. Tab Switching (1, 2, 3, 4 or TAB)
        if keys[pygame.K_1]:
            current_room["_npc_menu_tab"] = 0
        elif keys[pygame.K_2]:
            current_room["_npc_menu_tab"] = 1
        elif keys[pygame.K_3]:
            current_room["_npc_menu_tab"] = 2
        elif keys[pygame.K_4]:
            current_room["_npc_menu_tab"] = 3

        if keys[pygame.K_TAB]:
            if not current_room.get("_npc_tab_down", False):
                current_room["_npc_tab_down"] = True
                current_room["_npc_menu_tab"] = (current_room["_npc_menu_tab"] + 1) % 4
                play_sfx("E_Click.mp3", 0.5)
        else:
            current_room["_npc_tab_down"] = False

        # 2. Close Menu (ESC or E handled here if keys pressed)
        if keys[pygame.K_ESCAPE]:
            if not current_room.get("_npc_esc_down", False):
                current_room["_npc_esc_down"] = True
                current_room["_npc_menu_active"] = False
                play_sfx("E_Click.mp3", 0.5)
        else:
            current_room["_npc_esc_down"] = False

        # 3. Tab 0: Moveset Grimoire Navigation & Equipping
        if current_room["_npc_menu_tab"] == 0:
            unlocked = get_unlocked_move_ids(saved)
            equipped = get_equipped_move_ids(saved)

            # Left / Right switches between Equipped Slots (0) and Grimoire (1)
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                if not current_room.get("_npc_lr_down", False):
                    current_room["_npc_lr_down"] = True
                    current_room["_npc_pane"] = 0
                    play_sfx("E_Click.mp3", 0.4)
            elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                if not current_room.get("_npc_lr_down", False):
                    current_room["_npc_lr_down"] = True
                    current_room["_npc_pane"] = 1
                    play_sfx("E_Click.mp3", 0.4)
            else:
                current_room["_npc_lr_down"] = False

            # Up / Down navigates within active pane
            if keys[pygame.K_UP] or keys[pygame.K_w]:
                if not current_room.get("_npc_ud_down", False):
                    current_room["_npc_ud_down"] = True
                    if current_room["_npc_pane"] == 0:
                        current_room["_npc_slot_idx"] = max(0, current_room["_npc_slot_idx"] - 1)
                    else:
                        current_room["_npc_catalog_idx"] = max(0, current_room["_npc_catalog_idx"] - 1)
                    play_sfx("E_Click.mp3", 0.3)
            elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
                if not current_room.get("_npc_ud_down", False):
                    current_room["_npc_ud_down"] = True
                    if current_room["_npc_pane"] == 0:
                        current_room["_npc_slot_idx"] = min(3, current_room["_npc_slot_idx"] + 1)
                    else:
                        current_room["_npc_catalog_idx"] = min(len(unlocked) - 1, current_room["_npc_catalog_idx"] + 1)
                    play_sfx("E_Click.mp3", 0.3)
            else:
                current_room["_npc_ud_down"] = False

            # Enter / Space equips or swaps selected move into targeted active slot
            if keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER] or keys[pygame.K_SPACE]:
                if not current_room.get("_npc_confirm_down", False):
                    current_room["_npc_confirm_down"] = True
                    if current_room["_npc_pane"] == 1 and unlocked:
                        chosen_mid = unlocked[current_room["_npc_catalog_idx"] % len(unlocked)]
                        cur_equipped = list(equipped)
                        target_slot = current_room["_npc_slot_idx"]

                        # If already equipped in another slot, swap them!
                        if chosen_mid in cur_equipped:
                            old_slot = cur_equipped.index(chosen_mid)
                            if old_slot < len(cur_equipped) and target_slot < len(cur_equipped):
                                cur_equipped[old_slot], cur_equipped[target_slot] = cur_equipped[target_slot], cur_equipped[old_slot]
                        else:
                            while len(cur_equipped) <= target_slot:
                                cur_equipped.append(chosen_mid)
                            cur_equipped[target_slot] = chosen_mid

                        save_equipped_moves(save_slot, cur_equipped)
                        play_sfx("E_Click.mp3", 0.8)
                        m_obj = MASTER_PLAYER_MOVES.get(chosen_mid)
                        m_name = m_obj.name if m_obj else chosen_mid
                        set_save_message(f"Equipped {m_name} to Slot {target_slot + 1}", duration_ms=1600)
            else:
                current_room["_npc_confirm_down"] = False

        # 4. Tab 1: Sin Runes Navigation & Equipping
        elif current_room["_npc_menu_tab"] == 1:
            all_sins = ["Sloth", "Greed", "Gluttony", "Lust", "Wrath", "Pride", "Envy"]
            if keys[pygame.K_UP] or keys[pygame.K_w]:
                if not current_room.get("_npc_ud_down", False):
                    current_room["_npc_ud_down"] = True
                    current_room["_npc_rune_idx"] = max(0, current_room["_npc_rune_idx"] - 1)
                    play_sfx("E_Click.mp3", 0.3)
            elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
                if not current_room.get("_npc_ud_down", False):
                    current_room["_npc_ud_down"] = True
                    current_room["_npc_rune_idx"] = min(len(all_sins) - 1, current_room["_npc_rune_idx"] + 1)
                    play_sfx("E_Click.mp3", 0.3)
            else:
                current_room["_npc_ud_down"] = False

            if keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER] or keys[pygame.K_SPACE]:
                if not current_room.get("_npc_confirm_down", False):
                    current_room["_npc_confirm_down"] = True
                    saved_runes = saved.get("runes", [])
                    sel_sin = all_sins[current_room["_npc_rune_idx"] % len(all_sins)]
                    matching_rune = None
                    for r in saved_runes:
                        if sel_sin.lower() in (r.get("id") or "").lower() or sel_sin.lower() in (r.get("name") or "").lower():
                            matching_rune = r
                            break
                    if matching_rune:
                        for r in saved_runes:
                            r["equipped"] = (r == matching_rune)
                        saved["equipped_rune"] = matching_rune
                        save_local_slot(save_slot, saved)
                        player.runes = saved_runes
                        player.equipped_rune = matching_rune
                        play_save_chime()
                        set_save_message(f"Resonance Active: {matching_rune.get('name')}", duration_ms=1800)
                    else:
                        play_sfx("E_Click.mp3", 0.4)
            else:
                current_room["_npc_confirm_down"] = False

        # 4. Tab 2: Sin Counters Affinity Navigation
        elif current_room["_npc_menu_tab"] == 2:
            aff_list = ["ASTRAL", "WRATH", "SLOTH", "GREED", "GLUTTONY", "LUST", "PRIDE", "ENVY"]
            cur_aff = current_room.get("_npc_counter_sel", "ASTRAL")
            cur_idx = aff_list.index(cur_aff) if cur_aff in aff_list else 0
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                if not current_room.get("_npc_lr_down", False):
                    current_room["_npc_lr_down"] = True
                    current_room["_npc_counter_sel"] = aff_list[(cur_idx - 1) % len(aff_list)]
                    play_sfx("E_Click.mp3", 0.3)
            elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                if not current_room.get("_npc_lr_down", False):
                    current_room["_npc_lr_down"] = True
                    current_room["_npc_counter_sel"] = aff_list[(cur_idx + 1) % len(aff_list)]
                    play_sfx("E_Click.mp3", 0.3)
            else:
                current_room["_npc_lr_down"] = False

        # Mouse clicks on close button, tabs, active slots, or grimoire cards
        if pygame.mouse.get_pressed()[0]:
            if not current_room.get("_npc_mouse_down", False):
                current_room["_npc_mouse_down"] = True
                mx, my = pygame.mouse.get_pos()
                close_r = current_room.get("_npc_menu_close_rect")
                if close_r and isinstance(close_r, pygame.Rect) and close_r.collidepoint(mx, my):
                    current_room["_npc_menu_active"] = False
                    play_sfx("E_Click.mp3", 0.5)

                tab_rects = current_room.get("_npc_tab_rects", {})
                for tid, trect in tab_rects.items():
                    if isinstance(trect, pygame.Rect) and trect.collidepoint(mx, my):
                        current_room["_npc_menu_tab"] = tid
                        play_sfx("E_Click.mp3", 0.5)

                if current_room["_npc_menu_tab"] == 0:
                    # Click on active slot: target it
                    slot_rects = current_room.get("_npc_slot_rects", {})
                    for s_idx, s_rect in slot_rects.items():
                        if isinstance(s_rect, pygame.Rect) and s_rect.collidepoint(mx, my):
                            current_room["_npc_pane"] = 0
                            current_room["_npc_slot_idx"] = s_idx
                            play_sfx("E_Click.mp3", 0.3)

                    # Click on grimoire card: equip into targeted slot
                    cat_rects = current_room.get("_npc_catalog_rects", {})
                    for mid, c_rect in cat_rects.items():
                        if isinstance(c_rect, pygame.Rect) and c_rect.collidepoint(mx, my):
                            cur_equipped = list(get_equipped_move_ids(saved))
                            target_slot = current_room.get("_npc_slot_idx", 0)
                            if mid in cur_equipped:
                                old_slot = cur_equipped.index(mid)
                                if old_slot < len(cur_equipped) and target_slot < len(cur_equipped):
                                    cur_equipped[old_slot], cur_equipped[target_slot] = cur_equipped[target_slot], cur_equipped[old_slot]
                            else:
                                while len(cur_equipped) <= target_slot:
                                    cur_equipped.append(mid)
                                cur_equipped[target_slot] = mid
                            save_equipped_moves(save_slot, cur_equipped)
                            play_sfx("E_Click.mp3", 0.8)
                            m_obj = MASTER_PLAYER_MOVES.get(mid)
                            m_name = m_obj.name if m_obj else mid
                            set_save_message(f"Equipped {m_name} to Slot {target_slot + 1}", duration_ms=1600)

                elif current_room["_npc_menu_tab"] == 1:
                    # Click on rune card
                    rune_rects = current_room.get("_npc_rune_rects", {})
                    all_sins = ["Sloth", "Greed", "Gluttony", "Lust", "Wrath", "Pride", "Envy"]
                    for r_idx, (sin_name, r_rect) in enumerate(rune_rects.items()):
                        if isinstance(r_rect, pygame.Rect) and r_rect.collidepoint(mx, my):
                            current_room["_npc_rune_idx"] = r_idx
                            saved_runes = saved.get("runes", [])
                            matching_rune = None
                            for r in saved_runes:
                                if sin_name.lower() in (r.get("id") or "").lower() or sin_name.lower() in (r.get("name") or "").lower():
                                    matching_rune = r
                                    break
                            if matching_rune:
                                for r in saved_runes:
                                    r["equipped"] = (r == matching_rune)
                                saved["equipped_rune"] = matching_rune
                                save_local_slot(save_slot, saved)
                                player.runes = saved_runes
                                player.equipped_rune = matching_rune
                                play_save_chime()
                                set_save_message(f"Resonance Active: {matching_rune.get('name')}", duration_ms=1800)
                            else:
                                play_sfx("E_Click.mp3", 0.4)

                elif current_room["_npc_menu_tab"] == 2:
                    # Click on counter affinity badge
                    counter_rects = current_room.get("_npc_counter_badge_rects", {})
                    for aff_name, b_rect in counter_rects.items():
                        if isinstance(b_rect, pygame.Rect) and b_rect.collidepoint(mx, my):
                            current_room["_npc_counter_sel"] = aff_name
                            play_sfx("E_Click.mp3", 0.3)
        else:
            current_room["_npc_mouse_down"] = False

    # Save statue interaction
    statue_rect = None
    if "save_point" in current_room and current_room["save_point"]:
        statue_rect = current_room["save_point"]
    elif "statue" in current_room.get("objects", {}):
        statue_rect = current_room["objects"]["statue"]

    if statue_rect:
        current_room.setdefault("_statue_stage", 0)
        current_room.setdefault("_statue_e_down", False)

        near_statue = player.rect.colliderect(statue_rect.inflate(60, 20))

        if near_statue:
            if keys[pygame.K_e]:
                if not current_room["_statue_e_down"]:
                    if current_room["_statue_stage"] == 0:
                        current_room["_statue_stage"] = 1
                    elif current_room["_statue_stage"] == 1:
                        current_room["_statue_stage"] = 2
                    elif current_room["_statue_stage"] == 2:
                        to_save = {
                            "pos_x": player.rect.x,
                            "pos_y": player.rect.y,
                            "runes": getattr(player, "runes", []),
                            "bosses_defeated": getattr(player, "bosses_defeated", []),
                            "hp": getattr(player, "hp", None),
                            "max_hp": getattr(player, "max_hp", None),
                            "timestamp": datetime.now().isoformat(),
                        }
                        save_local_slot(save_slot, to_save)
                        _try_sync_to_backend(to_save)
                        set_save_message("Game Saved")
                        play_save_chime()  
                        current_room["_statue_stage"] = 0
                    current_room["_statue_e_down"] = True
            else:
                current_room["_statue_e_down"] = False
        else:
            current_room["_statue_stage"] = 0
            current_room["_statue_e_down"] = False

    
    _clamp_player_to_screen(player)

    
    if current_room.get("shards"):
        for i, shard in enumerate(current_room["shards"][:]):
            if player.rect.colliderect(shard):
                player.shard_count = getattr(player, "shard_count", 0) + 1
                current_room["shards"].remove(shard)
                try:
                    opts = load_options()
                    vol = float(opts.get("sfx_volume", 0.6))
                except Exception:
                    vol = 0.6
                sfx_path = os.path.join(ASSETS_PATH, "SFX", "collect_shard.wav")
                if os.path.exists(sfx_path):
                    try:
                        snd = pygame.mixer.Sound(sfx_path)
                        snd.set_volume(max(0.0, min(1.0, vol)))
                        snd.play()
                    except Exception:
                        pass

    return current_room


_SHRINE_FONTS = {}

def _get_shrine_font(size):
    if size not in _SHRINE_FONTS:
        try:
            _SHRINE_FONTS[size] = pygame.font.Font(FONT_PATH, size)
        except Exception:
            _SHRINE_FONTS[size] = pygame.font.SysFont(None, size)
    return _SHRINE_FONTS[size]


def _draw_wrapped_text(screen, font, text, color, x, y, max_width, line_spacing=17, max_lines=None):
    """Word-wraps text strictly within max_width and blits line by line. Returns total rendered height."""
    words = text.split()
    lines = []
    cur_line = ""
    for w in words:
        test = (cur_line + " " + w).strip()
        if font.size(test)[0] <= max_width:
            cur_line = test
        else:
            if cur_line:
                lines.append(cur_line)
            cur_line = w
    if cur_line:
        lines.append(cur_line)

    if max_lines is not None:
        lines = lines[:max_lines]

    cy = y
    for line in lines:
        surf = font.render(line, True, color)
        screen.blit(surf, (x, cy))
        cy += line_spacing
    return cy - y


def draw_sanctuary_shrine_menu(screen, room, save_slot=1):
    """
    Renders the completely overhauled, uncluttered Sanctuary Shrine modal on 1280x720:
    - Tab 0: Moveset Grimoire (Clean 4 active slots + 2-column catalog + zero-collision hover inspector).
    - Tab 1: Sin Runes (Clean 7-Rune showcase + status tags + resonance inspector).
    - Tab 2: Sin Counters (Interactive 8-Affinity selector + Dossier + Cycle chain, no text wall).
    - Tab 3: Objective & Intel (Campaign quest checklist + Upcoming Boss tactical dossier, no dialog).
    """
    if not room.get("_npc_menu_active"):
        return

    try:
        saved = load_local_slot(save_slot) or {}
    except Exception:
        saved = {}

    sw, sh = screen.get_size()
    mx, my = pygame.mouse.get_pos()

    # 1. Fullscreen Dimming Overlay (darkens background completely)
    overlay = pygame.Surface((sw, sh))
    overlay.fill((4, 6, 12))
    overlay.set_alpha(245)
    screen.blit(overlay, (0, 0))

    # 2. Outer Sanctuary Modal Card (1140 x 632, centered on 1280x720, completely opaque)
    card_x = 70
    card_y = 44
    card_w = 1140
    card_h = 632
    card_rect = pygame.Rect(card_x, card_y, card_w, card_h)

    # Solid card fill to ensure nothing can bleed through
    pygame.draw.rect(screen, (14, 18, 28), card_rect, border_radius=12)
    pygame.draw.rect(screen, (190, 150, 60), card_rect, width=2, border_radius=12)
    pygame.draw.rect(screen, (45, 55, 75), card_rect.inflate(-4, -4), width=1, border_radius=10)

    # Close button [X] at top-right
    close_rect = pygame.Rect(card_rect.right - 44, card_y + 16, 28, 28)
    room["_npc_close_rect"] = close_rect
    is_close_hover = close_rect.collidepoint(mx, my)
    pygame.draw.rect(screen, (180, 50, 50) if is_close_hover else (120, 30, 30), close_rect, border_radius=4)
    pygame.draw.rect(screen, (255, 100, 100), close_rect, width=1, border_radius=4)
    f_close = _get_shrine_font(12)
    x_s = f_close.render("X", True, (255, 255, 255))
    screen.blit(x_s, x_s.get_rect(center=close_rect.center))

    # 3. Header Tab Bar (Clean, Centered, Zero Overlap)
    active_tab = room.get("_npc_menu_tab", 0)
    tabs = [
        (0, "1. MOVES"),
        (1, "2. RUNES"),
        (2, "3. COUNTERS"),
        (3, "4. INTEL"),
    ]

    tab_rects = {}
    tab_w = 175
    tab_h = 36
    tab_gap = 16
    total_tabs_w = len(tabs) * tab_w + (len(tabs) - 1) * tab_gap
    start_tab_x = card_x + (card_w - total_tabs_w) // 2
    tab_y = card_y + 14

    f_tab = _get_shrine_font(12)
    for tid, tlabel in tabs:
        tx = start_tab_x + tid * (tab_w + tab_gap)
        trect = pygame.Rect(tx, tab_y, tab_w, tab_h)
        tab_rects[tid] = trect

        is_active = (tid == active_tab)
        is_hover = trect.collidepoint(mx, my)

        if is_active:
            pygame.draw.rect(screen, (34, 46, 70), trect, border_radius=8)
            pygame.draw.rect(screen, (255, 215, 80), trect, width=2, border_radius=8)
            t_col = (255, 240, 160)
        elif is_hover:
            pygame.draw.rect(screen, (26, 34, 52), trect, border_radius=8)
            pygame.draw.rect(screen, (100, 140, 200), trect, width=1, border_radius=8)
            t_col = (230, 240, 255)
        else:
            pygame.draw.rect(screen, (18, 22, 34), trect, border_radius=8)
            pygame.draw.rect(screen, (40, 48, 68), trect, width=1, border_radius=8)
            t_col = (140, 150, 170)

        tsurf = f_tab.render(tlabel, True, t_col)
        screen.blit(tsurf, tsurf.get_rect(center=trect.center))

    room["_npc_tab_rects"] = tab_rects

    # Divider line beneath tabs
    sep_y = card_y + 58
    pygame.draw.line(screen, (40, 50, 72), (card_x + 30, sep_y), (card_rect.right - 30, sep_y), 1)

    # Font library for tabs
    f_title = _get_shrine_font(13)
    f_bold = _get_shrine_font(11)
    f_body = _get_shrine_font(10)
    f_small = _get_shrine_font(9)
    f_micro = _get_shrine_font(8)

    # -------------------------------------------------------------
    # TAB 0: MOVESET GRIMOIRE (Equip & Reorder Moves)
    # -------------------------------------------------------------
    if active_tab == 0:
        equipped = saved.get("equipped_moves", ["crescent_slash", "aegis_guard"])
        unlocked = saved.get("unlocked_moves", ["crescent_slash", "aegis_guard"])

        # Sync master unlocks
        for mid in MASTER_PLAYER_MOVES.keys():
            if mid not in unlocked and any(r.get("id") == mid or r.get("moves") == mid for r in saved.get("runes", [])):
                unlocked.append(mid)

        pane = room.get("_npc_pane", 0)
        slot_idx = room.get("_npc_slot_idx", 0)
        cat_idx = room.get("_npc_catalog_idx", 0)

        room["_npc_slot_rects"] = []
        room["_npc_catalog_rects"] = {}
        hovered_mid = None

        # Column 1: Active Moveset (4 Slots)
        col1_w = 430
        col1_rect = pygame.Rect(card_x + 30, sep_y + 12, col1_w, 396)
        pygame.draw.rect(screen, (20, 24, 36), col1_rect, border_radius=8)
        pygame.draw.rect(screen, (40, 50, 72), col1_rect, width=1, border_radius=8)

        screen.blit(f_bold.render("ACTIVE BATTLE MOVESET (4 SLOTS)", True, (255, 215, 80)), (col1_rect.x + 16, col1_rect.y + 12))
        screen.blit(f_small.render("Target a slot to equip or swap techniques", True, (140, 150, 170)), (col1_rect.x + 16, col1_rect.y + 32))

        slot_start_y = col1_rect.y + 54
        slot_h = 76
        for i in range(4):
            sy = slot_start_y + i * (slot_h + 8)
            s_rect = pygame.Rect(col1_rect.x + 12, sy, col1_w - 24, slot_h)
            room["_npc_slot_rects"].append(s_rect)

            is_sel_slot = (pane == 0 and slot_idx == i)
            is_mouse_over = s_rect.collidepoint(mx, my)
            mid = equipped[i] if i < len(equipped) else None

            if is_mouse_over:
                hovered_mid = mid

            # Card background
            if is_sel_slot:
                pygame.draw.rect(screen, (36, 48, 72), s_rect, border_radius=6)
                pygame.draw.rect(screen, (255, 215, 80), s_rect, width=2, border_radius=6)
            elif is_mouse_over:
                pygame.draw.rect(screen, (28, 36, 54), s_rect, border_radius=6)
                pygame.draw.rect(screen, (100, 150, 220), s_rect, width=1, border_radius=6)
            else:
                pygame.draw.rect(screen, (24, 28, 42), s_rect, border_radius=6)
                pygame.draw.rect(screen, (45, 52, 70), s_rect, width=1, border_radius=6)

            # Slot Header (Line 1)
            slot_header = f"SLOT {i + 1}"
            screen.blit(f_micro.render(slot_header, True, (160, 175, 200)), (s_rect.x + 12, s_rect.y + 8))

            if is_sel_slot:
                target_tag = f_micro.render("[TARGET FOR SWAP]", True, (255, 215, 80))
                screen.blit(target_tag, (s_rect.right - target_tag.get_width() - 12, s_rect.y + 8))

            if mid:
                m_obj = MASTER_PLAYER_MOVES.get(mid)
                if m_obj:
                    # Move Name (Line 2)
                    screen.blit(f_bold.render(m_obj.name, True, (255, 255, 255)), (s_rect.x + 12, s_rect.y + 26))

                    # Type tag + Category + PP (Line 3)
                    elem_col = TYPE_COLORS.get(m_obj.sin_type, (140, 140, 140))
                    type_surf = f_micro.render(f"[{m_obj.sin_type}]", True, elem_col)
                    screen.blit(type_surf, (s_rect.x + 12, s_rect.y + 52))

                    cat_surf = f_micro.render(m_obj.category, True, (160, 170, 190))
                    screen.blit(cat_surf, (s_rect.x + 12 + type_surf.get_width() + 8, s_rect.y + 52))

                    pp_surf = f_micro.render(f"PP: {m_obj.pp}/{m_obj.max_pp}", True, (180, 220, 255))
                    screen.blit(pp_surf, (s_rect.right - pp_surf.get_width() - 12, s_rect.y + 52))
            else:
                screen.blit(f_body.render("<Empty Slot>", True, (100, 110, 130)), (s_rect.x + 12, s_rect.y + 32))

        # Column 2: Grimoire Catalog (2-Column Grid)
        col2_x = card_x + col1_w + 50
        col2_w = card_w - col1_w - 80
        col2_rect = pygame.Rect(col2_x, sep_y + 12, col2_w, 396)
        pygame.draw.rect(screen, (20, 24, 36), col2_rect, border_radius=8)
        pygame.draw.rect(screen, (40, 50, 72), col2_rect, width=1, border_radius=8)

        screen.blit(f_bold.render(f"UNLOCKED TECHNIQUE SCROLLS ({len(unlocked)})", True, (120, 210, 255)), (col2_rect.x + 16, col2_rect.y + 12))
        screen.blit(f_small.render("Click or press [Enter] to equip into targeted slot", True, (140, 150, 170)), (col2_rect.x + 16, col2_rect.y + 32))

        grid_start_y = col2_rect.y + 54
        card_gw = (col2_w - 36) // 2
        card_gh = 56

        for idx, mid in enumerate(unlocked):
            m_obj = MASTER_PLAYER_MOVES.get(mid)
            if not m_obj:
                continue

            c_col = idx % 2
            c_row = idx // 2
            gx = col2_rect.x + 12 + c_col * (card_gw + 12)
            gy = grid_start_y + c_row * (card_gh + 8)
            g_rect = pygame.Rect(gx, gy, card_gw, card_gh)
            room["_npc_catalog_rects"][mid] = g_rect

            is_sel_cat = (pane == 1 and cat_idx == idx)
            is_mouse_over = g_rect.collidepoint(mx, my)
            is_in_loadout = (mid in equipped)

            if is_mouse_over:
                hovered_mid = mid

            if is_mouse_over or is_sel_cat:
                pygame.draw.rect(screen, (34, 46, 68), g_rect, border_radius=6)
                pygame.draw.rect(screen, (80, 210, 255), g_rect, width=2 if is_sel_cat else 1, border_radius=6)
            else:
                pygame.draw.rect(screen, (24, 28, 42), g_rect, border_radius=6)
                pygame.draw.rect(screen, (45, 52, 70), g_rect, width=1, border_radius=6)

            # Move Name (Line 1)
            screen.blit(f_body.render(m_obj.name, True, (255, 255, 255)), (g_rect.x + 10, g_rect.y + 8))

            # Equipped status tag (Right aligned)
            if is_in_loadout:
                eq_surf = f_micro.render("[EQUIPPED]", True, (100, 230, 130))
                screen.blit(eq_surf, (g_rect.right - eq_surf.get_width() - 8, g_rect.y + 8))

            # Line 2: Type + Category + Power
            elem_col = TYPE_COLORS.get(m_obj.sin_type, (140, 140, 140))
            type_s = f_micro.render(f"[{m_obj.sin_type}]", True, elem_col)
            screen.blit(type_s, (g_rect.x + 10, g_rect.y + 32))

            cat_s = f_micro.render(m_obj.category, True, (150, 160, 180))
            screen.blit(cat_s, (g_rect.x + 10 + type_s.get_width() + 6, g_rect.y + 32))

            pow_str = f"POW:{m_obj.power if m_obj.category != 'STATUS' else '-'}"
            pow_s = f_micro.render(pow_str, True, (210, 220, 240))
            screen.blit(pow_s, (g_rect.right - pow_s.get_width() - 8, g_rect.y + 32))

        # Determine which move details to show in inspector:
        if not hovered_mid:
            if pane == 0 and slot_idx < len(equipped):
                hovered_mid = equipped[slot_idx]
            elif pane == 1 and unlocked:
                hovered_mid = unlocked[cat_idx % len(unlocked)]

        hovered_move = MASTER_PLAYER_MOVES.get(hovered_mid) if hovered_mid else None

        # Bottom Inspection Bar (Clean 3-Line Dynamic Tooltip)
        insp_rect = pygame.Rect(card_x + 30, card_rect.bottom - 130, card_w - 60, 80)
        pygame.draw.rect(screen, (22, 28, 44), insp_rect, border_radius=8)
        pygame.draw.rect(screen, (60, 80, 120), insp_rect, width=1, border_radius=8)

        if hovered_move:
            elem_col = TYPE_COLORS.get(hovered_move.sin_type, (140, 140, 140))
            name_s = f_bold.render(hovered_move.name.upper(), True, (255, 255, 255))
            screen.blit(name_s, (insp_rect.x + 16, insp_rect.y + 10))

            tag_s = f_small.render(f"[{hovered_move.sin_type}] {hovered_move.category}", True, elem_col)
            screen.blit(tag_s, (insp_rect.x + 16 + name_s.get_width() + 12, insp_rect.y + 11))

            pow_val = hovered_move.power if hovered_move.category != "STATUS" else "None"
            stats_str = f"POWER: {pow_val}   ACCURACY: {hovered_move.accuracy}%   PP: {hovered_move.max_pp}"
            stats_s = f_small.render(stats_str, True, (200, 225, 255))
            screen.blit(stats_s, (insp_rect.right - stats_s.get_width() - 16, insp_rect.y + 11))

            # Line 2: Description (wrapped if long)
            _draw_wrapped_text(screen, f_body, f'"{hovered_move.description}"', (210, 220, 240), insp_rect.x + 16, insp_rect.y + 32, insp_rect.width - 32, max_lines=1)

            # Line 3: Tactical Advantage
            if str(hovered_move.sin_type).upper() == "PHYSICAL":
                screen.blit(f_small.render("★ BALANCED TECHNIQUE: Versatile physical strike with neutral interaction vs all types.", True, (180, 210, 240)), (insp_rect.x + 16, insp_rect.y + 54))
            elif hovered_move.category == "STATUS":
                screen.blit(f_small.render("★ TACTICAL WARD: Defends against attacks and prevents harmful status ailments.", True, (130, 230, 160)), (insp_rect.x + 16, insp_rect.y + 54))
            elif str(hovered_move.sin_type).upper() == "ASTRAL":
                screen.blit(f_small.render("★ DIVINE ASTRAL LIGHT: Deals 2.0x SUPER EFFECTIVE damage vs ALL 7 Sin Bosses!", True, (255, 215, 80)), (insp_rect.x + 16, insp_rect.y + 54))
            elif hovered_move.counter_target and hovered_move.counter_target not in ("Neutral", "All Attacks"):
                counter_s = f_small.render(f"★ TACTICAL ADVANTAGE: Deals 2.0x SUPER EFFECTIVE damage vs {hovered_move.counter_target}", True, (255, 215, 80))
                screen.blit(counter_s, (insp_rect.x + 16, insp_rect.y + 54))
            else:
                screen.blit(f_small.render("Standard combat technique. Deals neutral damage with no multiplier penalty.", True, (150, 170, 200)), (insp_rect.x + 16, insp_rect.y + 54))
        else:
            screen.blit(f_bold.render("TECHNIQUE INSPECTION PANEL", True, (255, 215, 80)), (insp_rect.x + 16, insp_rect.y + 16))
            screen.blit(f_body.render("Hover over any active slot or technique scroll to inspect its power, accuracy, and tactical counters.", True, (160, 180, 210)), (insp_rect.x + 16, insp_rect.y + 44))

    # -------------------------------------------------------------
    # TAB 1: SIN RUNES (Clean 7-Rune Showcase + Hover Inspector)
    # -------------------------------------------------------------
    elif active_tab == 1:
        top_banner = pygame.Rect(card_x + 30, sep_y + 12, card_w - 60, 46)
        pygame.draw.rect(screen, (26, 34, 52), top_banner, border_radius=6)
        pygame.draw.rect(screen, (60, 80, 120), top_banner, width=1, border_radius=6)

        banner_s = f_bold.render("SIN RUNES: SANCTUM ELEMENTAL RESONANCE", True, (255, 215, 80))
        banner_sub = f_small.render("Equip a conquered Sin Rune to channel passive combat bonuses and unlock Grimoire techniques.", True, (220, 230, 245))
        screen.blit(banner_s, (top_banner.x + 16, top_banner.y + 6))
        screen.blit(banner_sub, (top_banner.x + 16, top_banner.y + 26))

        RUNE_DATA = [
            {"sin": "Sloth", "name": "Rune of Sloth", "type": "SLOTH", "boss": "Belphegor",
             "passive": "Frost Aegis (+15% Physical DEF)", "moves": "Frost Lance, Chillbreaker", "counter": "WRATH",
             "desc": "Imbued with glacial fortitude. Hardens armor by 15% and unlocks Sloth counter techniques."},
            {"sin": "Greed", "name": "Rune of Greed", "type": "GREED", "boss": "Mammon",
             "passive": "Midas Fortune (+20% Shards, 15% HP Siphon)", "moves": "Midas Shatter, Bounty Strike", "counter": "GLUTTONY",
             "desc": "Forged from enchanted aurum. Multiplies currency rewards and siphons health with greedy strikes."},
            {"sin": "Gluttony", "name": "Rune of Gluttony", "type": "GLUTTONY", "boss": "Beelzebub",
             "passive": "Metabolic Feast (Toxin Immunity & Caustic Drain)", "moves": "Heartrender, Caustic Burst", "counter": "LUST",
             "desc": "An unquenchable hunger. Empowers caustic status afflictions and converts toxins into strength."},
            {"sin": "Lust", "name": "Rune of Lust", "type": "LUST", "boss": "Asmodeus",
             "passive": "Alluring Mirage (+15% Evasion & Swiftness)", "moves": "Sun Sovereign, Alluring Veil", "counter": "PRIDE",
             "desc": "Shimmering phantom heat. Dazzles adversaries with mirages to gain decisive turn priority."},
            {"sin": "Wrath", "name": "Rune of Wrath", "type": "WRATH", "boss": "Satan",
             "passive": "Bloodrage Core (+20% Direct Attack Damage)", "moves": "Astral Nova, Ignite Fury", "counter": "SLOTH",
             "desc": "Righteous fury condensed into crystalline power. Boosts critical potency and awakens Astral Nova."},
            {"sin": "Pride", "name": "Rune of Pride", "type": "PRIDE", "boss": "Lucifer",
             "passive": "Crown of Sovereignty (Status Ailment Ward)", "moves": "Shadow Eclipse, Hubris Breaker", "counter": "ENVY",
             "desc": "Unyielding majesty. Grants resolute immunity to sleep, charm, and disorienting conditions."},
            {"sin": "Envy", "name": "Rune of Envy", "type": "ENVY", "boss": "Leviathan",
             "passive": "Abyssal Retaliation (Reflects 20% Damage Taken)", "moves": "Soul Cleave, Abyssal Mirror", "counter": "GREED",
             "desc": "Dark glass of the deep abyss. Retaliates against attackers by reflecting damage straight back."},
        ]

        saved_runes = saved.get("runes", [])
        saved_equipped = saved.get("equipped_rune", {})
        saved_equipped_id = (saved_equipped.get("id") or "").lower() if isinstance(saved_equipped, dict) else ""

        room["_npc_rune_rects"] = {}
        hovered_rune_data = None
        current_sel_idx = room.get("_npc_rune_idx", 0)

        grid_start_y = top_banner.bottom + 12
        col_w = (card_w - 80) // 2
        card_h_item = 74

        for idx, rdata in enumerate(RUNE_DATA):
            col = 0 if idx < 4 else 1
            row = idx if idx < 4 else (idx - 4)
            gx = card_x + 30 + col * (col_w + 20)
            gy = grid_start_y + row * (card_h_item + 8)
            r_rect = pygame.Rect(gx, gy, col_w, card_h_item)
            room["_npc_rune_rects"][rdata["sin"]] = r_rect

            is_unlocked = any(
                rdata["sin"].lower() in (r.get("id") or "").lower() or
                rdata["sin"].lower() in (r.get("name") or "").lower()
                for r in saved_runes
            )
            is_equipped = is_unlocked and (
                rdata["sin"].lower() in saved_equipped_id or
                any(r.get("equipped") and rdata["sin"].lower() in (r.get("id") or "").lower() for r in saved_runes)
            )

            is_mouse_over = r_rect.collidepoint(mx, my)
            is_selected = (idx == current_sel_idx)

            if is_mouse_over:
                hovered_rune_data = (rdata, is_unlocked, is_equipped)
            elif is_selected and hovered_rune_data is None:
                hovered_rune_data = (rdata, is_unlocked, is_equipped)

            if is_equipped:
                pygame.draw.rect(screen, (36, 44, 28), r_rect, border_radius=6)
                pygame.draw.rect(screen, (255, 215, 80), r_rect, width=2, border_radius=6)
            elif is_mouse_over:
                pygame.draw.rect(screen, (28, 36, 52), r_rect, border_radius=6)
                pygame.draw.rect(screen, (120, 180, 255), r_rect, width=1, border_radius=6)
            elif is_unlocked:
                pygame.draw.rect(screen, (22, 28, 42), r_rect, border_radius=6)
                pygame.draw.rect(screen, (50, 70, 100), r_rect, width=1, border_radius=6)
            else:
                pygame.draw.rect(screen, (16, 18, 24), r_rect, border_radius=6)
                pygame.draw.rect(screen, (34, 38, 48), r_rect, width=1, border_radius=6)

            elem_col = TYPE_COLORS.get(rdata["type"], (160, 160, 160)) if is_unlocked else (60, 65, 75)
            icon_box = pygame.Rect(r_rect.x + 10, r_rect.y + 12, 50, 50)
            pygame.draw.rect(screen, (12, 14, 20), icon_box, border_radius=6)
            pygame.draw.rect(screen, elem_col, icon_box, width=1, border_radius=6)
            initial_s = f_bold.render(rdata["sin"][0], True, elem_col)
            screen.blit(initial_s, initial_s.get_rect(center=icon_box.center))

            tx = icon_box.right + 12
            if is_unlocked:
                title_col = (255, 240, 180) if is_equipped else (240, 245, 255)
                title_s = f_bold.render(rdata["name"], True, title_col)
                screen.blit(title_s, (tx, r_rect.y + 14))

                badge_s = f_small.render(f"[{rdata['type']}]", True, elem_col)
                screen.blit(badge_s, (tx + title_s.get_width() + 8, r_rect.y + 15))

                status_text = "[★ RESONATING]" if is_equipped else "[UNLOCKED]"
                status_color = (255, 215, 80) if is_equipped else (100, 230, 130)
                status_s = f_small.render(status_text, True, status_color)
                screen.blit(status_s, (r_rect.right - status_s.get_width() - 14, r_rect.y + 14))

                sub_s = f_small.render(rdata["passive"], True, (190, 210, 235))
                screen.blit(sub_s, (tx, r_rect.y + 40))
            else:
                title_s = f_bold.render(f"Locked {rdata['sin']} Rune", True, (110, 115, 130))
                screen.blit(title_s, (tx, r_rect.y + 14))

                status_s = f_small.render("[LOCKED]", True, (160, 80, 80))
                screen.blit(status_s, (r_rect.right - status_s.get_width() - 14, r_rect.y + 14))

                lock_hint = f"Defeat {rdata['boss']} in the Castle Spire to claim"
                sub_s = f_small.render(lock_hint, True, (100, 110, 125))
                screen.blit(sub_s, (tx, r_rect.y + 40))

        # Bottom Inspection Bar
        insp_rect = pygame.Rect(card_x + 30, card_rect.bottom - 130, card_w - 60, 80)
        pygame.draw.rect(screen, (22, 28, 44), insp_rect, border_radius=8)
        pygame.draw.rect(screen, (60, 80, 120), insp_rect, width=1, border_radius=8)

        if hovered_rune_data:
            rdata, is_unlocked, is_equipped = hovered_rune_data
            elem_col = TYPE_COLORS.get(rdata["type"], (160, 160, 160))
            name_s = f_bold.render(rdata["name"].upper(), True, (255, 255, 255))
            screen.blit(name_s, (insp_rect.x + 16, insp_rect.y + 10))

            tag_s = f_small.render(f"[{rdata['type']}]   COUNTERS: {rdata['counter']}", True, elem_col)
            screen.blit(tag_s, (insp_rect.x + 16 + name_s.get_width() + 12, insp_rect.y + 11))

            status_text = "STATUS: RESONATING" if is_equipped else ("STATUS: UNLOCKED" if is_unlocked else "STATUS: LOCKED ARTIFACT")
            status_color = (255, 215, 80) if is_equipped else ((120, 220, 140) if is_unlocked else (180, 90, 90))
            stat_s = f_small.render(status_text, True, status_color)
            screen.blit(stat_s, (insp_rect.right - stat_s.get_width() - 16, insp_rect.y + 11))

            desc_text = rdata["desc"] if is_unlocked else f"Slay {rdata['boss']} in the Castle Trial Chambers to awaken this sacred Sin Rune."
            _draw_wrapped_text(screen, f_body, f'"{desc_text}"', (210, 220, 240), insp_rect.x + 16, insp_rect.y + 32, insp_rect.width - 32, max_lines=1)

            screen.blit(f_small.render(f"★ UNLOCKED COUNTER MOVES: {rdata['moves']} (Deals 2.0x vs {rdata['counter']})", True, (255, 215, 80)), (insp_rect.x + 16, insp_rect.y + 54))
        else:
            screen.blit(f_bold.render("RUNE RESONANCE INSPECTION PANEL", True, (255, 215, 80)), (insp_rect.x + 16, insp_rect.y + 16))
            screen.blit(f_body.render("Hover over any Sin Rune to inspect its passive resonance, unlocked moves, and elemental counters.", True, (160, 180, 210)), (insp_rect.x + 16, insp_rect.y + 44))

    # -------------------------------------------------------------
    # TAB 2: SIN COUNTERS (Clean Interactive Wheel, No Text Wall)
    # -------------------------------------------------------------
    elif active_tab == 2:
        top_banner = pygame.Rect(card_x + 30, sep_y + 12, card_w - 60, 46)
        pygame.draw.rect(screen, (26, 34, 52), top_banner, border_radius=6)
        pygame.draw.rect(screen, (60, 80, 120), top_banner, width=1, border_radius=6)

        banner_s = f_bold.render("COSMIC SIN AFFINITY & COUNTER WHEEL", True, (255, 215, 80))
        banner_sub = f_small.render("Click or hover any Affinity to inspect its offensive targets, weaknesses, and tactics.", True, (220, 230, 245))
        screen.blit(banner_s, (top_banner.x + 16, top_banner.y + 6))
        screen.blit(banner_sub, (top_banner.x + 16, top_banner.y + 26))

        AFFINITY_TACTICS = {
            "ASTRAL": {
                "name": "Astral Light", "theme": "Celestial Starlight (Iono)",
                "color": (120, 220, 255), "target": "ALL 7 SINS", "weakness": "NONE (Divine Immunity)",
                "why_strong": "Holy starlight pierces darkness and bypasses all Sin resistances.",
                "player_moves": "Crescent Slash, Aegis Guard, Astral Nova",
                "strategy": "Iono's primary celestial affinity. Deals guaranteed 2.0x super-effective damage to every Sin Boss without exception.",
            },
            "WRATH": {
                "name": "Wrath", "theme": "Blazing Fury & Zeal",
                "color": (255, 70, 50), "target": "SLOTH", "weakness": "SLOTH & ASTRAL",
                "why_strong": "Intense burning zeal melts sluggish apathy and shatters frozen torpor.",
                "player_moves": "Ignite Fury, Chillbreaker",
                "strategy": "Equip against Belphegor (Sloth). Melts his glacial barriers before he can trigger deep sleep recovery.",
            },
            "SLOTH": {
                "name": "Sloth", "theme": "Glacial Torpor & Frost",
                "color": (90, 160, 240), "target": "GREED", "weakness": "WRATH & ASTRAL",
                "why_strong": "Glacial patience and cold indifference outlast fleeting financial greed.",
                "player_moves": "Frost Lance, Chillbreaker",
                "strategy": "Equip against Mammon (Greed). Slows his flurry of coin strikes and completely shuts down his haste.",
            },
            "GREED": {
                "name": "Greed", "theme": "Enchanted Aurum & Wealth",
                "color": (240, 200, 40), "target": "GLUTTONY", "weakness": "SLOTH & ASTRAL",
                "why_strong": "Dense, unyielding gold chokes uncontrollable appetite and buyouts primal hunger.",
                "player_moves": "Midas Shatter, Bounty Strike",
                "strategy": "Equip against Beelzebub (Gluttony). Siphons health and dissolves caustic poison shields.",
            },
            "GLUTTONY": {
                "name": "Gluttony", "theme": "Caustic Acid & Famine",
                "color": (180, 70, 220), "target": "LUST", "weakness": "GREED & ASTRAL",
                "why_strong": "Primal hunger devours superficial romance and dissolves alluring mirages.",
                "player_moves": "Heartrender, Caustic Burst",
                "strategy": "Equip against Asmodeus (Lust). Inflicts debilitating poison that breaks charm trances.",
            },
            "LUST": {
                "name": "Lust", "theme": "Phantom Mirages & Charm",
                "color": (250, 120, 190), "target": "PRIDE", "weakness": "GLUTTONY & ASTRAL",
                "why_strong": "Beguiling passion and romantic mirages shatter haughty, rigid vanity.",
                "player_moves": "Sun Sovereign, Alluring Veil",
                "strategy": "Equip against Lucifer (Pride). Bypasses his impenetrable defenses with seductive priority.",
            },
            "PRIDE": {
                "name": "Pride", "theme": "Imperial Majesty & Aegis",
                "color": (255, 230, 110), "target": "ENVY", "weakness": "LUST & ASTRAL",
                "why_strong": "Resolute self-worth and supreme confidence cast out petty jealousy and malice.",
                "player_moves": "Shadow Eclipse, Hubris Breaker",
                "strategy": "Equip against Leviathan (Envy). Shuts down damage reflection with authoritative sovereignty.",
            },
            "ENVY": {
                "name": "Envy", "theme": "Abyssal Mirror & Malice",
                "color": (60, 210, 110), "target": "WRATH", "weakness": "PRIDE & ASTRAL",
                "why_strong": "Bitter spite and cold reflection twist an attacker's rage into self-destruction.",
                "player_moves": "Soul Cleave, Abyssal Mirror",
                "strategy": "Equip against Satan (Wrath). Mirrors explosive fury back upon him with ruthless retaliation.",
            },
        }

        aff_list = ["ASTRAL", "WRATH", "SLOTH", "GREED", "GLUTTONY", "LUST", "PRIDE", "ENVY"]
        selected_aff = room.get("_npc_counter_sel", "ASTRAL")
        if selected_aff not in aff_list:
            selected_aff = "ASTRAL"

        pill_w = 124
        pill_h = 34
        pill_gap = 12
        total_pills_w = len(aff_list) * pill_w + (len(aff_list) - 1) * pill_gap
        start_pill_x = card_x + (card_w - total_pills_w) // 2
        pill_y = top_banner.bottom + 12

        room["_npc_counter_badge_rects"] = {}
        for idx, aff_name in enumerate(aff_list):
            adata = AFFINITY_TACTICS[aff_name]
            px = start_pill_x + idx * (pill_w + pill_gap)
            p_rect = pygame.Rect(px, pill_y, pill_w, pill_h)
            room["_npc_counter_badge_rects"][aff_name] = p_rect

            is_sel = (aff_name == selected_aff)
            is_hover = p_rect.collidepoint(mx, my)
            if is_hover:
                selected_aff = aff_name
                room["_npc_counter_sel"] = aff_name

            if is_sel:
                pygame.draw.rect(screen, (36, 46, 70), p_rect, border_radius=6)
                pygame.draw.rect(screen, (255, 215, 80), p_rect, width=2, border_radius=6)
                t_col = (255, 240, 180)
            elif is_hover:
                pygame.draw.rect(screen, (28, 36, 52), p_rect, border_radius=6)
                pygame.draw.rect(screen, adata["color"], p_rect, width=1, border_radius=6)
                t_col = (230, 240, 255)
            else:
                pygame.draw.rect(screen, (20, 24, 36), p_rect, border_radius=6)
                pygame.draw.rect(screen, (45, 52, 68), p_rect, width=1, border_radius=6)
                t_col = (150, 160, 175)

            p_surf = f_small.render(aff_name, True, t_col)
            screen.blit(p_surf, p_surf.get_rect(center=p_rect.center))

        cur_tactic = AFFINITY_TACTICS[selected_aff]
        dos_rect = pygame.Rect(card_x + 30, pill_y + pill_h + 12, card_w - 60, 260)
        pygame.draw.rect(screen, (20, 24, 38), dos_rect, border_radius=8)
        pygame.draw.rect(screen, cur_tactic["color"], dos_rect, width=1, border_radius=8)

        pan_w = (dos_rect.width - 36) // 2
        pan_h = dos_rect.height - 24
        pan1_rect = pygame.Rect(dos_rect.x + 12, dos_rect.y + 12, pan_w, pan_h)
        pan2_rect = pygame.Rect(pan1_rect.right + 12, dos_rect.y + 12, pan_w, pan_h)

        pygame.draw.rect(screen, (24, 30, 46), pan1_rect, border_radius=6)
        pygame.draw.rect(screen, (40, 52, 78), pan1_rect, width=1, border_radius=6)

        pygame.draw.rect(screen, (24, 30, 46), pan2_rect, border_radius=6)
        pygame.draw.rect(screen, (40, 52, 78), pan2_rect, width=1, border_radius=6)

        # Left Panel
        screen.blit(f_bold.render("★ OFFENSIVE TARGET: 2.0x DAMAGE", True, (100, 230, 140)), (pan1_rect.x + 14, pan1_rect.y + 12))
        screen.blit(f_bold.render(f"CRUSHES: {cur_tactic['target']}", True, (255, 215, 80)), (pan1_rect.x + 14, pan1_rect.y + 36))
        screen.blit(f_small.render(f"Theme: {cur_tactic['theme']}", True, (170, 185, 205)), (pan1_rect.x + 14, pan1_rect.y + 60))
        screen.blit(f_small.render(f"Key Moves: {cur_tactic['player_moves']}", True, (140, 210, 255)), (pan1_rect.x + 14, pan1_rect.y + 82))

        _draw_wrapped_text(screen, f_body, f'"{cur_tactic["why_strong"]}"', (220, 230, 245), pan1_rect.x + 14, pan1_rect.y + 114, pan1_rect.width - 28, line_spacing=20, max_lines=3)

        cycle_mini = f"Cycle Rule: [{selected_aff}] deals 2.0x to [{cur_tactic['target']}]"
        screen.blit(f_micro.render(cycle_mini, True, (100, 230, 140)), (pan1_rect.x + 14, pan1_rect.bottom - 26))

        # Right Panel
        screen.blit(f_bold.render("[!] DEFENSIVE WEAKNESS: TAKES 2.0x", True, (255, 90, 80)), (pan2_rect.x + 14, pan2_rect.y + 12))
        screen.blit(f_bold.render(f"VULNERABLE TO: {cur_tactic['weakness']}", True, (255, 120, 110)), (pan2_rect.x + 14, pan2_rect.y + 36))
        screen.blit(f_small.render("Combat Advisory:", True, (255, 215, 80)), (pan2_rect.x + 14, pan2_rect.y + 60))

        _draw_wrapped_text(screen, f_body, cur_tactic["strategy"], (200, 215, 235), pan2_rect.x + 14, pan2_rect.y + 84, pan2_rect.width - 28, line_spacing=20, max_lines=4)

        if cur_tactic["weakness"].startswith("NONE"):
            def_mini = "Divine Immunity: Astral has no elemental weakness"
            screen.blit(f_micro.render(def_mini, True, (120, 220, 255)), (pan2_rect.x + 14, pan2_rect.bottom - 26))
        else:
            def_mini = f"Threat Alert: Beware of {cur_tactic['weakness']} attacks"
            screen.blit(f_micro.render(def_mini, True, (255, 120, 110)), (pan2_rect.x + 14, pan2_rect.bottom - 26))

        strip_rect = pygame.Rect(card_x + 30, card_rect.bottom - 130, card_w - 60, 80)
        pygame.draw.rect(screen, (22, 28, 44), strip_rect, border_radius=8)
        pygame.draw.rect(screen, (60, 80, 120), strip_rect, width=1, border_radius=8)

        cycle_str = "CYCLE: WRATH > SLOTH > GREED > GLUTTONY > LUST > PRIDE > ENVY > WRATH"
        screen.blit(f_bold.render(cycle_str, True, (255, 215, 80)), (strip_rect.x + 16, strip_rect.y + 10))
        screen.blit(f_small.render("ASTRAL LIGHT (IONO) DEALS 2.0x SUPER EFFECTIVE DAMAGE TO ALL 7 SINS", True, (120, 220, 255)), (strip_rect.x + 16, strip_rect.y + 34))
        screen.blit(f_small.render("Equip opposing counter moves in Tab 1 (Moves) before entering each Boss Chamber!", True, (180, 200, 225)), (strip_rect.x + 16, strip_rect.y + 54))

    # -------------------------------------------------------------
    # TAB 3: OBJECTIVES & BOSS INTEL (Clean Intel, Zero NPC Dialog)
    # -------------------------------------------------------------
    elif active_tab == 3:
        boss_count = get_boss_count(saved)
        boss_name = BOSS_ORDER[max(0, min(boss_count, len(BOSS_ORDER) - 1))]

        top_banner = pygame.Rect(card_x + 30, sep_y + 12, card_w - 60, 46)
        pygame.draw.rect(screen, (26, 34, 52), top_banner, border_radius=6)
        pygame.draw.rect(screen, (60, 80, 120), top_banner, width=1, border_radius=6)

        banner_s = f_bold.render(f"CAMPAIGN OBJECTIVE & UPCOMING BOSS INTEL (STAGE {boss_count + 1} OF 7)", True, (255, 215, 80))
        banner_sub = f_small.render(f"Active Sanctuary mission directives and tactical reconnaissance on {boss_name}.", True, (220, 230, 245))
        screen.blit(banner_s, (top_banner.x + 16, top_banner.y + 6))
        screen.blit(banner_sub, (top_banner.x + 16, top_banner.y + 26))

        BOSS_INTEL = {
            "Sloth": {
                "title": "BELPHEGOR, THE SLOTH", "element": "SLOTH", "spire": "Glacial Spire of Apathy",
                "weakness": "WRATH", "resistance": "SLOTH",
                "recommended": "Crescent Slash, Chillbreaker",
                "moves": ["Drowsy Mist (Induces Sleep)", "Glacial Slam (Heavy Physical)", "Deep Yawn (Heals 35% HP)", "Numbing Cold (Crit Special)"],
                "strategy": "Belphegor uses Drowsy Mist to put you to sleep and heals with Deep Yawn. Do NOT use Sloth moves. Strike with Wrath or Astral techniques for 2.0x super-effective damage."
            },
            "Greed": {
                "title": "MAMMON, THE GREED", "element": "GREED", "spire": "Gilded Vaults of Avarice",
                "weakness": "GLUTTONY", "resistance": "GREED",
                "recommended": "Heartrender, Caustic Burst",
                "moves": ["Gold Shower (Razor Coins)", "Midas Touch (Inflicts Stun)", "Coin Siphon (Heals HP)", "Bribe Strike (95 Pow Physical)"],
                "strategy": "Mammon siphons vitality and inflicts Stun to deal 30% bonus damage. Counter with Gluttony techniques to poison him and dissolve his golden shields."
            },
            "Gluttony": {
                "title": "BEELZEBUB, THE GLUTTONY", "element": "GLUTTONY", "spire": "Caustic Chasm of Famine",
                "weakness": "LUST", "resistance": "GLUTTONY",
                "recommended": "Sun Sovereign, Alluring Veil",
                "moves": ["Toxic Belch (75% Poison)", "Devour (HP Leech)", "Slime Quake (90 Pow Physical)", "Acid Melt (Lowers Defense)"],
                "strategy": "Beelzebub inflicts lethal Poison while eating to restore health. Deploy Lust techniques to charm and disrupt his feeding frenzy."
            },
            "Lust": {
                "title": "ASMODEUS, THE LUST", "element": "LUST", "spire": "Mirage Pavilion of Desire",
                "weakness": "PRIDE", "resistance": "LUST",
                "recommended": "Shadow Eclipse, Hubris Breaker",
                "moves": ["Alluring Gaze (90% Charm)", "Heart Pierce (Crit Special)", "Sweet Kiss (Drains HP)", "Lash of Passion (95 Pow)"],
                "strategy": "Asmodeus weaves illusions to charm you, causing attacks to fail. Strike with Pride techniques — resolute majesty shatters romantic mirages."
            },
            "Wrath": {
                "title": "SATAN, THE WRATH", "element": "WRATH", "spire": "Infernal Caldera of Fury",
                "weakness": "SLOTH", "resistance": "WRATH",
                "recommended": "Frost Lance, Chillbreaker",
                "moves": ["Inferno Slash (Inflicts Burn)", "Berserk Charge (95 Pow)", "Roar of Rage (+ATK Buff)", "Hellfire Flare (Special)"],
                "strategy": "Satan deals blistering physical damage and inflicts Burn. Cool his explosive momentum with Sloth techniques to extinguish his fury."
            },
            "Pride": {
                "title": "LUCIFER, THE PRIDE", "element": "PRIDE", "spire": "Obsidian Throne of Sovereignty",
                "weakness": "ENVY", "resistance": "PRIDE",
                "recommended": "Soul Cleave, Abyssal Mirror",
                "moves": ["Judgement Ray (100 Pow)", "Aegis (+DEF Buff)", "Hubris Cleave (Stun)", "Solar Burst (Holy Wave)"],
                "strategy": "Lucifer commands unmatched defensive stats. Exploit him with Envy techniques to mirror his arrogance back upon him."
            },
            "Envy": {
                "title": "LEVIATHAN, THE ENVY", "element": "ENVY", "spire": "Abyssal Maw of Jealousy",
                "weakness": "GREED", "resistance": "ENVY",
                "recommended": "Midas Shatter, Astral Nova",
                "moves": ["Mirror Wave (Reflects Damage)", "Soul Siphon (25% Drain)", "Abyssal Gaze (-ATK Debuff)", "Venomous Spite (Malice)"],
                "strategy": "Leviathan mirrors incoming damage and drains health. Overwhelm his shadowy jealous illusions with Greed techniques and Astral Nova."
            }
        }

        b_data = BOSS_INTEL.get(boss_name, BOSS_INTEL["Sloth"])

        col1_w = 470
        col1_rect = pygame.Rect(card_x + 30, top_banner.bottom + 12, col1_w, 396)
        pygame.draw.rect(screen, (20, 24, 36), col1_rect, border_radius=8)
        pygame.draw.rect(screen, (40, 50, 72), col1_rect, width=1, border_radius=8)

        screen.blit(f_bold.render("ACTIVE SANCTUARY MISSION", True, (255, 215, 80)), (col1_rect.x + 16, col1_rect.y + 12))
        screen.blit(f_small.render(f"Chapter {boss_count + 1} Target: {b_data['title']}", True, (140, 210, 255)), (col1_rect.x + 16, col1_rect.y + 32))

        steps = [
            ("1. ENTER CASTLE TRIAL SPIRE", "Pass through Boss Gateway on the Sanctuary dais.", (255, 220, 100)),
            ("2. RETRIEVE RUNIC KEYSTONE", "Parkour across floating spires to reach keystone.", (140, 220, 255)),
            ("3. UNSEAL BOSS GATEWAY", "Use Keystone to breach gate at spire's apex.", (180, 190, 220)),
            (f"4. VANQUISH {boss_name.upper()}", "Defeat the Sin Boss using counter techniques.", (255, 130, 130)),
            (f"5. CLAIM RUNE OF {boss_name.upper()}", "Unlock 2 new signature moves for your Grimoire.", (130, 230, 160)),
        ]
        sy = col1_rect.y + 56
        for title, detail, col in steps:
            s_box = pygame.Rect(col1_rect.x + 12, sy, col1_rect.width - 24, 54)
            pygame.draw.rect(screen, (24, 30, 46), s_box, border_radius=6)
            pygame.draw.rect(screen, (40, 52, 76), s_box, width=1, border_radius=6)
            screen.blit(f_bold.render(title, True, col), (s_box.x + 10, s_box.y + 8))
            _draw_wrapped_text(screen, f_micro, detail, (180, 190, 210), s_box.x + 10, s_box.y + 28, s_box.width - 20, max_lines=1)
            sy += 62

        col2_x = card_x + col1_w + 50
        col2_w = card_w - col1_w - 80
        col2_rect = pygame.Rect(col2_x, top_banner.bottom + 12, col2_w, 396)
        pygame.draw.rect(screen, (20, 24, 36), col2_rect, border_radius=8)
        elem_col = TYPE_COLORS.get(b_data["element"], (180, 180, 180))
        pygame.draw.rect(screen, elem_col, col2_rect, width=1, border_radius=8)

        screen.blit(f_bold.render(f"UPCOMING BOSS: {b_data['title']}", True, (255, 255, 255)), (col2_rect.x + 16, col2_rect.y + 12))
        lair_s = f_small.render(f"Lair: {b_data['spire']}", True, (180, 195, 215))
        aff_s = f_small.render(f"Affinity: [{b_data['element']}]", True, elem_col)
        screen.blit(lair_s, (col2_rect.x + 16, col2_rect.y + 32))
        screen.blit(aff_s, (col2_rect.right - aff_s.get_width() - 16, col2_rect.y + 32))

        vuln_box = pygame.Rect(col2_rect.x + 12, col2_rect.y + 54, col2_rect.width - 24, 76)
        pygame.draw.rect(screen, (24, 32, 50), vuln_box, border_radius=6)
        pygame.draw.rect(screen, (55, 75, 110), vuln_box, width=1, border_radius=6)
        screen.blit(f_bold.render(f"★ WEAKNESS: {b_data['weakness']} & ASTRAL (2.0x)", True, (255, 215, 80)), (vuln_box.x + 12, vuln_box.y + 8))
        screen.blit(f_small.render(f"RESISTANCE: {b_data['resistance']} (Deals halved 0.5x damage)", True, (255, 120, 120)), (vuln_box.x + 12, vuln_box.y + 30))
        screen.blit(f_small.render(f"Recommended: {b_data['recommended']}", True, (130, 220, 160)), (vuln_box.x + 12, vuln_box.y + 52))

        moves_box = pygame.Rect(col2_rect.x + 12, vuln_box.bottom + 8, col2_rect.width - 24, 114)
        pygame.draw.rect(screen, (24, 30, 46), moves_box, border_radius=6)
        pygame.draw.rect(screen, (45, 55, 80), moves_box, width=1, border_radius=8)
        screen.blit(f_bold.render("SIGNATURE TECHNIQUES & STATUS THREATS", True, (140, 210, 255)), (moves_box.x + 12, moves_box.y + 8))
        my = moves_box.y + 28
        for bm in b_data["moves"]:
            screen.blit(f_micro.render(f"• {bm}", True, (210, 220, 240)), (moves_box.x + 12, my))
            my += 20

        strat_box = pygame.Rect(col2_rect.x + 12, moves_box.bottom + 8, col2_rect.width - 24, 124)
        pygame.draw.rect(screen, (34, 28, 42), strat_box, border_radius=6)
        pygame.draw.rect(screen, (160, 110, 210), strat_box, width=1, border_radius=8)
        screen.blit(f_bold.render("COMBAT TACTICAL ADVISORY", True, (255, 215, 80)), (strat_box.x + 12, strat_box.y + 8))

        _draw_wrapped_text(screen, f_micro, b_data["strategy"], (230, 225, 245), strat_box.x + 12, strat_box.y + 30, strat_box.width - 24, line_spacing=19, max_lines=4)

    footer_rect = pygame.Rect(card_x + 30, card_rect.bottom - 44, card_w - 60, 32)
    pygame.draw.rect(screen, (12, 15, 24), footer_rect, border_radius=6)
    pygame.draw.rect(screen, (40, 48, 65), footer_rect, width=1, border_radius=6)

    nav_hint = "[1-4 / TAB] Switch Tabs    [CLICK / ENTER] Equip / Select    [ESC / E] Close"
    hint_s = f_small.render(nav_hint, True, (180, 190, 215))
    screen.blit(hint_s, hint_s.get_rect(center=footer_rect.center))


def _draw_npc_rune_menu(screen, room, cam_offset=(0, 0), save_slot=1):
    """Bridge for game loop: renders the full Sanctuary Shrine if active."""
    if not room.get("_npc_menu_active"):
        return
    draw_sanctuary_shrine_menu(screen, room, save_slot=save_slot)