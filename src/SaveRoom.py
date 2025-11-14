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

from .settings import ASSETS_PATH, FONT_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FPS, ROOM_COLOR_DEFAULT
from .player import Player

try:
    from . import backend_client
except Exception:
    backend_client = None

# ---------- Save message state ----------
_SAVE_MSG = ""            
_SAVE_MSG_UTC = 0         
_SAVE_MSG_MS = 1500       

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
    NPC that shows only an 'E' prompt when the player is near.
    Press E to start dialog; press E again to advance line-by-line.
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
        self._e_down = False
        self.rune_offer_mode = False
        try:
            self.font = pygame.font.Font(FONT_PATH, 16)
        except Exception:
            self.font = pygame.font.SysFont(None, 16)
        e_surf = self.font.render("E", True, (255,255,255))
        self.e_bg = pygame.Surface((e_surf.get_width()+8, e_surf.get_height()+6), pygame.SRCALPHA)
        pygame.draw.rect(self.e_bg, (60,60,60,220), self.e_bg.get_rect(), border_radius=4)
        pygame.draw.rect(self.e_bg, (220,220,220), self.e_bg.get_rect(), 1, border_radius=4)
        self.e_bg.blit(e_surf, (4,3))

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

    def draw(self, surface, cam_offset=(0,0)):
        ox, oy = cam_offset
        surface.blit(self.image, (self.rect.x - ox, self.rect.y - oy))

        if self._dialog_active and self.dialog:
            raw_txt = self.dialog[self._dialog_index]
            is_prompt = (raw_txt == getattr(self, "_rune_prompt_marker", "<RUNE_PROMPT>"))
            display_txt = "" if is_prompt else raw_txt

            surf = self.font.render(display_txt, True, (255,255,255))
            box_w = surf.get_width() + 24
            if is_prompt and box_w < 400:
                box_w = 440
            box_h = surf.get_height() + 16
            bx = self.rect.centerx - ox - box_w // 2
            by = self.rect.top - oy - box_h - 6

            
            if bx < 6:
                bx = 6
            if bx + box_w > SCREEN_WIDTH - 6:
                bx = SCREEN_WIDTH - box_w - 6
            
            if by < 6:
                by = 6

            bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            bg.fill((0,0,0,180))
            surface.blit(bg, (bx, by))
            pygame.draw.rect(surface, (180,150,60), (bx, by, box_w, box_h), 2)
            
            if not is_prompt:
                surface.blit(surf, (bx + 12, by + 8))
            else:
                
                header_f = None
                try:
                    header_f = pygame.font.Font(FONT_PATH, 14)
                except Exception:
                    header_f = pygame.font.SysFont(None, 14)
                header_s = header_f.render("A new Rune has been acquired.", True, (230,230,230))
                surface.blit(header_s, (bx + 12, by + 8))

            try:
                if is_prompt:
                    header_f = None
                    try:
                        header_f = pygame.font.Font(FONT_PATH, 14)
                    except Exception:
                        header_f = pygame.font.SysFont(None, 14)
                    header_s = header_f.render("A new Rune has been acquired.", True, (230,230,230))


                    min_box_w = 480
                    header_w = header_s.get_width() + 24
                    box_w = max(min_box_w, header_w, 440)

                    bx = self.rect.centerx - ox - box_w // 2
                    if bx < 12:
                        bx = 12
                    if bx + box_w > SCREEN_WIDTH - 12:
                        bx = SCREEN_WIDTH - box_w - 12

                    surface.blit(header_s, (bx + 12, by + 8))

                    
                    check_txt = self.font.render("Check Rune Inventory", True, (255,255,255))
                    skip_txt  = self.font.render("Not Now", True, (255,255,255))
                    pad = 12
                    btn_gap = 8

                    
                    check_w = check_txt.get_width() + pad*2
                    skip_w  = skip_txt.get_width() + pad*2

                    total_w = check_w + btn_gap + skip_w
                    btn_bx = bx + (box_w - total_w) // 2  # center in box
                    btn_by = by + box_h - (check_txt.get_height() + pad) - 12

                    check_rect = pygame.Rect(btn_bx, btn_by, check_w, check_txt.get_height() + pad)
                    skip_rect  = pygame.Rect(btn_bx + check_w + btn_gap, btn_by, skip_w, check_txt.get_height() + pad)

                    # draw
                    pygame.draw.rect(surface, (40,120,40), check_rect, border_radius=6)
                    pygame.draw.rect(surface, (120,40,40), skip_rect, border_radius=6)
                    surface.blit(check_txt, check_txt.get_rect(center=check_rect.center))
                    surface.blit(skip_txt,  skip_txt.get_rect(center=skip_rect.center))


                    self._last_prompt_buttons = {"check": check_rect, "skip": skip_rect}
                else:

                    self._last_prompt_buttons = {}
            except Exception:
                self._last_prompt_buttons = {}

        else:

            if self.show_dialog_prompt:
                e_copy = self.e_bg.copy()
                surface.blit(e_copy, (self.rect.centerx - ox - e_copy.get_width()//2, self.rect.top - oy - e_copy.get_height() - 6))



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

def on_shard_collected(player, room):
    """Debug function to collect all shards in the room."""
    if not room.get("shards"):
        return
    for shard in room["shards"][:]:
        player.shard_count = getattr(player, "shard_count", 0) + 1
        room["shards"].remove(shard)
        # optional sfx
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
        # persist shard_count
        try:
            cur = load_local_slot(SELECTED_SAVE_SLOT) or {}
            cur["shard_count"] = player.shard_count
            save_local_slot(SELECTED_SAVE_SLOT, cur)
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
    door_color = (255, 255, 255)  
    pygame.draw.rect(screen, door_color, BOSS_DOOR_RECT, border_radius=4)
    try:
        f = pygame.font.Font(FONT_PATH, 16)
    except Exception:
        f = pygame.font.SysFont(None, 16)
    e_surf = f.render("E", True, (255,255,255))
    e_bg = pygame.Surface((e_surf.get_width()+8, e_surf.get_height()+6), pygame.SRCALPHA)
    pygame.draw.rect(e_bg, (60,60,60,220), e_bg.get_rect(), border_radius=4)
    pygame.draw.rect(e_bg, (220,220,220), e_bg.get_rect(), 1, border_radius=4)
    e_bg.blit(e_surf, (4,3))
    e_x = BOSS_DOOR_RECT.centerx - e_bg.get_width() // 2
    e_y = BOSS_DOOR_RECT.top - e_bg.get_height() - 10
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
        proximity_rect = npc.rect.inflate(60, 20)
        near_npc = player.rect.colliderect(proximity_rect)

        if near_npc and keys[pygame.K_e] and len(saved.get("bosses_defeated", [])) > 0 and False:
            if not current_room.get("_npc_e_down", False):
                current_room["_npc_e_down"] = True
                current_room["_npc_menu_active"] = not current_room["_npc_menu_active"]
                if current_room["_npc_menu_active"]:
                    current_room["_npc_menu_index"] = 0
        else:
            current_room["_npc_e_down"] = False

        try:
            if getattr(npc, "_dialog_active", False):
                idx = getattr(npc, "_dialog_index", 0)
                dlg = getattr(npc, "dialog", []) or []
                if 0 <= idx < len(dlg) and dlg[idx] == getattr(npc, "_rune_prompt_marker", "<RUNE_PROMPT>"):
                    mx, my = pygame.mouse.get_pos()
                    mpressed = pygame.mouse.get_pressed()[0]  
                    btns = getattr(npc, "_last_prompt_buttons", {}) or {}
                    check_r = btns.get("check")
                    skip_r = btns.get("skip")


                    if mpressed and check_r and check_r.collidepoint(mx, my):
                        saved_slot_data = load_local_slot(save_slot) or {}
                        if len(saved_slot_data.get("bosses_defeated", [])) == 0:
                            if screen and clock:
                                _show_temp_popup(screen, clock, "You can only swap runes after a boss fight")
                        else:
                            pygame.event.clear()  
                            npc._dialog_active = False
                            current_room["_npc_menu_active"] = True
                            current_room["_npc_menu_index"] = 0
                            current_room["_menu_from_dialog"] = True
                            current_room["_resume_npc_after_menu"] = True
                            current_room["_npc_resume_index"] = idx
                    elif mpressed and skip_r and skip_r.collidepoint(mx, my):
                        pygame.event.clear()
                        try:
                            npc.advance_dialog()
                        except Exception:
                            nid = getattr(npc, "_dialog_index", 0) + 1
                            if nid >= len(getattr(npc, "dialog", [])):
                                npc._dialog_active = False
                                npc._dialog_index = 0
                            else:
                                npc._dialog_index = nid

                        try:
                            saved = load_local_slot(save_slot) or {}
                            saved.pop("last_obtained_rune", None)
                            saved["has_seen_rune_dialog"] = True
                            save_local_slot(save_slot, saved)
                        except Exception:
                            pass
        except Exception:
            pass

    if current_room.get("_npc_menu_active"):

        try:
            saved_runes = (load_local_slot(save_slot) or {}).get("runes", []) or []
        except Exception:
            saved_runes = []
        if not saved_runes:
            saved_runes = getattr(player, "runes", []) or []
        if keys[pygame.K_UP]:
            if not current_room.get("_npc_nav_up_down", False):
                current_room["_npc_menu_index"] = max(0, current_room["_npc_menu_index"] - 1)
                current_room["_npc_nav_up_down"] = True
        else:
            current_room["_npc_nav_up_down"] = False

        if keys[pygame.K_DOWN]:
            if not current_room.get("_npc_nav_down_down", False):
                if saved_runes:
                    current_room["_npc_menu_index"] = min(len(saved_runes) - 1, current_room["_npc_menu_index"] + 1)
                current_room["_npc_nav_down_down"] = True
        else:
            current_room["_npc_nav_down_down"] = False

        if keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER]:
            if not current_room.get("_npc_confirm_down", False):
                idx = int(current_room["_npc_menu_index"])
                if saved_runes and 0 <= idx < len(saved_runes):
                    chosen = saved_runes[idx]
                    player.equipped_rune = chosen
                    try:
                        cur = load_local_slot(save_slot) or {}
                        for i, r in enumerate(cur.get("runes", [])):
                            r["equipped"] = (i == idx)
                        cur["equipped_rune"] = chosen
                        save_local_slot(save_slot, cur)
                        player.runes = cur.get("runes", [])
                    except Exception:
                        pass

                    npc.dialog = [f"I see. {chosen.get('name')} is now equipped."] + list(getattr(npc, "dialog", []))
                current_room["_npc_menu_active"] = False
                current_room["_npc_confirm_down"] = True
                if current_room.get("_menu_from_dialog"):
                    if npc:
                        npc.advance_dialog()
                    current_room["_menu_from_dialog"] = False
        else:
            current_room["_npc_confirm_down"] = False

        if keys[pygame.K_ESCAPE]:
            if not current_room.get("_npc_escape_down", False):
                current_room["_npc_menu_active"] = False
                current_room["_npc_escape_down"] = True
        else:
            current_room["_npc_escape_down"] = False

        try:
            if pygame.mouse.get_pressed()[0]:
                mx, my = pygame.mouse.get_pos()
                close_rect = current_room.get("_npc_menu_close_rect")
                if close_rect and isinstance(close_rect, pygame.Rect) and close_rect.collidepoint(mx, my):
                    pygame.event.clear()
                    current_room["_npc_menu_active"] = False
                    current_room["_npc_escape_down"] = True
        except Exception:
            pass

        if not current_room.get("_npc_menu_active") and current_room.get("_menu_from_dialog"):
            try:
                if npc and current_room.get("_resume_npc_after_menu"):
                    resume_idx = int(current_room.get("_npc_resume_index", getattr(npc, "_dialog_index", 0)))
                    next_idx = resume_idx + 1
                    if next_idx >= len(getattr(npc, "dialog", [])):
                        npc._dialog_active = False
                        npc._dialog_index = 0
                    else:
                        npc._dialog_active = True
                        npc._dialog_index = next_idx
                else:
                    if npc:
                        npc.advance_dialog()
            except Exception:
                pass
            current_room["_menu_from_dialog"] = False
            current_room["_resume_npc_after_menu"] = False
            current_room["_npc_resume_index"] = None
            try:
                saved = load_local_slot(save_slot) or {}
                saved.pop("last_obtained_rune", None)
                saved["has_seen_rune_dialog"] = True
                save_local_slot(save_slot, saved)
            except Exception:
                pass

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
                try:
                    cur = load_local_slot(save_slot) or {}
                    cur["shard_count"] = player.shard_count
                    save_local_slot(save_slot, cur)
                except Exception:
                    pass

    return current_room


def draw_rune_inventory(screen, saved, selected_index=0, font_title=None, font_body=None, room=None):

    try:
        font_title = font_title or pygame.font.Font(FONT_PATH, 44)
        font_body = font_body or pygame.font.Font(FONT_PATH, 20)
    except Exception:
        font_title = font_title or pygame.font.SysFont(None, 44)
        font_body = font_body or pygame.font.SysFont(None, 20)

    sw, sh = screen.get_size()
    overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
    overlay.fill((0,0,0,200))
    screen.blit(overlay, (0,0))

    title_surf = font_title.render("Rune Inventory", True, (255,255,255))
    screen.blit(title_surf, (sw//2 - title_surf.get_width()//2, 24))

    runes = saved.get("runes", []) or []
    left_x = 64
    top_y = 96
    gap_y = 40

    
    for i, r in enumerate(runes):
        name = r.get("name", "Unnamed Rune")
        color = (255, 255, 255)

        if r.get("equipped", False):
            color = (180, 220, 120)  
        if i == selected_index:

            rect = pygame.Rect(left_x-8, top_y + i*gap_y - 6, 380, gap_y - 4)
            if r.get("equipped", False):
                pygame.draw.rect(screen, (30,60,30,180), rect) 
                pygame.draw.rect(screen, (100,200,100), rect, 2)  
            else:
                pygame.draw.rect(screen, (30,30,40,180), rect)
                pygame.draw.rect(screen, (200,180,50), rect, 2)
            color = (255,255,255)
        name_surf = font_body.render(name, True, color)
        screen.blit(name_surf, (left_x, top_y + i*gap_y))

    
    desc_x = sw//2 + 40
    icon_x = sw//2 - 80
    icon_y = sh//2 - 40

    if runes:
        cur = runes[selected_index % len(runes)]
        icon = cur.get("_img_surf")
        if icon is None and cur.get("img_path"):
            try:
                icon = pygame.image.load(cur["img_path"]).convert_alpha()
                target_w = 120
                w, h = icon.get_size()
                scale = target_w/float(w)
                icon = pygame.transform.smoothscale(icon,(int(w*scale), int(h*scale)))
                cur["_img_surf"] = icon
            except Exception:
                icon = None
        if icon:
            icon_rect = icon.get_rect(center=(icon_x+60, icon_y+60))
            screen.blit(icon, icon_rect.topleft)
            pygame.draw.rect(screen, (200,120,40), icon_rect.inflate(8,8), 3)

        desc = cur.get("description", cur.get("desc", "No description available."))
        lines = wrap_text(desc, font_body, sw//2 - 120)
        yy = sh//2 - 40
        for ln in lines:
            surf = font_body.render(ln, True, (220,220,220))
            screen.blit(surf, (desc_x, yy))
            yy += surf.get_height() + 6

    
    close_surf = font_body.render("Close", True, (255,255,255))
    close_rect = close_surf.get_rect(center=(sw//2, sh - 72))
    screen.blit(close_surf, close_rect.topleft)
    if room is not None:
        room["_npc_menu_close_rect"] = close_rect



def _draw_npc_rune_menu(screen, room, cam_offset=(0,0), save_slot=1):
    if not room.get("_npc_menu_active"):
        return
    try:
        cur = load_local_slot(save_slot) or {}
    except Exception:
        cur = {}
    draw_rune_inventory(screen, cur, selected_index=room.get("_npc_menu_index", 0), room=room)