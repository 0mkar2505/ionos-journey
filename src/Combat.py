import pygame, os, random, time, json, math
from datetime import datetime
from typing import Optional, List, Tuple, Dict
from .settings import ASSETS_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FONT_PATH, play_sfx
from .battle_system import (
    BattleActor, Move, DamageResult, calculate_attack,
    create_player_moves, create_boss_moves,
    create_battle_actor_for_player, create_battle_actor_for_boss,
    ELEMENT_PHYSICAL, ELEMENT_ASTRAL, ELEMENT_WRATH, ELEMENT_SLOTH,
    ELEMENT_GREED, ELEMENT_GLUTTONY, ELEMENT_LUST, ELEMENT_PRIDE, ELEMENT_ENVY,
    TYPE_COLORS, STATUS_COLORS, STATUS_BURN, STATUS_SLEEP, STATUS_POISON, STATUS_CHARM, STATUS_STUN
)

try:
    from . import backend_client
except Exception:
    backend_client = None

try:
    from .SaveRoom import show_boss_intro
except Exception:
    show_boss_intro = None

def show_fade_messages(screen, clock, messages, font_size=28, hold_ms=900):
    """Show each string in messages one at a time with fade-in, hold, fade-out."""
    try:
        font = pygame.font.Font(FONT_PATH, font_size)
    except Exception:
        font = pygame.font.SysFont(None, font_size)

    sw, sh = screen.get_size()

    for msg in messages:
        surf = font.render(msg, True, (230,230,230))
        pad_x, pad_y = 32, 18
        bg_w, bg_h = surf.get_width() + pad_x, surf.get_height() + pad_y
        bg = pygame.Surface((bg_w, bg_h), pygame.SRCALPHA)

        # fade in
        for a in range(0, 256, 18):
            bg.fill((8, 8, 12, a))
            ts = surf.copy(); ts.set_alpha(a)
            screen.fill((0,0,0))
            screen.blit(bg, ((sw-bg_w)//2, (sh-bg_h)//2))
            screen.blit(ts, (sw//2 - surf.get_width()//2, sh//2 - surf.get_height()//2))
            pygame.display.flip()
            clock.tick(60)

        # hold
        pygame.time.delay(hold_ms)

        # fade out
        for a in range(255, -1, -18):
            bg.fill((8, 8, 12, a))
            ts = surf.copy(); ts.set_alpha(a)
            screen.fill((0,0,0))
            screen.blit(bg, ((sw-bg_w)//2, (sh-bg_h)//2))
            screen.blit(ts, (sw//2 - surf.get_width()//2, sh//2 - surf.get_height()//2))
            pygame.display.flip()
            clock.tick(60)

# Main boss order
BOSS_ORDER = ["Sloth", "Greed", "Gluttony", "Lust", "Wrath", "Pride", "Envy"]

BOSS_MUSIC = {
    "Sloth": "New Machines (Sloth).mp3",
    "Greed": "Black Knife (Greed).mp3",
    "Gluttony": "Head First (Gluttony).mp3",
    "Lust": "Oort Cloud (Lust).mp3",
    "Wrath": "Nights (Wrath).mp3",
    "Pride": "BIG SHOT (Pride).mp3",
    "Envy": "Decay (Envy).mp3",
}

per_boss_intro_lines = {
    "Sloth": ["You step into a heavy, drowsy chamber.", "A slow breath echoes..."],
    "Greed": ["Gold glitters in the darkness.", "Greed's grin is all you see."],
    "Gluttony": ["A grotesque form looms ahead.", "Gluttony's hunger is insatiable."],
    "Lust": ["A seductive figure beckons.", "Lust's eyes gleam with desire."],
    "Wrath": ["A fiery rage fills the air.", "Wrath's fury is palpable."],
    "Pride": ["A towering presence stands firm.", "Pride's gaze is unyielding."],
    "Envy": ["Shadows shift around you.", "Envy's eyes pierce your soul."],
}

per_boss_combat_dialogs = {
    "Sloth": ["...So tired...", "Why rush?", "Sleep..."],
    "Greed": ["More gold!", "Everything has a price.", "Mine, all mine!"],
    "Gluttony": ["*Grotesque hunger gurgles*", "*toxic splashing noises..*", "*burp*"],
    "Lust": ["Come closer...", "Don't be scared darling.", "You can't resist."],
    "Wrath": ["GRAHHHHHHHHHHHHHHHHH!", "RAHHHHHHHHHHHHHHHHHHHHH!", "DIEEEEEEEEE!"],
    "Pride": ["My attacks don't work? Who decided that.", "Bow before me.", "I am the Sin of Pride."],
    "Envy": ["The shadows....", "My shadows will consume yours....", "I am you."],
}

per_boss_defeat_lines = {
    "Sloth": "He seems to have fallen into an eternal trance...",
    "Greed": "Greed's hoard scatters into the gloom.",
    "Gluttony": "You hear a final, gurgling dissolution...",
    "Lust": "Lust's form dissolves into harmless mist.",
    "Wrath": "Wrath's roaring fury fades into silence.",
    "Pride": "Pride falls, humbled at last.",
    "Envy": "Envy's shadow dissipates into the dark.",
}

per_boss_escape_lines = {
    "Sloth": "Sloth: Running away? zzzzz...",
    "Greed": "Greed: You fled? Heh, the gold will wait.",
    "Gluttony": "*mocking, gurgling burp*",
    "Lust": "Lust: Run while you can, darling...",
    "Wrath": "You hear a bone-chilling roar shake the chamber...",
    "Pride": "Pride: Hmph, as expected from a mongrel.",
    "Envy": "Envy's cold gaze watches you flee into the dark...",
}

BOSS_TO_RUNE = {
    "Sloth":    {"id": "rune_sloth",    "name": "Sloth Rune",    "desc": "A sluggish rune that saps haste.", "image": "Runes/rune_sloth.png"},
    "Pride":    {"id": "rune_pride",    "name": "Pride Rune",    "desc": "A haughty rune that bolsters vanity.", "image": "Runes/rune_pride.png"},
    "Wrath":    {"id": "rune_wrath",    "name": "Wrath Rune",    "desc": "A burning rune of fury and force.", "image": "Runes/rune_wrath.png"},
    "Envy":     {"id": "rune_envy",     "name": "Envy Rune",     "desc": "A green rune that amplifies covetous thought.", "image": "Runes/rune_envy.png"},
    "Gluttony": {"id": "rune_gluttony", "name": "Gluttony Rune", "desc": "A heavy rune that hungers for more.", "image": "Runes/rune_gluttony.png"},
    "Lust":     {"id": "rune_lust",     "name": "Lust Rune",     "desc": "A beguiling rune that enthralls opponents.", "image": "Runes/rune_lust.png"},
    "Greed":    {"id": "rune_greed",    "name": "Greed Rune",    "desc": "A golden rune that lures fortune and folly.", "image": "Runes/rune_greed.png"},
}

BOSS_RUNES = {
    0: BOSS_TO_RUNE["Sloth"],
    1: BOSS_TO_RUNE["Greed"],
    2: BOSS_TO_RUNE["Gluttony"],
    3: BOSS_TO_RUNE["Lust"],
    4: BOSS_TO_RUNE["Wrath"],
    5: BOSS_TO_RUNE["Pride"],
    6: BOSS_TO_RUNE["Envy"],
}

per_boss_lines = {
    "Sloth": ["A sluggish guardian...", "You brace yourself."],
    "Greed": ["Greed watches your every move.", "..."],
    "Gluttony": ["As you watch, the harmless blob turns into a monstrous foe.", "You prepare for battle..."],
    "Lust": ["Lust eyes you with a hungry gaze.", "You grip your weapon tighter."],
    "Wrath": ["Wrath roars in fury!", "You brace for impact."],
    "Pride": ["Pride stands tall and unyielding.", "You feel a chill down your spine."],
    "Envy": ["You see the shadowy figure, almost as if a fragment of the past...", "You clench your fists."],
}

def _resolve_asset_path(path):
    if not path:
        return None
    if os.path.isabs(path) and os.path.exists(path):
        return path
    if os.path.exists(path):
        return path
    candidate = os.path.join(ASSETS_PATH, path)
    if os.path.exists(candidate):
        return candidate
    candidate2 = os.path.join(ASSETS_PATH, "Character sprites", path)
    if os.path.exists(candidate2):
        return candidate2
    candidate3 = os.path.join(ASSETS_PATH, path, "sheet.png")
    if os.path.exists(candidate3):
        return candidate3
    return None

def load_spritesheet_frames(path, frame_width=None, frame_height=None, cols=None, rows=None, scale=1):
    real_path = _resolve_asset_path(path)
    if not real_path:
        return []
    try:
        sheet = pygame.image.load(real_path).convert_alpha()
    except Exception:
        return []
    sw, sh = sheet.get_size()
    if not frame_width and not frame_height:
        frame_width = sh
        frame_height = sh
    if frame_width and not frame_height:
        frame_height = frame_width
    if frame_height and not frame_width:
        frame_width = frame_height
    if (cols or rows) and (not frame_width or not frame_height):
        if cols:
            frame_width = sw // cols
        if rows:
            frame_height = sh // rows
    if frame_width > sw:
        frame_width = sw
    if frame_height > sh:
        frame_height = sh
    cols = cols or (sw // frame_width)
    rows = rows or (sh // frame_height)
    fw, fh = frame_width, frame_height
    frames = []
    for r in range(rows):
        for c in range(cols):
            x = c * fw
            y = r * fh
            if x + fw <= sw and y + fh <= sh:
                sub = pygame.Surface((fw, fh), pygame.SRCALPHA)
                sub.blit(sheet, (0, 0), area=pygame.Rect(x, y, fw, fh))
                if scale != 1:
                    sub = pygame.transform.scale(sub, (int(fw * scale), int(fh * scale)))
                frames.append(sub)
    if not frames:
        frame = sheet
        if scale != 1:
            frame = pygame.transform.scale(frame, (int(sw * scale), int(sh * scale)))
        frames = [frame]
    return frames

def _list_image_files_in_dir(d):
    if not d or not os.path.isdir(d):
        return []
    exts = (".png", ".jpg", ".jpeg", ".gif", ".bmp")
    files = [f for f in os.listdir(d) if os.path.splitext(f)[1].lower() in exts]
    files.sort()
    return [os.path.join(d, f) for f in files]

def _load_animation_states_from_dir(root_dir):
    states = {}
    if not root_dir or not os.path.isdir(root_dir):
        return states
    subdirs = [os.path.join(root_dir, d) for d in os.listdir(root_dir) if os.path.isdir(os.path.join(root_dir, d))]
    if subdirs:
        for sd in subdirs:
            state_name = os.path.basename(sd)
            files = _list_image_files_in_dir(sd)
            frames = []
            for fp in files:
                try:
                    img = pygame.image.load(fp).convert_alpha()
                    frames.append(img)
                except Exception:
                    continue
            if frames:
                states[state_name] = {"frames": frames, "frame_ms": 90}
    else:
        files = _list_image_files_in_dir(root_dir)
        files = [f for f in files if '[Combat]' not in os.path.basename(f)]
        frames = []
        for fp in files:
            try:
                img = pygame.image.load(fp).convert_alpha()
                frames.append(img)
            except Exception:
                continue
        if frames:
            states["idle"] = {"frames": frames, "frame_ms": 90}
    return states

def update_save_on_boss_defeat(save_slot, boss_name, obtained_rune=None):
    try:
        from .SaveRoom import load_local_slot, save_local_slot
    except Exception:
        from SaveRoom import load_local_slot, save_local_slot

    saved = load_local_slot(save_slot) or {}
    boss_list = saved.get("bosses_defeated")
    if not isinstance(boss_list, list):
        boss_list = []
    if boss_name:
        bname = boss_name.strip()
        if bname not in boss_list:
            boss_list.append(bname)
    saved["bosses_defeated"] = boss_list

    if obtained_rune:
        runes = saved.get("runes")
        if not isinstance(runes, list):
            runes = []
        if not any(r.get("id") == obtained_rune.get("id") for r in runes):
            runes.append(obtained_rune)
        saved["runes"] = runes

    saved["last_saved"] = datetime.now().isoformat()
    return save_local_slot(save_slot, saved)

def rps_winner(move_a: str, move_b: str) -> int:
    """Legacy helper preserved for backward compatibility."""
    a = move_a.strip().lower()
    b = move_b.strip().lower()
    if a == b: return 0
    wins = {("strike", "parry"), ("parry", "slash"), ("slash", "strike")}
    return 1 if (a, b) in wins else -1


# ============================================================================
# Standalone Boss Combat Scene Entry Point
# ============================================================================

def run_boss_combat_scene(screen, clock, font, player, boss_ent, save_slot):
    """
    Runs the Pokémon-style turn-based combat scene.
    Returns (player_won, return_to_save).
    """
    boss_name = getattr(boss_ent, "name", "")
    lines = per_boss_lines.get(boss_name, [f"You face {boss_name}."])
    if show_boss_intro:
        try:
            show_boss_intro(screen, clock, boss_name, lines)
        except Exception:
            pass

    # Start boss music
    music_file = BOSS_MUSIC.get(boss_name)
    if music_file:
        music_path = os.path.join(ASSETS_PATH, "Music", music_file)
        if os.path.exists(music_path):
            pygame.mixer.music.load(music_path)
            pygame.mixer.music.play(loops=-1)

    # Load character combat illustrations
    def load_combat_sprite(name):
        folder = f"{name} [C]" if name == "Iono" else f"{name}[C]"
        path = f"Character sprites/{folder}/{name}[Combat].png"
        resolved = _resolve_asset_path(path)
        if resolved and os.path.exists(resolved):
            return pygame.image.load(resolved).convert_alpha()
        surf = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.rect(surf, (180, 40, 40), surf.get_rect())
        return surf

    player_img_src = load_combat_sprite("Iono")
    boss_img_src = load_combat_sprite(boss_name)

    screen.fill((0, 0, 0))
    pygame.display.flip()
    pygame.event.clear()

    sh = screen.get_height()
    target_player_h = max(48, int(sh * 0.44))
    pw, ph = player_img_src.get_size()
    p_scale = target_player_h / float(ph)
    player_img = pygame.transform.scale(player_img_src, (max(1, int(pw * p_scale)), max(1, int(ph * p_scale))))

    from .BossRoom import BOSS_METADATA
    meta = BOSS_METADATA.get(boss_name, {})
    meta_scale = float(meta.get("scale", 1.0))
    target_boss_h = int(sh * 0.28 * max(0.6, min(meta_scale, 3.0)))
    bw, bh = boss_img_src.get_size()
    b_scale = target_boss_h / float(bh)
    boss_img = pygame.transform.scale(boss_img_src, (max(1, int(bw * b_scale)), max(1, int(bh * b_scale))))

    # Instantiate RPG Battle Actors with customized moves from Save
    try:
        from .SaveRoom import load_local_slot
        saved_state = load_local_slot(save_slot) or {}
    except Exception:
        saved_state = {}

    iono_actor = create_battle_actor_for_player("Iono", getattr(player, "hp", 100), getattr(player, "max_hp", 100), saved_state=saved_state)
    iono_actor.image = player_img
    iono_actor.rect = player_img.get_rect()
    iono_actor.runes = list(getattr(player, "runes", []) or [])
    iono_actor.skills = list(getattr(player, "skills", []) or [])

    boss_actor = create_battle_actor_for_boss(boss_name, getattr(boss_ent, "hp", 100), getattr(boss_ent, "max_hp", 100))
    boss_actor.image = boss_img
    boss_actor.rect = boss_img.get_rect()

    try:
        from .settings import FONT_PATH
        dialog_font = pygame.font.Font(FONT_PATH, 20)
    except Exception:
        dialog_font = pygame.font.SysFont(None, 20)

    combat = CombatState(iono_actor, boss_actor, screen, dialog_font, clock)
    combat._real_player = player
    combat._save_slot = save_slot

    # Check equipped rune
    equipped = None
    for r in iono_actor.runes:
        if r.get("equipped"):
            equipped = r
            break
    if equipped:
        icon = None
        icon_path = equipped.get("image", "")
        if icon_path:
            resolved = _resolve_asset_path(icon_path)
            if resolved and os.path.exists(resolved):
                try:
                    icon = pygame.image.load(resolved).convert_alpha()
                except Exception:
                    pass
        combat.active_rune = {
            "icon": icon,
            "owner": "player",
            "started_at": pygame.time.get_ticks(),
            "duration": -1,
        }

    while combat.phase != "ended":
        dt = clock.tick(60)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); raise SystemExit
            combat.handle_event(ev)
        combat.draw()

    # Save consumed runes if any
    try:
        if getattr(combat, "_consumed_runes", None):
            from .SaveRoom import load_local_slot, save_local_slot
            saved = load_local_slot(save_slot) or {}
            cur_runes = saved.get("runes", []) or []
            new_runes = [r for r in cur_runes if r.get("id") not in set(combat._consumed_runes)]
            saved["runes"] = new_runes
            save_local_slot(save_slot, saved)
    except Exception:
        pass

    pygame.mixer.music.stop()

    player_won = (boss_actor.hp <= 0 and iono_actor.hp > 0)
    return_to_save = combat.return_to_save

    try:
        if player is not None:
            player.hp = getattr(iono_actor, "hp", getattr(player, "hp", player.hp))
            player.max_hp = getattr(iono_actor, "max_hp", getattr(player, "max_hp", player.max_hp))
    except Exception:
        pass

    try:
        if boss_ent is not None:
            boss_ent.hp = getattr(boss_actor, "hp", getattr(boss_ent, "hp", boss_ent.hp))
            if hasattr(boss_ent, "max_hp"):
                boss_ent.max_hp = getattr(boss_actor, "max_hp", getattr(boss_ent, "max_hp", boss_ent.max_hp))
    except Exception:
        pass

    if player_won:
        try:
            rune_dict = None if boss_actor.name == "Envy" else BOSS_TO_RUNE.get(boss_actor.name)
            update_save_on_boss_defeat(save_slot, boss_actor.name, obtained_rune=rune_dict)
        except Exception:
            pass

        defeat_line = per_boss_defeat_lines.get(boss_actor.name, f"{boss_actor.name} has been defeated.")
        try:
            if combat is not None:
                combat.set_dialogue(defeat_line, await_advance=True)
                while getattr(combat, "_awaiting_advance", False):
                    dt = clock.tick(60)
                    for ev in pygame.event.get():
                        if ev.type == pygame.QUIT:
                            pygame.quit(); raise SystemExit
                        combat.handle_event(ev)
                    combat.draw()

                try:
                    if not pygame.mixer.get_init():
                        pygame.mixer.init()
                    sound_path = os.path.join(ASSETS_PATH, "Music", "BossDefeat.mp3")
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
                combat.fade_out_boss()
        except Exception:
            pass

        try:
            show_fade_messages(screen, clock, [f"{boss_actor.name} has been defeated.", "You feel a shift in your surroundings."])
        except Exception:
            pygame.time.delay(900)

        try:
            player.hp = min(player.max_hp, player.hp + 20)
        except Exception:
            pass
        return True, True

    elif not return_to_save: # Player fainted
        try:
            show_fade_messages(screen, clock, ["Iono has fallen..."])
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            sound_path = os.path.join(ASSETS_PATH, "Music", "IonoDefeat.mp3")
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
            pygame.time.delay(900)

        choice = None
        button_w, button_h = 130, 44
        center_x = screen.get_width() // 2
        retry_rect = pygame.Rect(center_x - button_w // 2, screen.get_height()//2 + 10, button_w, button_h)

        while choice is None:
            dt = clock.tick(60)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); raise SystemExit
                if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_r):
                    choice = "retry"
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    if retry_rect.collidepoint(ev.pos):
                        choice = "retry"

            overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 170))
            screen.blit(overlay, (0, 0))
            try:
                title_font = pygame.font.Font(FONT_PATH, 32)
                button_font = pygame.font.Font(FONT_PATH, 20)
            except Exception:
                title_font = pygame.font.SysFont(None, 32)
                button_font = pygame.font.SysFont(None, 20)
            t = title_font.render("Iono has fallen...", True, (255, 90, 90))
            screen.blit(t, (center_x - t.get_width()//2, screen.get_height()//2 - 70))

            pygame.draw.rect(screen, (50, 130, 60), retry_rect, border_radius=8)
            pygame.draw.rect(screen, (220, 240, 220), retry_rect, 2, border_radius=8)
            retry_text = button_font.render("Retry", True, (255, 255, 255))
            screen.blit(retry_text, retry_text.get_rect(center=retry_rect.center))
            pygame.display.flip()

        return False, True
    return False, True


# ============================================================================
# Pokémon-Style Combat State Engine
# ============================================================================

class CombatState:
    """
    State-of-the-art Pokémon battle engine:
    - 2.5D diagonal camera perspective (Iono on lower-left dais, Boss on upper-right dais).
    - Dual Pokémon HUD status plinths with smoothly lerping HP bars and status badges.
    - Narrative typewriter dialogue console with advance indicator.
    - 2x2 Pokémon command menu & 4-move selection grid with PP, type pill badges, and tooltips.
    - Speed-based turn resolution sequence with sprite lunging, hit flashes, and floating combat text.
    """

    BOSS_SCALE_MAP = {
        "Sloth": 1.0,
        "Pride": 1.4,
        "Wrath": 1.6,
        "Envy": 1.0,
        "Gluttony": 1.5,
        "Lust": 1.0,
        "Greed": 0.85,
    }

    BOSS_POS_OFFSETS = {
        "Sloth": (-40, 30),
        "Pride": (-30, 0),
        "Wrath": (10, -20),
        "Envy": (-30, 30),
        "Gluttony": (-20, 0),
        "Lust": (-40, 30),
        "Greed": (-50, 40),
    }

    def __init__(self, player_actor: BattleActor, boss_actor: BattleActor, screen, font, clock):
        self.player_actor = player_actor
        self.boss_actor = boss_actor
        self.player = player_actor   # Backward compatibility
        self.boss = boss_actor       # Backward compatibility
        self.screen = screen
        self.clock = clock

        sw, sh = screen.get_size()

        try:
            self.font_tiny  = pygame.font.Font(FONT_PATH, 14)
            self.font_small = pygame.font.Font(FONT_PATH, 17)
            self.font_med   = pygame.font.Font(FONT_PATH, 22)
            self.font_large = pygame.font.Font(FONT_PATH, 28)
        except Exception:
            self.font_tiny  = pygame.font.SysFont(None, 14)
            self.font_small = pygame.font.SysFont(None, 17)
            self.font_med   = pygame.font.SysFont(None, 22)
            self.font_large = pygame.font.SysFont(None, 28)

        # Background
        bg_path = _resolve_asset_path("Backgrounds/combat_bg.png")
        if bg_path:
            self.bg_image = pygame.image.load(bg_path).convert()
            self.bg_image = pygame.transform.scale(self.bg_image, (sw, sh))
        else:
            self.bg_image = None

        # Sprite Scaling & Staging Positions
        target_p_h = max(48, int(sh * 0.40))
        self.player_image = self._scale_to_h(getattr(player_actor, "image", None), target_p_h)

        b_name = boss_actor.name
        b_mult = self.BOSS_SCALE_MAP.get(b_name, 1.0)
        target_b_h = max(48, int(sh * 0.32 * b_mult))
        self.boss_image = self._scale_to_h(getattr(boss_actor, "image", None), target_b_h)

        # 2.5D Battle Daises (scaled proportionally to 1280x720)
        self.player_dais_center = (int(sw * 0.24), int(sh * 0.62))
        self.boss_dais_center   = (int(sw * 0.76), int(sh * 0.35))

        # Compute sprite feet placement on respective daises
        pw = self.player_image.get_width() if self.player_image else 96
        ph = self.player_image.get_height() if self.player_image else 96
        self.player_anchor = (self.player_dais_center[0] - pw // 2, self.player_dais_center[1] - ph + 18)

        bw = self.boss_image.get_width() if self.boss_image else 96
        bh = self.boss_image.get_height() if self.boss_image else 96
        boff = self.BOSS_POS_OFFSETS.get(b_name, (0, 0))
        self.boss_anchor = (self.boss_dais_center[0] - bw // 2 + boff[0], self.boss_dais_center[1] - bh + 24 + boff[1])

        # Interactive Battle HUD Layout (Clean 1280 x 720 safe framing)
        hud_w = 430
        self.boss_hud_rect   = pygame.Rect(44, 30, hud_w, 98)
        self.player_hud_rect = pygame.Rect(sw - hud_w - 44, int(sh * 0.44), hud_w, 108)

        # Bottom Console Containers (anchored to bottom of 1280x720 screen with 18px safe margin)
        panel_h = 166
        panel_y = sh - panel_h - 18
        panel_w = sw - 56
        self.bottom_panel_rect = pygame.Rect(28, panel_y, panel_w, panel_h)

        dlg_w = int((panel_w - 36) * 0.52)
        menu_w = panel_w - 36 - dlg_w
        self.dialogue_rect     = pygame.Rect(self.bottom_panel_rect.x + 12, self.bottom_panel_rect.y + 10, dlg_w, panel_h - 20)
        self.menu_panel_rect   = pygame.Rect(self.dialogue_rect.right + 12, self.bottom_panel_rect.y + 10, menu_w, panel_h - 20)

        # 2x2 Main Action Menu Buttons
        bx = self.menu_panel_rect.x + 10
        by = self.menu_panel_rect.y + 10
        bw_btn = (self.menu_panel_rect.width - 28) // 2
        bh_btn = (self.menu_panel_rect.height - 28) // 2

        self.main_buttons = [
            {"label": "FIGHT", "rect": pygame.Rect(bx, by, bw_btn, bh_btn), "color": (230, 60, 60), "tag": "ATTACK"},
            {"label": "RUNES", "rect": pygame.Rect(bx + bw_btn + 8, by, bw_btn, bh_btn), "color": (235, 180, 40), "tag": "BAG"},
            {"label": "PRAY",  "rect": pygame.Rect(bx, by + bh_btn + 8, bw_btn, bh_btn), "color": (60, 190, 220), "tag": "HEAL"},
            {"label": "FLEE",  "rect": pygame.Rect(bx + bw_btn + 8, by + bh_btn + 8, bw_btn, bh_btn), "color": (90, 130, 230), "tag": "RUN"},
        ]

        # 2x2 Move Selection Buttons
        m_h_btn = 44
        self.move_buttons = [
            pygame.Rect(bx, by, bw_btn, m_h_btn),
            pygame.Rect(bx + bw_btn + 8, by, bw_btn, m_h_btn),
            pygame.Rect(bx, by + m_h_btn + 8, bw_btn, m_h_btn),
            pygame.Rect(bx + bw_btn + 8, by + m_h_btn + 8, bw_btn, m_h_btn),
        ]

        # State Variables
        self.phase = "main_menu"  # "main_menu", "move_menu", "rune_menu", "turn_executing", "ended"
        self.main_menu_idx = 0
        self.move_menu_idx = 0
        self.rune_menu_idx = 0

        self.return_to_save = False
        self.active_rune = None
        self._consumed_runes = []
        self._runes_used_this_battle = set()
        self._player_used_rune = False
        self._boss_used_rune = False

        # Visual Effects & Anim
        self.tick = 0
        self.screen_shake = 0
        self.player_flash = 0
        self.boss_flash = 0
        self.player_lunge = [0.0, 0.0]
        self.boss_lunge = [0.0, 0.0]
        self._boss_alpha = 255
        self.floating_texts = []

        # Typewriter Narrative State
        self.current_dialogue = f"What will {self.player.name} do?"
        self.typewriter_text = self.current_dialogue
        self.typewriter_progress = float(len(self.current_dialogue))
        self.typewriter_speed = 1.4
        self.typewriter_done = True
        self._awaiting_advance = False
        self._advance_callback = None
        self._last_result_text = ""

        # Turn Sequence Queue
        self.turn_queue = []
        self.step_delay = 0

    def _scale_to_h(self, img, tgt_h):
        if img is None:
            return None
        iw, ih = img.get_size()
        if ih == 0:
            return img
        scale = tgt_h / float(ih)
        nw = max(1, int(round(iw * scale)))
        nh = max(1, int(round(ih * scale)))
        return pygame.transform.scale(img, (nw, nh))

    def add_floating_text(self, text, x, y, color=(255, 255, 255), size="med"):
        f = self.font_large if size == "large" else self.font_med
        self.floating_texts.append({
            "text": str(text),
            "x": float(x),
            "y": float(y),
            "color": color,
            "life": 1.0,
            "vy": -1.4,
            "font": f
        })

    def set_dialogue(self, text: str, await_advance: bool = False, callback=None):
        self.current_dialogue = str(text).strip()
        self.typewriter_text = self.current_dialogue
        self.typewriter_progress = 0.0
        self.typewriter_done = False
        self._awaiting_advance = await_advance
        self._advance_callback = callback

    def _set_result_text(self, text, duration_ms=None):
        """Compatibility helper."""
        self.set_dialogue(text, await_advance=True)

    # ------------------------------------------------------------------------
    # Input & Event Handling
    # ------------------------------------------------------------------------

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE or ev.key == pygame.K_BACKSPACE:
                if self.phase in ("move_menu", "rune_menu"):
                    self.phase = "main_menu"
                    play_sfx("E_Click.mp3", 0.5)
                    self.set_dialogue(f"What will {self.player.name} do?", await_advance=False)
                    return

            if self._awaiting_advance and ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_e):
                self._handle_advance_input()
                return

            if self.phase == "main_menu":
                self._handle_main_menu_keys(ev.key)
            elif self.phase == "move_menu":
                self._handle_move_menu_keys(ev.key)
            elif self.phase == "rune_menu":
                self._handle_rune_menu_keys(ev.key)

        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self._awaiting_advance:
                self._handle_advance_input()
                return

            mx, my = ev.pos
            if self.phase == "main_menu":
                for idx, btn in enumerate(self.main_buttons):
                    if btn["rect"].collidepoint(mx, my):
                        self.main_menu_idx = idx
                        self._trigger_main_menu_action()
                        break
            elif self.phase == "move_menu":
                for idx, r in enumerate(self.move_buttons):
                    if r.collidepoint(mx, my):
                        self.move_menu_idx = idx
                        self._trigger_move_action(idx)
                        break

        elif ev.type == pygame.MOUSEMOTION:
            mx, my = ev.pos
            if self.phase == "main_menu":
                for idx, btn in enumerate(self.main_buttons):
                    if btn["rect"].collidepoint(mx, my):
                        self.main_menu_idx = idx
            elif self.phase == "move_menu":
                for idx, r in enumerate(self.move_buttons):
                    if r.collidepoint(mx, my):
                        self.move_menu_idx = idx

    def _handle_advance_input(self):
        if not self.typewriter_done:
            self.typewriter_progress = float(len(self.typewriter_text))
            self.typewriter_done = True
        else:
            self._awaiting_advance = False
            play_sfx("E_Click.mp3", 0.5)
            if self._advance_callback:
                cb = self._advance_callback
                self._advance_callback = None
                cb()
            elif self.turn_queue:
                self.execute_next_turn_step()
            else:
                self.phase = "main_menu"
                self.set_dialogue(f"What will {self.player.name} do?", await_advance=False)

    def _handle_main_menu_keys(self, key):
        old_idx = self.main_menu_idx
        if key in (pygame.K_w, pygame.K_UP, pygame.K_s, pygame.K_DOWN):
            self.main_menu_idx = (self.main_menu_idx + 2) % 4
        elif key in (pygame.K_a, pygame.K_LEFT, pygame.K_d, pygame.K_RIGHT):
            self.main_menu_idx = self.main_menu_idx ^ 1
        elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
            self._trigger_main_menu_action()
            return
        if self.main_menu_idx != old_idx:
            play_sfx("E_Click.mp3", 0.4)

    def _trigger_main_menu_action(self):
        play_sfx("E_Click.mp3", 0.6)
        if self.main_menu_idx == 0:  # FIGHT
            self.phase = "move_menu"
            self.move_menu_idx = 0
        elif self.main_menu_idx == 1:  # RUNES
            runes = getattr(self.player_actor, "runes", [])
            if not runes:
                self.set_dialogue("You have no runes equipped in your satchel.", await_advance=True)
            else:
                self.phase = "rune_menu"
                self.rune_menu_idx = 0
        elif self.main_menu_idx == 2:  # PRAY
            self.execute_pray()
        elif self.main_menu_idx == 3:  # FLEE
            self.execute_flee()

    def _handle_move_menu_keys(self, key):
        old_idx = self.move_menu_idx
        if key in (pygame.K_w, pygame.K_UP, pygame.K_s, pygame.K_DOWN):
            self.move_menu_idx = (self.move_menu_idx + 2) % 4
        elif key in (pygame.K_a, pygame.K_LEFT, pygame.K_d, pygame.K_RIGHT):
            self.move_menu_idx = self.move_menu_idx ^ 1
        elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
            self._trigger_move_action(self.move_menu_idx)
            return
        if self.move_menu_idx != old_idx:
            play_sfx("E_Click.mp3", 0.4)

    def _trigger_move_action(self, move_idx):
        if move_idx >= len(self.player_actor.moves):
            return
        move = self.player_actor.moves[move_idx]
        if not move.can_use():
            play_sfx("E_Click.mp3", 0.3)
            self.add_floating_text("NO PP!", self.player_hud_rect.centerx, self.player_hud_rect.centery, (255, 90, 90))
            return
        play_sfx("E_Click.mp3", 0.6)
        move.consume_pp()
        self.start_turn_round(player_move=move)

    def _handle_rune_menu_keys(self, key):
        runes = getattr(self.player_actor, "runes", [])
        if not runes:
            self.phase = "main_menu"
            return
        if key in (pygame.K_w, pygame.K_UP):
            self.rune_menu_idx = (self.rune_menu_idx - 1) % len(runes)
            play_sfx("E_Click.mp3", 0.4)
        elif key in (pygame.K_s, pygame.K_DOWN):
            self.rune_menu_idx = (self.rune_menu_idx + 1) % len(runes)
            play_sfx("E_Click.mp3", 0.4)
        elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
            chosen = runes[self.rune_menu_idx]
            self.apply_rune_effect(chosen, owner="player")
            self.phase = "main_menu"

    # ------------------------------------------------------------------------
    # Combat Turn Flow & Resolution
    # ------------------------------------------------------------------------

    def start_turn_round(self, player_move: Optional[Move]):
        boss_move = self._select_boss_move()

        # Speed and Priority calculation
        p_prio = player_move.priority if player_move else 0
        b_prio = boss_move.priority if boss_move else 0
        p_spd = self.player_actor.get_effective_stat("spd")
        b_spd = self.boss_actor.get_effective_stat("spd")

        first_is_player = (p_prio > b_prio) or (p_prio == b_prio and p_spd >= b_spd)

        self.turn_queue = []
        if first_is_player:
            if player_move:
                self.turn_queue.append(("lunge", self.player_actor, player_move))
                self.turn_queue.append(("hit", self.player_actor, self.boss_actor, player_move))
                self.turn_queue.append(("check_faint",))
            if boss_move:
                self.turn_queue.append(("lunge", self.boss_actor, boss_move))
                self.turn_queue.append(("hit", self.boss_actor, self.player_actor, boss_move))
                self.turn_queue.append(("check_faint",))
        else:
            if boss_move:
                self.turn_queue.append(("lunge", self.boss_actor, boss_move))
                self.turn_queue.append(("hit", self.boss_actor, self.player_actor, boss_move))
                self.turn_queue.append(("check_faint",))
            if player_move:
                self.turn_queue.append(("lunge", self.player_actor, player_move))
                self.turn_queue.append(("hit", self.player_actor, self.boss_actor, player_move))
                self.turn_queue.append(("check_faint",))

        self.turn_queue.append(("status_ticks",))
        self.turn_queue.append(("end_round",))

        self.phase = "turn_executing"
        self.execute_next_turn_step()

    def _select_boss_move(self) -> Move:
        moves = self.boss_actor.moves
        if not moves:
            return Move("struggle", "Struggle", ELEMENT_PHYSICAL, "PHYSICAL", 40, 100, 10, 10)

        # Smart AI heuristic: heal if HP low
        if self.boss_actor.hp <= self.boss_actor.max_hp * 0.30:
            for m in moves:
                if m.effect_type == "heal" and m.can_use():
                    if random.random() < 0.65:
                        m.consume_pp()
                        return m

        usable = [m for m in moves if m.can_use()]
        chosen = random.choice(usable) if usable else random.choice(moves)
        chosen.consume_pp()
        return chosen

    def execute_next_turn_step(self):
        if not self.turn_queue:
            self.phase = "main_menu"
            self.set_dialogue(f"What will {self.player.name} do?", await_advance=False)
            return

        step = self.turn_queue.pop(0)
        action = step[0]

        if action == "lunge":
            actor = step[1]
            move = step[2]
            # Check Status (Sleep / Stun / Charm)
            if actor.status == STATUS_SLEEP:
                if random.random() < 0.50:
                    self.set_dialogue(f"{actor.name} is fast asleep and cannot move!", await_advance=True)
                    # Skip corresponding hit
                    if self.turn_queue and self.turn_queue[0][0] == "hit":
                        self.turn_queue.pop(0)
                    return
                else:
                    actor.status = None
                    self.add_floating_text("WOKE UP!", 240 if actor == self.player_actor else 780, 200, (120, 240, 140))

            if actor.status == STATUS_CHARM and random.random() < 0.50:
                self.set_dialogue(f"{actor.name} is deeply infatuated and hesitated to attack!", await_advance=True)
                if self.turn_queue and self.turn_queue[0][0] == "hit":
                    self.turn_queue.pop(0)
                return

            # Apply lunge impulse
            if actor == self.player_actor:
                self.player_lunge = [90.0, -38.0]
            else:
                self.boss_lunge = [-90.0, 38.0]

            play_sfx("Jumping.mp3", 0.4)
            self.step_delay = 14

        elif action == "hit":
            attacker, defender, move = step[1], step[2], step[3]
            # Reset lunges
            self.player_lunge = [0.0, 0.0]
            self.boss_lunge = [0.0, 0.0]

            res = calculate_attack(attacker, defender, move)

            # Visual & Audio Feedback
            if res.is_miss:
                tx = self.player_dais_center[0] if defender == self.player_actor else self.boss_dais_center[0]
                ty = self.player_dais_center[1] - 80 if defender == self.player_actor else self.boss_dais_center[1] - 60
                self.add_floating_text("MISS!", tx, ty, (180, 180, 180), size="med")
            elif res.damage > 0:
                tx = self.player_dais_center[0] if defender == self.player_actor else self.boss_dais_center[0]
                ty = self.player_dais_center[1] - 80 if defender == self.player_actor else self.boss_dais_center[1] - 60

                if defender == self.player_actor:
                    self.player_flash = 12
                else:
                    self.boss_flash = 12

                # Screen shake scales with crit / super-effective
                self.screen_shake = 12 if (res.is_crit or res.multiplier >= 1.5) else 5

                dmg_color = (255, 220, 50) if res.is_crit else (255, 75, 75)
                self.add_floating_text(f"-{res.damage}", tx, ty, dmg_color, size="large" if res.is_crit else "med")

                if res.multiplier >= 1.5:
                    self.add_floating_text("SUPER EFFECTIVE!", tx, ty - 26, (255, 230, 80), size="med")
                elif res.multiplier <= 0.6:
                    self.add_floating_text("NOT VERY EFFECTIVE", tx, ty - 26, (160, 160, 160), size="small")

            if res.healed > 0:
                tx = self.player_dais_center[0] if attacker == self.player_actor else self.boss_dais_center[0]
                ty = self.player_dais_center[1] - 80 if attacker == self.player_actor else self.boss_dais_center[1] - 60
                self.add_floating_text(f"+{res.healed} HP", tx, ty, (80, 240, 100), size="large")

            if res.status_applied:
                tx = self.player_dais_center[0] if defender == self.player_actor else self.boss_dais_center[0]
                ty = self.player_dais_center[1] - 60 if defender == self.player_actor else self.boss_dais_center[1] - 40
                col = STATUS_COLORS.get(res.status_applied, (255, 255, 255))
                self.add_floating_text(f"[{res.status_applied}]", tx, ty, col, size="large")

            self.set_dialogue(res.message, await_advance=True)

        elif action == "check_faint":
            if self.boss_actor.is_fainted or self.player_actor.is_fainted:
                self.phase = "ended"
                self.turn_queue.clear()
            else:
                self.execute_next_turn_step()

        elif action == "status_ticks":
            msgs = []
            for actor, pos in [(self.player_actor, self.player_dais_center), (self.boss_actor, self.boss_dais_center)]:
                if actor.status == STATUS_BURN and not actor.is_fainted:
                    chip = max(1, int(actor.max_hp * 0.06))
                    actor.take_damage(chip)
                    self.add_floating_text(f"-{chip} [BRN]", pos[0], pos[1] - 70, (255, 100, 40))
                    msgs.append(f"{actor.name} was hurt by its burn!")
                elif actor.status == STATUS_POISON and not actor.is_fainted:
                    chip = max(1, int(actor.max_hp * 0.08))
                    actor.take_damage(chip)
                    self.add_floating_text(f"-{chip} [PSN]", pos[0], pos[1] - 70, (190, 70, 220))
                    msgs.append(f"{actor.name} was hurt by poison!")

            # Reset turn defense guards
            self.player_actor.is_guarding = False
            self.boss_actor.is_guarding = False

            if msgs:
                self.set_dialogue(" ".join(msgs), await_advance=True)
            else:
                self.execute_next_turn_step()

        elif action == "end_round":
            self.phase = "main_menu"
            self.set_dialogue(f"What will {self.player.name} do?", await_advance=False)

    def execute_pray(self):
        heal_amt = self.player_actor.heal(int(self.player_actor.max_hp * 0.25))
        self.add_floating_text(f"+{heal_amt} HP", self.player_dais_center[0], self.player_dais_center[1] - 80, (90, 240, 140), size="large")
        self.start_turn_round(player_move=None)
        self.set_dialogue(f"Iono channeled the stars and recovered {heal_amt} HP!", await_advance=True)

    def execute_flee(self):
        esc_msg = per_boss_escape_lines.get(self.boss_actor.name, f"{self.boss_actor.name}: Fleeing already?")
        self.set_dialogue(esc_msg, await_advance=True, callback=self.fade_and_escape)

    def fade_and_escape(self):
        surf = self.screen
        fade = pygame.Surface(surf.get_size())
        fade.fill((0, 0, 0))
        for alpha in range(0, 255, 15):
            fade.set_alpha(alpha)
            self.draw_once_nonflipping()
            surf.blit(fade, (0, 0))
            pygame.display.flip()
            self.clock.tick(60)
        pygame.time.delay(300)
        self.return_to_save = True
        self.phase = "ended"

    def fade_out_boss(self, duration_ms=700):
        surf = self.screen
        steps = max(1, int(duration_ms / 16))
        for i in range(steps + 1):
            frac = i / float(steps)
            self._boss_alpha = int(max(0, 255 * (1.0 - frac)))
            self.draw_once_nonflipping()
            pygame.display.flip()
            self.clock.tick(60)
        self.boss_image = None
        self._boss_alpha = 255

    def apply_rune_effect(self, rune, owner="player"):
        rid = rune.get("id", "").lower()
        name = rune.get("name", rid.replace("_", " ").title())
        if rid in self._runes_used_this_battle:
            self.set_dialogue(f"You already invoked the {name} in this confrontation!", await_advance=True)
            return

        self._runes_used_this_battle.add(rid)
        user = self.player_actor if owner == "player" else self.boss_actor
        target = self.boss_actor if owner == "player" else self.player_actor

        msg = f"Rune Invoked: {name}!"
        if "wrath" in rid:
            dmg = target.take_damage(35)
            self.add_floating_text(f"-{dmg} TRUE DMG", self.boss_dais_center[0], self.boss_dais_center[1] - 80, (255, 50, 50), "large")
            msg += f"\nFlames of fury scorch {target.name} for {dmg} True Damage!"
        elif "pride" in rid:
            user.atk_stage = min(3, user.atk_stage + 2)
            msg += f"\nYour pride swells! Attack surged by 2 stages!"
        elif "gluttony" in rid:
            healed = user.heal(int(user.max_hp * 0.40))
            self.add_floating_text(f"+{healed} HP", self.player_dais_center[0], self.player_dais_center[1] - 80, (180, 80, 220), "large")
            msg += f"\nYou feast on ambient essence, restoring {healed} HP!"
        elif "sloth" in rid:
            target.spd_stage = max(-3, target.spd_stage - 2)
            msg += f"\nGlacial apathy engulfs {target.name}, crippling their Speed!"
        elif "lust" in rid:
            target.apply_status(STATUS_CHARM, duration=3)
            msg += f"\n{target.name} was infatuated by the beguiling light!"
        elif "greed" in rid:
            healed = user.heal(25)
            user.def_stage = min(3, user.def_stage + 1)
            msg += f"\nGolden protection restores {healed} HP and hardens Defense!"
        else:
            msg += "\nThe rune pulses with ancient quietude..."

        try:
            sound_path = os.path.join(ASSETS_PATH, "Music", "RuneActivation.mp3")
            if os.path.exists(sound_path):
                s = pygame.mixer.Sound(sound_path)
                s.set_volume(0.6)
                s.play()
        except Exception:
            pass

        self.set_dialogue(msg, await_advance=True)

    # ------------------------------------------------------------------------
    # Rendering & Visuals
    # ------------------------------------------------------------------------

    def draw_once_nonflipping(self):
        self.tick += 1

        # Smooth HP Lerping
        self.player_actor.update_lerp_hp()
        self.boss_actor.update_lerp_hp()

        # Step Delay counter for animation sequencing
        if self.step_delay > 0:
            self.step_delay -= 1
            if self.step_delay == 0 and self.turn_queue:
                self.execute_next_turn_step()

        # Screen Shake
        ox, oy = 0, 0
        if self.screen_shake > 0:
            ox = random.randint(-self.screen_shake, self.screen_shake)
            oy = random.randint(-self.screen_shake, self.screen_shake)
            self.screen_shake -= 1

        # 1. Background
        if self.bg_image:
            self.screen.blit(self.bg_image, (ox, oy))
        else:
            self.screen.fill((14, 16, 24))

        # 2. Battle Daises (Pedestals)
        self._draw_battle_dais(self.boss_dais_center[0] + ox, self.boss_dais_center[1] + oy, 310, 72,
                               TYPE_COLORS.get(self.boss_actor.element, (180, 60, 60)))
        self._draw_battle_dais(self.player_dais_center[0] + ox, self.player_dais_center[1] + oy, 270, 66,
                               (100, 200, 255))

        # 3. Boss Sprite
        if self.boss_image:
            bx = self.boss_anchor[0] + int(self.boss_lunge[0]) + ox
            by = self.boss_anchor[1] + int(self.boss_lunge[1]) + int(math.sin(self.tick * 0.05 + 1.2) * 5) + oy
            try:
                bsurf = self.boss_image.copy()
                if self._boss_alpha < 255:
                    bsurf.set_alpha(self._boss_alpha)
                if self.boss_flash > 0:
                    self.boss_flash -= 1
                    bsurf.fill((255, 255, 255, 180), special_flags=pygame.BLEND_RGBA_ADD)
                self.screen.blit(bsurf, (bx, by))
            except Exception:
                self.screen.blit(self.boss_image, (bx, by))

        # 4. Player Sprite
        if self.player_image:
            px = self.player_anchor[0] + int(self.player_lunge[0]) + ox
            py = self.player_anchor[1] + int(self.player_lunge[1]) + int(math.sin(self.tick * 0.06) * 4) + oy
            try:
                psurf = self.player_image.copy()
                if self.player_flash > 0:
                    self.player_flash -= 1
                    psurf.fill((255, 255, 255, 180), special_flags=pygame.BLEND_RGBA_ADD)
                self.screen.blit(psurf, (px, py))
            except Exception:
                self.screen.blit(self.player_image, (px, py))

        # 5. Dual Pokémon HUD Stat Plinths
        self._draw_hud_plinth(self.boss_hud_rect, self.boss_actor, is_player=False)
        self._draw_hud_plinth(self.player_hud_rect, self.player_actor, is_player=True)

        # 6. Floating Combat Damage / Text
        active_texts = []
        for ft in self.floating_texts:
            ft["y"] += ft["vy"]
            ft["life"] -= 0.024
            if ft["life"] > 0:
                active_texts.append(ft)
                alpha = int(255 * max(0.0, min(1.0, ft["life"] * 1.5)))
                ts = ft["font"].render(ft["text"], True, ft["color"])
                ts.set_alpha(alpha)
                t_shadow = ft["font"].render(ft["text"], True, (10, 10, 10))
                t_shadow.set_alpha(alpha)
                tr = ts.get_rect(center=(int(ft["x"]), int(ft["y"])))
                self.screen.blit(t_shadow, (tr.x + 2, tr.y + 2))
                self.screen.blit(ts, tr)
        self.floating_texts = active_texts

        # 7. Bottom Console
        self._draw_bottom_console()

    def _draw_battle_dais(self, cx, cy, width, height, glow_color):
        """Draws an elliptical floating platform dais with 3D drop shadow."""
        shadow = pygame.Surface((width + 20, height + 16), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 120), (10, 8, width, height))
        self.screen.blit(shadow, (cx - (width + 20) // 2, cy - (height + 16) // 2 + 8))

        dais = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.ellipse(dais, (20, 24, 34, 245), (0, 0, width, height))
        pygame.draw.ellipse(dais, (*glow_color, 160), (0, 0, width, height), 3)
        pygame.draw.ellipse(dais, (*glow_color, 80), (6, 4, width - 12, height - 8), 1)
        self.screen.blit(dais, (cx - width // 2, cy - height // 2))

    def _draw_hud_plinth(self, rect: pygame.Rect, actor: BattleActor, is_player: bool):
        """Renders a sleek Pokémon-style status banner with lerping health bar and badges."""
        bg_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        border_col = (110, 200, 255) if is_player else TYPE_COLORS.get(actor.element, (220, 70, 70))
        pygame.draw.rect(bg_surf, (16, 18, 26, 235), (0, 0, rect.width, rect.height), border_radius=10)
        pygame.draw.rect(bg_surf, border_col, (0, 0, rect.width, rect.height), 2, border_radius=10)
        self.screen.blit(bg_surf, rect.topleft)

        # Name & Level Header
        name_txt = self.font_med.render(actor.name.upper(), True, (255, 255, 255))
        self.screen.blit(name_txt, (rect.x + 14, rect.y + 10))

        # Type / Element Tag
        elem_col = TYPE_COLORS.get(actor.element, (200, 200, 200))
        elem_txt = self.font_tiny.render(f"[{actor.element}]", True, elem_col)
        self.screen.blit(elem_txt, (rect.x + 18 + name_txt.get_width(), rect.y + 15))

        lvl_txt = self.font_small.render(f"Lv. {actor.level}", True, (255, 215, 80))
        self.screen.blit(lvl_txt, (rect.right - lvl_txt.get_width() - 14, rect.y + 12))

        # Status Condition Pill Badge
        if actor.status:
            scol = STATUS_COLORS.get(actor.status, (255, 100, 100))
            s_rect = pygame.Rect(rect.right - 54, rect.y + 36, 40, 18)
            pygame.draw.rect(self.screen, scol, s_rect, border_radius=4)
            stxt = self.font_tiny.render(actor.status, True, (15, 15, 15))
            self.screen.blit(stxt, stxt.get_rect(center=s_rect.center))

        # HP Bar
        bx = rect.x + 44
        by = rect.y + 40
        bw = rect.width - 60 - (46 if actor.status else 0)
        bh = 12

        hp_lbl = self.font_tiny.render("HP", True, (255, 220, 60))
        self.screen.blit(hp_lbl, (rect.x + 16, by - 1))

        # HP Bar Background
        pygame.draw.rect(self.screen, (34, 36, 44), (bx, by, bw, bh), border_radius=4)

        ratio = max(0.0, min(1.0, actor.display_hp / float(actor.max_hp)))
        fill_w = int(bw * ratio)
        if fill_w > 0:
            if ratio > 0.50:
                bar_col = (60, 210, 85)     # Healthy Green
            elif ratio > 0.20:
                bar_col = (245, 190, 45)    # Caution Yellow
            else:
                pulse = int(math.sin(self.tick * 0.2) * 25)
                bar_col = (min(255, 230 + pulse), 40, 40) # Danger Red with pulse
            pygame.draw.rect(self.screen, bar_col, (bx, by, fill_w, bh), border_radius=4)

        pygame.draw.rect(self.screen, (220, 220, 230), (bx, by, bw, bh), 1, border_radius=4)

        # Exact Numbers on Player Bar
        if is_player:
            num_txt = self.font_tiny.render(f"{int(actor.display_hp)} / {actor.max_hp}", True, (220, 220, 220))
            self.screen.blit(num_txt, (rect.right - num_txt.get_width() - 14, by + 16))

            # AP / Astral Energy Bar underneath
            ap_y = by + 26
            ap_w = bw - 80
            pygame.draw.rect(self.screen, (24, 28, 38), (bx, ap_y, ap_w, 6), border_radius=3)
            pygame.draw.rect(self.screen, (90, 210, 255), (bx, ap_y, int(ap_w * 0.85), 6), border_radius=3)
            ap_lbl = self.font_tiny.render("AP", True, (100, 210, 255))
            self.screen.blit(ap_lbl, (rect.x + 16, ap_y - 3))

    def _draw_bottom_console(self):
        """Draws narrative typewriter window and command/move selector console."""
        # Container
        pygame.draw.rect(self.screen, (12, 14, 22), self.bottom_panel_rect, border_radius=8)
        pygame.draw.rect(self.screen, (60, 70, 95), self.bottom_panel_rect, 2, border_radius=8)

        # 1. Left Narrative Typewriter Pane
        pygame.draw.rect(self.screen, (8, 9, 14), self.dialogue_rect, border_radius=6)
        pygame.draw.rect(self.screen, (40, 48, 64), self.dialogue_rect, 1, border_radius=6)

        # Typewriter text progress
        if not self.typewriter_done:
            self.typewriter_progress = min(float(len(self.typewriter_text)), self.typewriter_progress + self.typewriter_speed)
            if self.typewriter_progress >= len(self.typewriter_text):
                self.typewriter_done = True

        visible_len = int(self.typewriter_progress)
        disp_text = self.typewriter_text[:visible_len]

        # Wrap text nicely
        words = disp_text.split(" ")
        lines = []
        cur_line = ""
        max_w = self.dialogue_rect.width - 24
        for w in words:
            test_line = f"{cur_line} {w}".strip()
            if self.font_med.size(test_line)[0] <= max_w:
                cur_line = test_line
            else:
                if cur_line: lines.append(cur_line)
                cur_line = w
        if cur_line: lines.append(cur_line)

        dy = self.dialogue_rect.y + 14
        for ln in lines:
            tsurf = self.font_med.render(ln, True, (240, 240, 245))
            self.screen.blit(tsurf, (self.dialogue_rect.x + 14, dy))
            dy += self.font_med.get_linesize() + 2

        # Bouncing Advance Indicator
        if self._awaiting_advance and self.typewriter_done:
            bounce = int(math.sin(self.tick * 0.15) * 3)
            prompt_txt = self.font_tiny.render("[ Space / E ] ▼", True, (255, 215, 80))
            self.screen.blit(prompt_txt, (self.dialogue_rect.right - prompt_txt.get_width() - 12,
                                          self.dialogue_rect.bottom - prompt_txt.get_height() - 8 + bounce))

        # 2. Right Pane: Action Controls
        pygame.draw.rect(self.screen, (10, 12, 18), self.menu_panel_rect, border_radius=6)
        pygame.draw.rect(self.screen, (45, 54, 72), self.menu_panel_rect, 1, border_radius=6)

        if self.phase == "main_menu":
            for idx, btn in enumerate(self.main_buttons):
                is_sel = (idx == self.main_menu_idx)
                r = btn["rect"]
                bg_col = (28, 32, 46) if not is_sel else (46, 54, 78)
                pygame.draw.rect(self.screen, bg_col, r, border_radius=6)
                border_col = btn["color"] if is_sel else (60, 68, 88)
                pygame.draw.rect(self.screen, border_col, r, 2 if is_sel else 1, border_radius=6)

                lbl = self.font_med.render(btn["label"], True, (255, 255, 255) if is_sel else (200, 200, 200))
                self.screen.blit(lbl, (r.x + 22, r.y + 8))

                tag = self.font_tiny.render(btn["tag"], True, btn["color"])
                self.screen.blit(tag, (r.x + 24, r.y + 32))

                if is_sel:
                    cur = self.font_small.render("►", True, btn["color"])
                    self.screen.blit(cur, (r.x + 6, r.y + 10))

        elif self.phase == "move_menu":
            moves = self.player_actor.moves
            for idx, r in enumerate(self.move_buttons):
                if idx >= len(moves): break
                m = moves[idx]
                is_sel = (idx == self.move_menu_idx)
                has_pp = m.can_use()

                bg_col = (26, 30, 44) if not is_sel else (42, 50, 72)
                pygame.draw.rect(self.screen, bg_col, r, border_radius=6)
                t_col = TYPE_COLORS.get(m.sin_type, (200, 200, 200))
                border_col = t_col if is_sel else (55, 64, 82)
                pygame.draw.rect(self.screen, border_col, r, 2 if is_sel else 1, border_radius=6)

                name_col = (255, 255, 255) if has_pp else (130, 130, 130)
                lbl = self.font_small.render(m.name, True, name_col)
                self.screen.blit(lbl, (r.x + 18, r.y + 4))

                pp_col = (180, 220, 255) if has_pp else (255, 90, 90)
                pp_txt = self.font_tiny.render(f"PP {m.pp}/{m.max_pp}", True, pp_col)
                self.screen.blit(pp_txt, (r.right - pp_txt.get_width() - 8, r.y + 4))

                # Type pill
                type_rect = pygame.Rect(r.x + 18, r.y + 23, 70, 13)
                pygame.draw.rect(self.screen, t_col, type_rect, border_radius=3)
                type_lbl = self.font_tiny.render(m.sin_type[:6], True, (15, 15, 15))
                self.screen.blit(type_lbl, type_lbl.get_rect(center=type_rect.center))

                if is_sel:
                    cur = self.font_tiny.render("►", True, t_col)
                    self.screen.blit(cur, (r.x + 6, r.y + 7))

            # Move description / tooltip bar
            if self.move_menu_idx < len(moves):
                sel_m = moves[self.move_menu_idx]
                pwr_str = f"PWR: {sel_m.power}" if sel_m.power > 0 else "STATUS"
                acc_str = f"ACC: {sel_m.accuracy}%" if sel_m.accuracy <= 100 else "ACC: --"
                counter_hint = ""
                b_elem = getattr(self.boss_actor, "element", "").upper()
                target_str = getattr(sel_m, "counter_target", "").upper()
                if target_str:
                    if b_elem and (b_elem in target_str or "ALL" in target_str):
                        counter_hint = f" [★ 2.0x vs {self.boss_actor.name}!]"
                    else:
                        counter_hint = f" [Counters: {sel_m.counter_target}]"
                desc_str = f"{pwr_str}  {acc_str}{counter_hint} | {sel_m.description}"
                tip_col = (255, 220, 80) if "★" in counter_hint else (215, 225, 240)
                tip_surf = self.font_tiny.render(desc_str, True, tip_col)
                self.screen.blit(tip_surf, (self.menu_panel_rect.x + 10, self.menu_panel_rect.bottom - 26))

        elif self.phase == "rune_menu":
            runes = getattr(self.player_actor, "runes", [])
            ry = self.menu_panel_rect.y + 8
            for idx, r in enumerate(runes[:3]):
                is_sel = (idx == self.rune_menu_idx)
                name = r.get("name", "Unknown Rune")
                col = (255, 220, 80) if is_sel else (190, 190, 190)
                prefix = "► " if is_sel else "  "
                rtxt = self.font_small.render(f"{prefix}{name}", True, col)
                self.screen.blit(rtxt, (self.menu_panel_rect.x + 12, ry))
                ry += 24

            if runes and self.rune_menu_idx < len(runes):
                desc = runes[self.rune_menu_idx].get("desc", "")
                dt = self.font_tiny.render(desc, True, (170, 180, 200))
                self.screen.blit(dt, (self.menu_panel_rect.x + 12, self.menu_panel_rect.bottom - 24))

        elif self.phase == "turn_executing":
            txt = self.font_small.render("Turn in progress...", True, (160, 180, 210))
            self.screen.blit(txt, txt.get_rect(center=self.menu_panel_rect.center))

    def draw(self):
        self.draw_once_nonflipping()
        pygame.display.flip()