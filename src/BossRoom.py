
import os
import json
import math
import pygame
import random
import time
from datetime import datetime

from .settings import ASSETS_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FLOOR_H
from .Combat import BOSS_ORDER, _list_image_files_in_dir, _resolve_asset_path, load_spritesheet_frames, _load_animation_states_from_dir, update_save_on_boss_defeat, CombatState, run_boss_combat_scene
try:
    from . import backend_client
except Exception:
    backend_client = None

# BossRoom-specific constants
GROUND_HEIGHT = 32                       
FLOOR_Y = 544  


BOSS_METADATA = {
    "Sloth":    {"max_hp": 80,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Sloth[C]"),    "frame_w": 32, "frame_h": 32, "cols": 5, "rows": 1, "scale": 2.0, "frame_ms": 120},
    "Pride":    {"max_hp": 180,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Pride[C]"),    "frame_w": 32, "frame_h": 32, "cols": 6, "rows": 1, "scale": 4.0, "frame_ms": 100, "y_offset": 12.5},
    "Wrath":    {"max_hp": 160,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Wrath[C]"),    "frame_w": 32, "frame_h": 32, "cols": 5, "rows": 1, "scale": 4.5, "frame_ms": 100, "y_offset": 10},
    "Envy":     {"max_hp": 200,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Envy[C]"),     "frame_w": 32, "frame_h": 32, "cols": 6, "rows": 1, "scale": 3.0, "frame_ms": 120, "y_offset": 10},
    "Gluttony": {"max_hp": 120,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Gluttony[C]"), "frame_w": 32, "frame_h": 32, "cols": 8, "rows": 1, "scale": 3.0, "frame_ms": 150, "y_offset": 15},
    "Lust":     {"max_hp": 140,  "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Lust[C]"),     "frame_w": 32, "frame_h": 32, "cols": 7, "rows": 1, "scale": 3.0, "frame_ms": 140, "y_offset": 10},
    "Greed":    {"max_hp": 100, "sprite_dir": os.path.join(ASSETS_PATH, "Character sprites", "Greed[C]"),    "frame_w": 32, "frame_h": 32, "cols": 5, "rows": 1, "scale": 5.0, "frame_ms": 120, "y_offset": 20},
}

BOSS_ROOM_LAYOUT = {
    "name": "BossRoom",
    "map_width_px": 1024,
    "map_height_px": 576,
    "tile_width": 32,
    "tile_height": 32,
    "collisions": [
        pygame.Rect(0, 544, 1024, 32),   
        pygame.Rect(-64, 0, 64, 576),    
        pygame.Rect(1024, 0, 64, 576),   
    ],
    "objects": {
        "spawn": pygame.Rect(96, 480, 32, 32),
        "boss": pygame.Rect(800, 448, 64, 96),
    },
}



def draw_full_ground(screen):
    """Ground drawing disabled for BossRoom — collisions remain but no visual ground strip."""
    return


def align_actor_to_floor(actor, x=None, floor_y=FLOOR_Y):
    """
    Places actor so its feet sit exactly on floor_y.
    - actor must have .rect attribute (pygame.Rect) and .image optionally used to size rect.
    - If x provided, will set actor's midbottom x coordinate to that.
    """
    try:
        actor.rect = actor.image.get_rect(midbottom=actor.rect.midbottom)
    except Exception:
        pass
    midx = actor.rect.midbottom[0] if x is None else int(x)
    actor.rect.midbottom = (midx, floor_y)


def make_room_from_layout(layout):
    room = dict(layout)
    room["walls"] = layout.get("collisions", [])
    return room


def choose_boss_index_from_save(saved_state):
    if not saved_state:
        return 0
    bd = saved_state.get("bosses_defeated", [])
    try:
        idx = int(len(bd))
    except Exception:
        idx = 0
    idx = max(0, min(idx, len(BOSS_ORDER) - 1))
    return idx


def make_boss_room(saved_state=None, spawn_player_pos=None):
    room = make_room_from_layout(BOSS_ROOM_LAYOUT)

    boss_idx = choose_boss_index_from_save(saved_state)
    boss_name = BOSS_ORDER[boss_idx]

    if spawn_player_pos and isinstance(spawn_player_pos, (tuple, list)) and len(spawn_player_pos) >= 2:
        room["objects"]["spawn"] = pygame.Rect(int(spawn_player_pos[0]), int(spawn_player_pos[1]), 32, 32)

    room["_boss_index"] = boss_idx
    room["_boss_name"] = boss_name

    brect = room.get("objects", {}).get("boss")
    if not brect:
        brect = pygame.Rect(400, room["map_height_px"] - 128, 64, 96)
        room.setdefault("objects", {})["boss"] = brect


    room.setdefault("shards", [])

    # ===================== create boss actor =====================
    meta = BOSS_METADATA.get(boss_name, {})

    FRAME_W  = meta.get("frame_w", 64)
    FRAME_H  = meta.get("frame_h", 64)
    SCALE    = meta.get("scale", 2.0)
    FRAME_MS = meta.get("frame_ms", 120)
    Y_OFFSET = meta.get("y_offset", 0)


    chars_base = os.path.join("Character sprites", f"{boss_name}[C]")
    candidate_dir = os.path.join(ASSETS_PATH, chars_base)
    if os.path.isdir(candidate_dir):
        files = _list_image_files_in_dir(candidate_dir)
        sprite_file = None
        for f in files:
            if '[Combat]' not in f:
                sprite_file = f
                break
        if sprite_file:
            sheet_rel = os.path.join(chars_base, sprite_file)
        else:
            sheet_rel = os.path.join(chars_base, f"{boss_name}.png")
    else:
        try1 = os.path.join("Character sprites", boss_name, f"{boss_name}.png")
        try2 = os.path.join("Character sprites", boss_name, f"{boss_name}.png")
        if _resolve_asset_path(try1):
            sheet_rel = try1
        else:
            sheet_rel = try2

    room_boss_actor = BossInRoom(
        boss_name,
        image_source=sheet_rel,
        frame_size=(FRAME_W, FRAME_H),
        scale=SCALE,
        frame_ms=FRAME_MS,
        interact_radius=120,
        pos_midbottom=(brect.centerx, brect.bottom + Y_OFFSET)
    )

    room_entities = room.get("room_entities") or pygame.sprite.Group()
    room_entities.add(room_boss_actor)
    room["room_entities"] = room_entities
    # ==============================================================

    # Background image for boss room (Da Window Room)(In future updates maybe i could load different backgrounds for different bosses. Future Scope :DDD)
    room["bg_image"] = "bossroom_bg.png"
    return room

class Boss(pygame.sprite.Sprite):
    """Boss sprite with NPC-like animation state handling.

    Methods similar to your NPC:
      - set_state(name, loop=True, reset=True)
      - update(dt_ms, player)
      - draw_health_bar(surface, cam)

    Loading behaviour:
      - tries metadata sprite_dir first, then Character sprites/<Name> and Character sprites/<Name>[C]
      - builds animation states from subfolders or a flat folder
    """
    def __init__(self, index, name, metadata=None, x=None, y=None):
        super().__init__()
        self.index = int(index)
        self.name = str(name)
        self.meta = metadata or BOSS_METADATA.get(self.name, {})
        self.max_hp = int(self.meta.get("max_hp", 50))
        self.hp = self.max_hp

        self.animations = {}  
        self.state = None
        self.state_loop = True
        self.frame_idx = 0
        self.frame_timer = 0  

        candidates = []
        meta_dir = self.meta.get("sprite_dir")
        if meta_dir:
            candidates.append(meta_dir)
        chars_root = os.path.join(ASSETS_PATH, "Character sprites")
        candidates.append(os.path.join(chars_root, self.name))
        candidates.append(os.path.join(chars_root, f"{self.name}[C]"))

        loaded = False
        for d in candidates:
            sheet_path = os.path.join(d, "sheet.png")
            if not os.path.exists(sheet_path):
                sheet_path = os.path.join(d, f"{self.name}.png")
            if os.path.exists(sheet_path):
                meta_fw = int(self.meta.get("frame_w", 0)) or None
                meta_fh = int(self.meta.get("frame_h", 0)) or None
                meta_cols = int(self.meta.get("cols", 0)) or None
                meta_rows = int(self.meta.get("rows", 0)) or None
                meta_scale = float(self.meta.get("scale", 1.0)) or 1.0

                if not meta_fw or not meta_fh:
                    try:
                        tmp_img = pygame.image.load(sheet_path).convert_alpha()
                        sw, sh = tmp_img.get_size()
                        if sw % sh == 0:
                            meta_fh = sh
                            meta_fw = sh
                        else:
                            for cand in (64, 48, 32, 80, 96, 16):
                                if sw % cand == 0:
                                    meta_fw = cand
                                    meta_fh = cand if sh % cand == 0 else sh
                                    break
                            if not meta_fw:
                                meta_fh = sh
                                meta_fw = sw if sw == sh else (sw // max(1, (sw // 32)))
                    except Exception:
                        meta_fw, meta_fh = 32, 32

                frames = load_spritesheet_frames(
                    sheet_path,
                    frame_width=meta_fw,
                    frame_height=meta_fh,
                    cols=meta_cols,
                    rows=meta_rows,
                    scale=meta_scale
                )
                if frames:
                    self.animations = {"idle": {"frames": frames, "frame_ms": int(self.meta.get("frame_ms", 90))}}
                    loaded = True
                    break
            states = _load_animation_states_from_dir(d)
            if states:
                self.animations = states
                loaded = True
                break

        if not loaded:
            surf = pygame.Surface((64, 96), pygame.SRCALPHA)
            pygame.draw.rect(surf, (180, 40, 40), surf.get_rect())
            try:
                f = pygame.font.Font(None, 18)
            except Exception:
                f = pygame.font.SysFont(None, 18)
            label = f.render(self.name[:10], True, (255, 255, 255))
            surf.blit(label, (6, 6))
            self.animations = {"idle": {"frames": [surf], "frame_ms": 90}}

        default_state = "idle" if "idle" in self.animations else next(iter(self.animations.keys()))
        self.set_state(default_state, loop=True, reset=True)

        w, h = self.image.get_size()
        if x is None or y is None:
            x = 800
            y = 480
        self.rect = self.image.get_rect(midbottom=(x, y))

        self._attack_cooldown_ms = 1400
        self._last_attack_time = pygame.time.get_ticks() - 9999
        self._dead = False

    def set_state(self, state_name, loop=True, reset=True):
        """Switch animation state like NPCs do."""
        if state_name not in self.animations:
            return False
        if self.state == state_name and not reset:
            return True
        self.state = state_name
        self.state_loop = loop
        self.frame_idx = 0
        self.frame_timer = 0
        state = self.animations[state_name]
        self.frame_ms = int(state.get("frame_ms", 90))
        self.image = state["frames"][0]
        return True

    def _advance_animation(self, dt_ms):
        if not self.state:
            return
        state = self.animations.get(self.state)
        if not state:
            return
        frames = state["frames"]
        if len(frames) <= 1:
            return
        self.frame_timer += dt_ms
        while self.frame_timer >= self.frame_ms:
            self.frame_timer -= self.frame_ms
            self.frame_idx += 1
            if self.frame_idx >= len(frames):
                if self.state_loop:
                    self.frame_idx = 0
                else:
                    self.frame_idx = len(frames) - 1
            mid = self.rect.midbottom
            self.image = frames[self.frame_idx]
            self.rect = self.image.get_rect()
            self.rect.midbottom = mid

    def take_damage(self, amount):
        try:
            self.hp -= int(amount)
        except Exception:
            self.hp -= amount
        if self.hp <= 0 and not self._dead:
            self._dead = True
            self.on_defeated()

    def on_defeated(self):
        self.killed_at = datetime.now().isoformat()

    def update(self, dt_ms, player=None):
        self._advance_animation(dt_ms)

        now = pygame.time.get_ticks()
        if player and now - self._last_attack_time > self._attack_cooldown_ms:
            if abs(self.rect.centerx - player.rect.centerx) < 220:
                if "attack" in self.animations:
                    self.set_state("attack", loop=False, reset=True)
                self._last_attack_time = now

    def draw_health_bar(self, surface, cam=(0, 0)):
        ox, oy = cam
        bx = self.rect.x - ox
        by = self.rect.y - oy - 10
        w = max(40, self.rect.width)
        h = 6
        back = pygame.Rect(bx, by, w, h)
        pygame.draw.rect(surface, (60, 60, 60), back)
        if self.max_hp > 0:
            filled_w = int(w * max(0.0, min(1.0, float(self.hp) / float(self.max_hp))))
            pygame.draw.rect(surface, (200, 50, 50), (bx, by, filled_w, h))




# ---------------- BossInRoom actor ----------------
class BossInRoom(pygame.sprite.Sprite):
    """
    A light actor placed in the room. Animates idle frames from a supplied
    spritesheet path and exposes .hp/.max_hp/.take_damage/.name for the combat system.
    """
    def __init__(self, name, image_source, frame_size=None, frame_ms=120, scale=1.0, interact_radius=160, **kwargs):
        """
        name: string id
        image_source: path to a file (sheet or single image) OR list of image paths
        frame_size: tuple (frame_w, frame_h) when using a spritesheet; if None tries to infer
        frame_ms: milliseconds per frame
        scale: float to scale frames by
        """
        super().__init__()
        self.name = name
        self.frame_ms = int(frame_ms) if frame_ms else 120
        self.current_scale = float(scale) if scale else 1.0
        self.interact_radius = int(interact_radius)

        meta = BOSS_METADATA.get(self.name, {})
        self.max_hp = meta.get("max_hp", 50)
        self.hp = self.max_hp

        self._frames = []
        self._frame_idx = 0
        self._frame_timer = 0
        self.show_prompt = False

        self._load_frames_from_source(image_source, frame_size)

        if not self._frames:
            fallback = pygame.Surface((32, 32), pygame.SRCALPHA)
            self._frames = [fallback]

        self.image = self._frames[self._frame_idx]
        self.rect = self.image.get_rect()
        self.rect.midbottom = kwargs.get("pos_midbottom", self.rect.midbottom)

        try:
            self.font = pygame.font.Font(None, 16)
        except Exception:
            self.font = pygame.font.SysFont(None, 16)
        e_surf = self.font.render("E", True, (255,255,255))
        self.e_bg = pygame.Surface((e_surf.get_width()+8, e_surf.get_height()+6), pygame.SRCALPHA)
        pygame.draw.rect(self.e_bg, (60,60,60,220), self.e_bg.get_rect(), border_radius=4)
        pygame.draw.rect(self.e_bg, (220,220,220), self.e_bg.get_rect(), 1, border_radius=4)
        self.e_bg.blit(e_surf, (4,3))

    def _load_frames_from_source(self, source, frame_size=None):
        """
        Populates self._frames with pygame.Surface objects.
        - If source is list/tuple: load each image path individually.
        - If source is a single image path: try to detect spritesheet vs single frame.
          If frame_size present or the image can be evenly divided into tiles, slice it.
        IMPORTANT: clears self._frames before populating to avoid duplicates.
        """
        self._frames.clear()

        def _safe_load(path):
            resolved = _resolve_asset_path(path)
            if not resolved:
                print(f"[BossInRoom] failed load {path}: no resolved path")
                return None
            try:
                img = pygame.image.load(resolved).convert_alpha()
                return img
            except Exception as e:
                print(f"[BossInRoom] failed load {resolved}: {e}")
                return None

        if isinstance(source, (list, tuple)):
            for p in source:
                surf = _safe_load(p)
                if surf is None:
                    continue
                if self.current_scale != 1.0:
                    w = int(surf.get_width() * self.current_scale)
                    h = int(surf.get_height() * self.current_scale)
                    surf = pygame.transform.scale(surf, (w, h))
                self._frames.append(surf)
            return

        if isinstance(source, str):
            resolved = _resolve_asset_path(source)
            if resolved and os.path.isdir(resolved):
                states = _load_animation_states_from_dir(resolved)
                if states:
                    st = states.get("idle") or next(iter(states.values()))
                    self._frames = st["frames"][:]
                    self.frame_ms = int(st.get("frame_ms", self.frame_ms))
                return
            else:
                sheet = _safe_load(source)
                if sheet is None:
                    return

            sw, sh = sheet.get_width(), sheet.get_height()

            if frame_size:
                fw, fh = int(frame_size[0]), int(frame_size[1])
            else:
                fw = None
                fh = None
                for cols in range(2, 9):
                    if sw % cols == 0:
                        fw = sw // cols
                        break
                if fw is None:
                    for rows in range(2, 9):
                        if sh % rows == 0:
                            fh = sh // rows
                            break
                if fw is None and fh is not None:
                    fw = fh
                if fh is None and fw is not None:
                    fh = fw

            if not fw or not fh or (fw == sw and fh == sh):
                if self.current_scale != 1.0:
                    w = int(sw * self.current_scale)
                    h = int(sh * self.current_scale)
                    sheet = pygame.transform.scale(sheet, (w, h))
                self._frames.append(sheet)
                return

            cols = sw // fw
            rows = sh // fh

            if cols * rows <= 1:
                if self.current_scale != 1.0:
                    w = int(sw * self.current_scale)
                    h = int(sh * self.current_scale)
                    sheet = pygame.transform.scale(sheet, (w, h))
                self._frames.append(sheet)
                return

            for r in range(rows):
                for c in range(cols):
                    rect = pygame.Rect(c * fw, r * fh, fw, fh)
                    frame_surf = pygame.Surface((fw, fh), pygame.SRCALPHA)
                    frame_surf.blit(sheet, (0, 0), rect)
                    if self.current_scale != 1.0:
                        w = int(fw * self.current_scale)
                        h = int(fh * self.current_scale)
                        frame_surf = pygame.transform.scale(frame_surf, (w, h))
                    self._frames.append(frame_surf)

    def take_damage(self, amount):
        self.hp = max(0, self.hp - int(amount))

    def update(self, dt_ms=None, player=None):
        """
        Animate (advance index) using dt_ms (milliseconds since last frame).
        Preserves midbottom so sprite doesn't float when frame sizes change.
        """
        try:
            dt = int(dt_ms) if dt_ms is not None else 16
        except Exception:
            dt = 16

        if len(self._frames) > 1:
            frame_ms = int(self.frame_ms) if getattr(self, "frame_ms", None) else 120
            self._frame_timer = getattr(self, "_frame_timer", 0) + dt
            advanced = False
            while self._frame_timer >= frame_ms:
                self._frame_timer -= frame_ms
                self._frame_idx = (self._frame_idx + 1) % len(self._frames)
                advanced = True
            if advanced:
                prev_mid = self.rect.midbottom
                self.image = self._frames[self._frame_idx]
                self.rect = self.image.get_rect()
                self.rect.midbottom = prev_mid
        else:
            if self._frames:
                self.image = self._frames[0]

        if player is not None:
            dx = self.rect.centerx - player.rect.centerx
            dy = self.rect.centery - player.rect.centery
            self.show_prompt = (dx * dx + dy * dy) <= (self.interact_radius * self.interact_radius)

    def draw_prompt(self, surface, font, cam=(0,0), offset=(0,0)):
        """Draw the 'E' prompt in screen space using camera and offset, same as NPC."""
        if not self.show_prompt:
            return
        ox, oy = offset
        cam_x, cam_y = cam
        sx = int(self.rect.centerx - cam_x + ox)
        sy = int(self.rect.top - cam_y + oy)

        e_copy = self.e_bg.copy()
        surface.blit(e_copy, (sx - e_copy.get_width()//2, sy - 6 - e_copy.get_height()))




def update_boss_room(room, dt_ms, player, events, screen, font, clock, save_slot):
    """Update boss room entities and handle E key interaction to start dialog/combat."""
    if room.get("_in_combat"):
        return None
    room_entities = room.get("room_entities")
    if not room_entities:
        return None

    for ent in room_entities:
        ent.update(dt_ms, player)

    for event in events:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init()
                sound_path = os.path.join(ASSETS_PATH, "Music", "E_click.mp3")
                if os.path.exists(sound_path):
                    s = pygame.mixer.Sound(sound_path)
                    try:
                        from .SaveRoom import load_options
                        opts = load_options()
                        vol = float(opts.get("sfx_volume", 0.6))
                    except Exception:
                        vol = 0.6
                    s.set_volume(max(0.0, min(1.0, vol)))
                    s.play()
            except Exception:
                pass
            for ent in room_entities:
                if isinstance(ent, BossInRoom) and ent.show_prompt:
                    room["_suspend_entities"] = True
                    room["_in_combat"] = True

                    try:
                        player_won, return_to_save = run_boss_combat_scene(screen, clock, font, player, ent, save_slot)
                    finally:
                        room["_in_combat"] = False
                        room["_suspend_entities"] = False
                    if player_won or return_to_save:
                        try:
                            room["room_entities"].remove(ent)
                        except Exception:
                            pass
                        return player_won, "return_to_save"
    return None

def draw_boss_room_entities(room, screen, font, cam=(0,0), offset=(0,0)):
    if room.get("_suspend_entities") or room.get("_in_combat"):
        return

    cam_x, cam_y = cam
    ox, oy = offset
    ents = room.get("room_entities")
    if not ents:
        return

    for ent in ents:
        sx = ent.rect.x - cam_x + ox
        sy = ent.rect.y - cam_y + oy
        screen.blit(ent.image, (int(sx), int(sy)))

        if getattr(ent, "show_prompt", False):
            try:
                ent.draw_prompt(screen, font, cam=cam, offset=offset)
            except Exception:
                pass
