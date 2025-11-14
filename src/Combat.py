import pygame, os, random, time, json
from datetime import datetime
from .settings import ASSETS_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FONT_PATH
try:
    from . import backend_client
except Exception:
    backend_client = None

try:
    from .SaveRoom import show_boss_intro
except Exception:
    show_boss_intro = None

def show_fade_messages(screen, clock, messages, font_size=28, hold_ms=900):
    """
    Show each string in messages one at a time with fade-in, hold, fade-out.
    """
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

#Main boss order (Basically the only thing holding me up :sob:)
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

# Intro lines for when entering the boss room
per_boss_intro_lines = {
    "Sloth": ["You step into a heavy, drowsy chamber.", "A slow breath echoes..."],
    "Greed": ["Gold glitters in the darkness.", "Greed's grin is all you see."],
    "Gluttony": ["A grotesque form looms ahead.", "Gluttony's hunger is insatiable."],
    "Lust": ["A seductive figure beckons.", "Lust's eyes gleam with desire."],
    "Wrath": ["A fiery rage fills the air.", "Wrath's fury is palpable."],
    "Pride": ["A towering presence stands firm.", "Pride's gaze is unyielding."],
    "Envy": ["Shadows shift around you.", "Envy's eyes pierce your soul."],
}

# Mid-battle uhhhh dialog lines
per_boss_combat_dialogs = {
    "Sloth": ["...So tired...", "Why rush?", "Sleep..."],
    "Greed": ["More gold!", "Everything has a price.", "Mine, all mine!"],
    "Gluttony": ["*Idk some slime sounds ig*", "*splashing noises..*", "*burp*"],
    "Lust": ["Come closer...", "Dont be scared Darling.", "You can't resist."],
    "Wrath": ["GRAHHHHHHHHHHHHHHHHH!", "RAHHHHHHHHHHHHHHHHHHHHH!", "DIEEEEEEEEE!"],
    "Pride": ["My Attacks Dont work? Who Decided that.", "Bow before me.", "I am the Sin Of Prides."],
    "Envy": ["The shadows....", "My Shadows will take away yours....", "I am you."],
}

# Defeat lines for bosses
per_boss_defeat_lines = {
    "Sloth": "He seems to have fallen in a trance...",
    "Greed": "Greed's hoard scatters into the gloom.",
    "Gluttony": "You hear a final, gurgling burp...",
    "Lust": "Lust's form dissolves into mist.",
    "Wrath": "Wrath's roar fades into silence.",
    "Pride": "Pride falls, humbled at last.",
    "Envy": "Envy's shadow dissipates into the dark.",
}

# Escape lines (Basically taunting the player :3)
per_boss_escape_lines = {
    "Sloth": "Sloth: Running away?zzzz...",
    "Greed": "Greed: You fled? Heh, the gold will wait.",
    "Gluttony": "*taunting slime sounds*",
    "Lust": "Lust: Run while you can, darling...",
    "Wrath": "You hear a bone-chilling roar...",
    "Pride": "Pride: Hmph as expected from a Mongrel.",
    "Envy": "Envy's gaze follows you as you flee...",
}

# Mappings rune's to bosses
BOSS_TO_RUNE = {
    "Sloth":    {"id": "rune_sloth",    "name": "Sloth Rune",    "desc": "A sluggish rune that saps haste.", "image": "Runes/rune_sloth.png"},
    "Pride":    {"id": "rune_pride",    "name": "Pride Rune",    "desc": "A haughty rune that bolsters vanity.", "image": "Runes/rune_pride.png"},
    "Wrath":    {"id": "rune_wrath",    "name": "Wrath Rune",    "desc": "A burning rune of fury and force.", "image": "Runes/rune_wrath.png"},
    "Envy":     {"id": "rune_envy",     "name": "Envy Rune",     "desc": "A green rune that amplifies covetous thought.", "image": "Runes/rune_envy.png"},
    "Gluttony": {"id": "rune_gluttony", "name": "Gluttony Rune", "desc": "A heavy rune that hungers for more.", "image": "Runes/rune_gluttony.png"},
    "Lust":     {"id": "rune_lust",     "name": "Lust Rune",     "desc": "A beguiling rune that enthralls opponents.", "image": "Runes/rune_lust.png"},
    "Greed":    {"id": "rune_greed",    "name": "Greed Rune",    "desc": "A golden rune that lures fortune and folly.", "image": "Runes/rune_greed.png"},
}

# legacy mapping boss_index -> rune object (for backward compatibility)
BOSS_RUNES = {
    0: BOSS_TO_RUNE["Sloth"],
    1: BOSS_TO_RUNE["Greed"],
    2: BOSS_TO_RUNE["Gluttony"],
    3: BOSS_TO_RUNE["Lust"],
    4: BOSS_TO_RUNE["Wrath"],
    5: BOSS_TO_RUNE["Pride"],
    6: BOSS_TO_RUNE["Envy"],
}

# Combat Into Lines
per_boss_lines = {
    "Sloth": ["A sluggish guardian...","You brace yourself."],
    "Greed": ["Greed watches your every move.","..."],
    "Gluttony": ["As u watch the harmless blob turns into a monstrous foe.","You prepare for battle..."],
    "Lust": ["Lust eyes you with a hungry gaze.","You grip your weapon tighter."],
    "Wrath": ["Wrath roars in fury!","You brace for impact."],
    "Pride": ["Pride stands tall and unyielding.","You feel a chill down your spine."],
    "Envy": ["You see the shadowy figure almost as if a fragment of the past...","You clench your fists."],
}

# ------------------------ Animation helper functions ------------------------

# ------------------ asset path resolver (debug friendly) ------------------
def _resolve_asset_path(path):
    """Resolve path to file: accept absolute, existing path; else try joining with ASSETS_PATH.
        Returns absolute path or None.
    """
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

# Hard carry function for Sprite Animation
def load_spritesheet_frames(path, frame_width=None, frame_height=None, cols=None, rows=None, scale=1):
    """
    Load frames from a spritesheet.
    - path: relative path (resolved with _resolve_asset_path)
    - frame_width/frame_height: pixel size of each frame (if omitted, will try to infer)
    - cols/rows: number of columns/rows in the sheet (optional)
    - scale: integer or float scale factor for output frames
    Returns list of pygame.Surface frames (possibly 1).
    """
    real_path = _resolve_asset_path(path)
    if not real_path:
        return []

    try:
        sheet = pygame.image.load(real_path).convert_alpha()
    except Exception as e:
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
    """Load animations structured as either:
        root_dir/<state_name>/*.png  OR root_dir/*.png (-> state 'idle')
        Returns dict: { state_name: (frames_list, frame_ms) }
    """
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
    """
    Safely append boss_name to bosses_defeated and add rune to saved runes list.
    Returns True on success.
    """
    try:
        from .SaveRoom import load_local_slot, save_local_slot
    except Exception:
        from SaveRoom import load_local_slot, save_local_slot

    saved = load_local_slot(save_slot) or {}

    boss_list = saved.get("bosses_defeated")
    if not isinstance(boss_list, list):
        boss_list = []
    if boss_name:
        try:
            boss_index = BOSS_ORDER.index(boss_name)
            if boss_index not in boss_list:
                boss_list.append(boss_index)
        except ValueError:
            pass
    saved["bosses_defeated"] = boss_list

    runes = saved.get("runes")
    if not isinstance(runes, list):
        runes = []

    if obtained_rune:
        if not any(r.get("id") == obtained_rune.get("id") for r in runes):
            runes.append(obtained_rune)

    saved["runes"] = runes

    if obtained_rune:
        saved["last_obtained_rune"] = obtained_rune.get("id")

    try:
        save_local_slot(save_slot, saved)
        return True
    except Exception:
        try:
            import json, os
            path = os.path.join(ASSETS_PATH, "saves", f"slot{save_slot}.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(saved, fh, indent=2)
            return True
        except Exception:
            return False

# ----------------- Boss combat imports / constants -----------------

# Returns: 0 for tie, 1 if move_a beats move_b, 2 if move_b beats move_a (Basically Rock Paper Scissors. I cant think of a more intense combat rn so meh)

def rps_winner(move_a: str, move_b: str) -> int:
    a = move_a.lower()
    b = move_b.lower()
    if a == b:
        return 0
    # Defend beats Attack
    if a == "defend" and b == "attack":
        return 1
    if b == "defend" and a == "attack":
        return 2
    # Attack beats Distract
    if a == "attack" and b == "distract":
        return 1
    if b == "attack" and a == "distract":
        return 2
    # Distract beats Defend
    if a == "distract" and b == "defend":
        return 1
    if b == "distract" and a == "defend":
        return 2
    return 0


def run_boss_combat_scene(screen, clock, font, player, boss_ent, save_slot):
    """
    Runs a clean, standalone boss combat scene on a blank screen.
    Returns True if player wins, False otherwise.
    """

    # Show boss intro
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


    # -------- Load [Combat].png files for combat sprites --------
    def load_combat_sprite(name):
        """
        Loads the [Combat].png single frame for the given character.
        """
        if name == "Iono":
            folder = f"{name} [C]"
        else:
            folder = f"{name}[C]"
        path = f"Character sprites/{folder}/{name}[Combat].png"
        resolved = _resolve_asset_path(path)
        if resolved and os.path.exists(resolved):
            return pygame.image.load(resolved).convert_alpha()

        surf = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.rect(surf, (180, 40, 40), surf.get_rect())
        try:
            f = pygame.font.Font(None, 18)
        except Exception:
            f = pygame.font.SysFont(None, 18)
        label = f.render(name, True, (255, 255, 255))
        surf.blit(label, (4, 4))
        return surf

    player_img_src = load_combat_sprite("Iono")
    boss_img_src = load_combat_sprite(boss_ent.name)

    # -------- Clear screen and event queue --------
    screen.fill((0, 0, 0))
    pygame.display.flip()
    pygame.event.clear()


    sw, sh = screen.get_size()

    target_player_h = max(48, int(sh * 0.40))
    if player.name.lower() == "iono":
        target_player_h = max(48, int(sh * 0.45))
    pw, ph = player_img_src.get_size()
    player_scale = target_player_h / float(ph)
    player_w = max(1, int(round(pw * player_scale)))
    player_h = max(1, int(round(ph * player_scale)))
    player_img = pygame.transform.scale(player_img_src, (player_w, player_h))

    from .BossRoom import BOSS_METADATA
    meta = BOSS_METADATA.get(boss_ent.name, {})
    meta_scale = float(meta.get("scale", 1.0))
    target_boss_h = int(sh * 0.28 * max(0.6, min(meta_scale, 3.0)))
    bw, bh = boss_img_src.get_size()
    boss_scale = target_boss_h / float(bh)
    boss_w = max(1, int(round(bw * boss_scale)))
    boss_h = max(1, int(round(bh * boss_scale)))
    boss_img = pygame.transform.scale(boss_img_src, (boss_w, boss_h))

    # -------- Build in-memory Actor wrappers (they won't touch room objects) --------
    class Actor:
        def __init__(self, name, img, hp, max_hp):
            self.name = name
            self.image = img
            self.rect = img.get_rect()
            self.hp = int(hp)
            self.max_hp = int(max_hp)
            self.runes = []    
            self.skills = []
        def take_damage(self, amt):
            self.hp = max(0, self.hp - int(amt))

    if player_img is None:
        player_img = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.rect(player_img, (200, 200, 200), player_img.get_rect(), 2)

    iono = Actor("Iono", player_img, getattr(player, "hp", 100), getattr(player, "max_hp", 100))
    iono.runes = list(getattr(player, "runes", []) or [])
    iono.skills = list(getattr(player, "skills", []) or [])

    boss = Actor(boss_ent.name, boss_img, getattr(boss_ent, "hp", 100), getattr(boss_ent, "max_hp", 100))

    # -------- Setup combat state and fonts (use FONT_PATH if available) --------
    try:
        from .settings import FONT_PATH
        menu_font = pygame.font.Font(FONT_PATH, 20)
        small_font = pygame.font.Font(FONT_PATH, 16)
        dialog_font = pygame.font.Font(FONT_PATH, 20)
    except Exception:
        menu_font = pygame.font.SysFont(None, 20)
        small_font = pygame.font.SysFont(None, 16)
        dialog_font = pygame.font.SysFont(None, 20)


    combat = CombatState(iono, boss, screen, dialog_font, clock)
    combat.phase = "iono_menu"
    combat._real_player = player
    combat._save_slot = save_slot

    equipped = None
    for r in iono.runes:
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

    player_won = (boss.hp <= 0 and iono.hp > 0)
    return_to_save = combat.return_to_save


    try:
        if player is not None:
            player.hp = getattr(iono, "hp", getattr(player, "hp", player.hp))
            player.max_hp = getattr(iono, "max_hp", getattr(player, "max_hp", player.max_hp))
    except Exception:
        pass

    try:
        if boss_ent is not None:
            boss_ent.hp = getattr(boss, "hp", getattr(boss_ent, "hp", boss_ent.hp))
            if hasattr(boss_ent, "max_hp"):
                boss_ent.max_hp = getattr(boss, "max_hp", getattr(boss_ent, "max_hp", boss_ent.max_hp))
    except Exception:
        pass

    player_won = (boss.hp <= 0 and iono.hp > 0)

    if player_won:
        try:
            if boss.name == "Envy":
                rune_dict = None  
            else:
                rune_dict = BOSS_TO_RUNE.get(boss.name)
            update_save_on_boss_defeat(save_slot, boss.name, obtained_rune=rune_dict)
        except Exception:
            pass

        defeat_line = per_boss_defeat_lines.get(boss.name, f"{boss.name} has been defeated.")

        try:
            if combat is not None:
                combat._set_result_text(defeat_line)
                combat._awaiting_advance = True
                combat._last_result_text = defeat_line

                while getattr(combat, "_awaiting_advance", False):
                    dt = clock.tick(60)
                    for ev in pygame.event.get():
                        if ev.type == pygame.QUIT:
                            pygame.quit(); raise SystemExit
                        combat.handle_event(ev)
                    try:
                        combat.draw()
                    except Exception:
                        combat.draw_once_nonflipping()
                        pygame.display.flip()
                        combat.clock.tick(60)

                try:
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
                show_fade_messages(screen, clock, [f"{boss.name} has been defeated."])
                show_fade_messages(screen, clock, ["You feel a shift in your surroundings."])
            except Exception:
                pygame.time.delay(900)
        except Exception:
            try:
                show_fade_messages(screen, clock, [defeat_line])
                show_fade_messages(screen, clock, ["You feel a shift in your surroundings."])
            except Exception:
                pygame.time.delay(900)

        try:
            player.hp = min(player.max_hp, player.hp + 20)
        except Exception:
            pass

        return True, True

    else:
        try:
            show_fade_messages(screen, clock, ["Iono has fallen..."])
            try:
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
                pass
        except Exception:
            pygame.time.delay(900)

        choice = None

        button_w, button_h = 120, 40
        center_x = screen.get_width() // 2
        retry_rect = pygame.Rect(center_x - button_w // 2, screen.get_height()//2 + 10, button_w, button_h)

        while choice is None:
            dt = clock.tick(60)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); raise SystemExit
                if ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_r):
                        choice = "retry"
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    mx, my = ev.pos
                    if retry_rect.collidepoint(mx, my):
                        choice = "retry"

            overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 160))
            screen.blit(overlay, (0, 0))
            try:
                title_font = pygame.font.Font(FONT_PATH, 28)
            except Exception:
                title_font = pygame.font.SysFont(None, 28)
            t = title_font.render("Iono has fallen...", True, (255,255,255))
            screen.blit(t, (screen.get_width()//2 - t.get_width()//2, screen.get_height()//2 - 80))

            try:
                button_font = pygame.font.Font(FONT_PATH, 20)
            except Exception:
                button_font = pygame.font.SysFont(None, 20)
            retry_text = button_font.render("Retry", True, (255,255,255))

            pygame.draw.rect(screen, (40,120,40), retry_rect, border_radius=6)
            screen.blit(retry_text, retry_text.get_rect(center=retry_rect.center))

            pygame.display.flip()
        # return to save room (player will respawn/heal there)
        return False, True


class CombatState:
    """
    CombatState (replacement)

    - Boss size mapping per request (Sloth==Iono, Pride=1.5x, Wrath=2x, Envy==Iono,
      Gluttony=2x, Lust==Iono, Greed=0.8x).
    - Sprites scaled by screen height * base fraction * boss_multiplier.
    - Anchors computed from scaled sizes so sprites always fully visible.
    - HP bars drawn BELOW sprites (red fill, white outline).
    - Vertical menu centered and moved up by ~8px relative to previous.
    """

    # Boss scale multipliers (Basically to set boss sizes cos i am incompetent with making sprites)
    BOSS_SCALE_MAP = {
        "Sloth": 1.0,
        "Pride": 1.5,
        "Wrath": 2.0,
        "Envy": 1.0,
        "Gluttony": 2.0,
        "Lust": 1.0,
        "Greed": 0.8,
    }

    # Boss position offsets (Again another case of bad sprite design causing me to move them in code)
    BOSS_POS_OFFSETS = {
        "Sloth": (-150, 240),
        "Pride": (-120, 130),
        "Wrath": (0, 50),
        "Envy": (-150, 240),
        "Gluttony": (-50, 80),
        "Lust": (-150, 240),
        "Greed": (-190, 280),
    }

    def __init__(self, player, boss, screen, font, clock):
        import os
        from .settings import FONT_PATH

        self.player = player
        self.boss = boss
        self.screen = screen
        self.clock = clock

        try:
            self.font_small = pygame.font.Font(FONT_PATH, 16)
            self.font_med = pygame.font.Font(FONT_PATH, 22)
            self.font_large = pygame.font.Font(FONT_PATH, 28)
        except Exception:
            self.font_small = pygame.font.SysFont(None, 16)
            self.font_med = pygame.font.SysFont(None, 22)
            self.font_large = pygame.font.SysFont(None, 28)

        # --- HP bar visual themes per Sin (RBG Boss HP Bar w feature ngl)---
        self.hp_themes = {
            "wrath": {
                "fill": (220, 40, 40),
                "bg":   (40, 20, 20),
                "border": (255, 255, 255),
                "glow": (255, 80, 50, 80),
            },
            "sloth": {
                "fill": (90, 140, 220),
                "bg":   (20, 30, 40),
                "border": (220, 230, 255),
                "glow": (80, 140, 255, 48),
            },
            "greed": {
                "fill": (220, 190, 40),
                "bg":   (40, 36, 18),
                "border": (255, 245, 170),
                "glow": (255, 220, 80, 64),
            },
            "gluttony": {
                "fill": (180, 80, 200),
                "bg":   (36, 20, 36),
                "border": (240, 190, 240),
                "glow": (200, 100, 220, 64),
            },
            "lust": {
                "fill": (230, 110, 180),
                "bg":   (32, 16, 24),
                "border": (255, 200, 230),
                "glow": (255, 120, 200, 56),
            },
            "pride": {
                "fill": (240, 220, 140),
                "bg":   (40, 36, 24),
                "border": (255, 255, 230),
                "glow": (255, 240, 160, 48),
            },
            "default": {
                "fill": (190, 40, 40),
                "bg":   (40, 40, 40),
                "border": (255, 255, 255),
                "glow": (200, 60, 60, 64),
            }
        }


        self._hp_pulse_tick = 0
        self._hp_pulse_dir = 1

        self._e_alpha = 255
        self._e_alpha_dir = -1

        # --- Load background image for combat ---
        bg_path = _resolve_asset_path("Backgrounds/combat_bg.png")
        if bg_path:
            self.bg_image = pygame.image.load(bg_path).convert()
            self.bg_image = pygame.transform.scale(self.bg_image, self.screen.get_size())
        else:
            self.bg_image = None

        # states & menus
        self.phase = "iono_menu"
        self.menu_index = 0
        self.result_text = ""
        self.return_to_save = False
        self.active_rune = None

        # consumed runes tracking
        self._consumed_runes = []   
        self._runes_used_this_battle = set()  
        self._real_player = None
        self._save_slot = None
        self._pending_escape = False
        self._boss_used_rune = False
        self._player_used_rune = False  

        self._awaiting_advance = False
        self._last_result_text = ""


        try:
            _f_e = pygame.font.Font(FONT_PATH, 16)
        except Exception:
            _f_e = pygame.font.SysFont(None, 16)
        _e_surf = _f_e.render("E", True, (255,255,255))
        self._e_prompt = pygame.Surface((_e_surf.get_width()+12, _e_surf.get_height()+10), pygame.SRCALPHA)
        pygame.draw.rect(self._e_prompt, (60,60,60,220), self._e_prompt.get_rect(), border_radius=6)
        pygame.draw.rect(self._e_prompt, (220,220,220), self._e_prompt.get_rect(), 1, border_radius=6)
        self._e_prompt.blit(_e_surf, (6,5))

        self._boss_alpha = 255

        self.result_display_ms = 1200  
        self._result_shown_until = 0   

        self._last_boss_dialog_time = pygame.time.get_ticks()

        self.iono_menu = ["FIGHT", "RUNES", "ESCAPE"]
        self.fight_menu = ["Attack", "Defend", "Distract"]

        self.iono_menu = ["FIGHT", "RUNES", "ESCAPE"]
        self.fight_menu = ["Attack", "Defend", "Distract"]

        w, h = self.screen.get_size()

        menu_w, menu_h, menu_gap = 240, 48, 62
        start_x = max(48, int(w * 0.08)) 
        total_h = len(self.iono_menu) * menu_gap - (menu_gap - menu_h)
        start_y = max(64, (h // 2) - (total_h // 2))

        self.menu_items = list(self.iono_menu)
        self.menu_rects = [
            pygame.Rect(start_x, start_y + i * menu_gap, menu_w, menu_h)
            for i in range(len(self.menu_items))
        ]
        self.menu_index = 0

        self.active_buff = None
        self.buff_turns = 0

        base_player_frac = 0.45   
        base_boss_frac = 0.30     

        boss_name = getattr(self.boss, "name", None) or ""
        boss_mult = float(self.BOSS_SCALE_MAP.get(boss_name, 1.0))

        target_player_h = max(48, int(h * base_player_frac))
        target_boss_h = max(48, int(h * base_boss_frac * boss_mult))

        def scale_to_h(img, tgt_h):
            if img is None:
                return None
            iw, ih = img.get_size()
            if ih == 0:
                return img
            scale = tgt_h / float(ih)
            nw = max(1, int(round(iw * scale)))
            nh = max(1, int(round(ih * scale)))
            try:
                return pygame.transform.scale(img, (nw, nh))
            except Exception:
                return pygame.transform.scale(img, (nw, nh))

        self.player_image = scale_to_h(getattr(self.player, "image", None), target_player_h)
        self.boss_image = scale_to_h(getattr(self.boss, "image", None), target_boss_h)

        left_margin = 48
        bottom_margin = 48
        p_h = self.player_image.get_height() if self.player_image else 96
        self.player_anchor = (left_margin, h - p_h - bottom_margin)

        right_margin = 48
        b_w = self.boss_image.get_width() if self.boss_image else 96
        self.boss_anchor = (w - b_w - right_margin, 64)

        boss_key = str(getattr(self.boss, "name", "") or "").strip()
        offset = (0, 0)
        if boss_key:
            offset = self.BOSS_POS_OFFSETS.get(boss_key,
                      self.BOSS_POS_OFFSETS.get(boss_key.lower(),
                      self.BOSS_POS_OFFSETS.get(boss_key.capitalize(), (0, 0))))
        self.boss_anchor = (self.boss_anchor[0] + offset[0], self.boss_anchor[1] + offset[1])

        # --- Layout constants ---
        MENU_W = 240
        MENU_H = 56
        MENU_GAP = 14
        CENTER_COLUMN_SEP = 40
        DIALOG_W = 560
        DIALOG_H = 160
        BOTTOM_OFFSET = 24

        total_menu_height = len(self.iono_menu) * MENU_H + (len(self.iono_menu) - 1) * MENU_GAP
        menu_x = (w // 2) - 300
        menu_y = (h - BOTTOM_OFFSET) - total_menu_height
        if menu_y < 8:
            menu_y = 8  

        dialog_x = menu_x + MENU_W + CENTER_COLUMN_SEP
        dialog_y = menu_y + (total_menu_height - DIALOG_H) // 2

        self.menu_items = list(self.iono_menu)
        self.menu_rects = [
            pygame.Rect(menu_x, menu_y + i * (MENU_H + MENU_GAP), MENU_W, MENU_H)
            for i in range(len(self.menu_items))
        ]
        self.result_box = pygame.Rect(dialog_x, dialog_y, DIALOG_W, DIALOG_H)

        # --- HP bar offsets (Kind of a controller to move around hp Bars in dialog) ---
        self.hp_bar_offset_y = -30       
        self.boss_hp_bar_offset_y = 40  

    # ---------------------------
    # Flavor text helper
    # ---------------------------

    def apply_rune_effect(self, rune, owner="player"):
        """
        Apply a rune's effect. Runes are permanent inventory items but single-use per battle.
        The effect only lasts within this fight.
        """
        rid = rune.get("id", "").lower()
        name = rune.get("name", rid.replace("_", " ").title())
        if owner == "boss":
            msg = f"{self.boss.name} has activated {name}"
        else:
            msg = f"Rune activated: {name}"

        if rid in getattr(self, "_runes_used_this_battle", set()):
            msg = f"You already used {name} this battle!"
            self._set_result_text(msg)
            self._awaiting_advance = True
            self._last_result_text = msg
            return

        user = self.player
        target = self.boss
        if owner == "boss":
            user, target = self.boss, self.player

        user._temp_effects = getattr(user, "_temp_effects", {})
        target._temp_effects = getattr(target, "_temp_effects", {})

        # --- RUNE EFFECTS (The Fun Part) ---

        # WRATH: deal 25 true dmg to enemy, 5 self dmg
        if "wrath" in rid:
            target.hp = max(0, target.hp - 25)
            user.hp = max(0, user.hp - 5)
            msg += "\nThe rune burns with fury! You take 5 damage but deal 25 true damage!"

        # PRIDE: double user dmg for 1 turn
        elif "pride" in rid:
            user.active_buff = "damage"
            user.buff_turns = 1
            msg += "\nYour pride surges — your next attack will be twice as strong!"

        # GLUTTONY: heal 50% of remaining HP
        elif "gluttony" in rid:
            heal_amount = int(user.hp * 0.5)
            user.hp = min(user.max_hp, user.hp + heal_amount)
            msg += f"\nGluttony's feast: heal {heal_amount} HP (50% of remaining HP)!"

        # SLOTH: skip your next turn but heal 35 HP
        elif "sloth" in rid:
            user.hp = min(user.max_hp, user.hp + 35)
            user._temp_effects["skip_next_turn"] = True
            msg += "\nYou rest for a moment, regaining 35 HP..."

        # LUST: heal 10 HP and reduce opponent damage by 5 for 2 turns
        elif "lust" in rid:
            user.hp = min(user.max_hp, user.hp + 10)
            target._temp_effects["dmg_reduction"] = 5
            target._temp_effects["dmg_reduction_turns"] = 2
            msg += "\nYour charm weakens your foe! You regain 10 HP and they deal 5 less damage for 2 turns."

        # GREED: heal 20 HP, but reduce damage by 5 for 1 turn
        elif "greed" in rid:
            user.hp = min(user.max_hp, user.hp + 20)
            user._temp_effects["dmg_reduction"] = 5
            msg += "\nGreed's blessing: heal 20 HP, but your damage is reduced by 5 for this turn!"

        elif "envy" in rid:
            if owner == "boss":
                if self.player.hp > 50:
                    self.boss.hp = self.player.hp
                    msg += "\nThe shadows grant Envy power."
                else:
                    msg += "\nThe shadows have abandoned Envy."
            else:
                msg += "\nNothing happens... perhaps this rune is inert."
        else:
            msg += "\nNothing happens... perhaps this rune is inert."


        self._set_result_text(msg)
        self._awaiting_advance = True
        self._last_result_text = msg

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
        except Exception:
            pass
        try:
            from .settings import ASSETS_PATH
            sound_path = os.path.join(ASSETS_PATH, "Music", "RuneActivation.mp3")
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

        used = getattr(self, "_runes_used_this_battle", set())
        used.add(rid)
        self._runes_used_this_battle = used

    def _flavor_for_result(self, a_move, b_move, winner, a_name="Iono", b_name=None):
        b_name = b_name or "the foe"
        a = a_move.lower(); b = b_move.lower()
        if winner == 0:
            # tie
            if a == "attack":
                return "Both charge at each other but are flung backwards."
            if a == "defend":
                return "Both clench their bodies, awaiting the other's move."
            if a == "distract":
                return "A clever feint from both sides — each reads the other's tells and retreats."
            return "They clash, neither gaining the upper hand."
        elif winner == 1:
            return f"{a_name} gains the upper hand — a clever move topples {b_name}."
        else:
            return f"{b_name} seizes the advantage and strikes true."

    # ---------------------------
    # Event handling
    # ---------------------------

    def handle_event(self, event):
        if getattr(self, "_awaiting_advance", False):
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE):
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
                self._awaiting_advance = False
                self.result_text = ""
                self._last_result_text = ""
                self.phase = "iono_menu"
                self.menu_items = list(self.iono_menu)
                self.menu_index = 0
                if self._pending_escape:
                    self.fade_and_escape()
                    self._pending_escape = False
            return
        if self.phase in ("iono_menu", "fight_menu", "skill_menu", "rune_menu"):
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    if self.menu_rects:
                        self.menu_index = (self.menu_index - 1) % len(self.menu_rects)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    if self.menu_rects:
                        self.menu_index = (self.menu_index + 1) % len(self.menu_rects)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    choice = self.menu_items[self.menu_index]
                    self.select_option(choice)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                for i, r in enumerate(self.menu_rects):
                    if r.collidepoint(mx, my):
                        self.menu_index = i
                        self.select_option(self.menu_items[i])
                        break

    def _set_result_text(self, text, duration_ms=None):
        """Set result text and schedule clearing after duration_ms (defaults to result_display_ms)."""
        self.result_text = str(text) if text else ""
        dur = int(duration_ms) if duration_ms is not None else int(self.result_display_ms)
        try:
            self._result_shown_until = pygame.time.get_ticks() + max(1, dur)
        except Exception:
            import time as _t
            self._result_shown_until = int(_t.time() * 1000) + dur

    # ---------------------------
    # Menu logic
    # ---------------------------

    def select_option(self, choice):
        if self.phase == "iono_menu":
            if choice == "FIGHT":
                self.phase = "fight_menu"
                self.menu_items = list(self.fight_menu)
                self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                                   for i in range(len(self.menu_items))]
                self.menu_index = 0
            elif choice == "RUNES":
                if self._player_used_rune:
                    self._set_result_text("Rune already used this battle.")
                    self._awaiting_advance = True
                    self._last_result_text = "Rune already used this battle."
                    self.phase = "iono_menu"
                    self.menu_items = list(self.iono_menu)
                    self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                                       for i in range(len(self.menu_items))]
                    self.menu_index = 0
                    return
                equipped = None
                for r in getattr(self.player, "runes", []):
                    if r.get("equipped"):
                        equipped = r
                        break
                if equipped:
                    try:
                        self.apply_rune_effect(equipped, owner="player")
                        self._player_used_rune = True
                    except Exception:
                        pass
                else:
                    self._set_result_text("No equipped rune.")
                    self._awaiting_advance = True
                    self._last_result_text = "No equipped rune."
                    self.phase = "iono_menu"
                    self.menu_items = list(self.iono_menu)
                    self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                                       for i in range(len(self.menu_items))]
                    self.menu_index = 0
            elif choice == "ESCAPE":
                msg = per_boss_escape_lines.get(self.boss.name, f"{self.boss.name}: Run away, coward!")
                self._set_result_text(msg)
                self._awaiting_advance = True
                self._last_result_text = msg
                self._pending_escape = True

        elif self.phase == "fight_menu":
            self.execute_fight(choice)

        elif self.phase == "rune_menu":
            runes = getattr(self.player, "runes", [])

            if not runes:
                self._set_result_text("No runes available.")
                self.phase = "iono_menu"
                self.menu_items = list(self.iono_menu)
                self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                                   for i in range(len(self.menu_items))]
                self.menu_index = 0
                return

            if self.menu_index >= len(runes):
                self._set_result_text("Invalid rune selection.")
                return

            chosen_rune = runes[self.menu_index]
            rname = chosen_rune.get("name", "Unknown Rune")
            rdesc = chosen_rune.get("desc", "")
            self._set_result_text(f"Rune: {rname} — {rdesc}" if rdesc else f"Rune: {rname}")
            icon_path = chosen_rune.get("image", "")
            icon = None
            if icon_path:
                resolved = _resolve_asset_path(icon_path)
                if resolved and os.path.exists(resolved):
                    try:
                        icon = pygame.image.load(resolved).convert_alpha()
                    except Exception:
                        pass
            self.active_rune = {
                "icon": icon,
                "owner": "player",
                "started_at": pygame.time.get_ticks(),
                "duration": 2200,
            }
            try:
                self.apply_rune_effect(chosen_rune, owner="player")
            except Exception:
                pass

            self.phase = "iono_menu"
            self.menu_items = list(self.iono_menu)
            self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                               for i in range(len(self.menu_items))]
            self.menu_index = 0

    # ---------------------------
    # Fight logic (RPS)
    # ---------------------------
    def execute_fight(self, move):
        """Resolve player move vs boss move (RPS), apply damage/buffs, then show result and wait for E to continue."""

        if getattr(self.player, "_temp_effects", {}).get("skip_next_turn"):
            self.player._temp_effects["skip_next_turn"] = False
            self._set_result_text("You are still resting this turn...")
            self._awaiting_advance = True
            self._last_result_text = "You are still resting this turn..."
            return
        if getattr(self.boss, "_temp_effects", {}).get("skip_next_turn"):
            self.boss._temp_effects["skip_next_turn"] = False
            self._set_result_text(f"{self.boss.name} is still recovering and skips their turn!")
            self._awaiting_advance = True
            self._last_result_text = f"{self.boss.name} is still recovering and skips their turn!"
            return

        # Special: if boss hp <= half max and hasn't used rune yet, use its rune (2nd phase typa seee)
        if not self._boss_used_rune and getattr(self.boss, "hp", 999) <= getattr(self.boss, "max_hp", 100) // 2:
            rune = BOSS_TO_RUNE.get(self.boss.name)
            if rune:
                self.apply_rune_effect(rune, owner="boss")
                self._boss_used_rune = True
                return
        boss_move = random.choice(self.fight_menu)
        winner = rps_winner(move, boss_move)

        player_dmg = 70 #I Just Cranked this up for the Project Presentation. Normal Value will be at 5
        boss_dmg = 5

        if getattr(self, "active_buff", None) == "damage":
            player_dmg *= 2
            self.buff_turns -= 1
            if self.buff_turns <= 0:
                self.active_buff = None

        dmg_red = getattr(self.player, "_temp_effects", {}).get("dmg_reduction", 0)
        if dmg_red > 0:
            player_dmg = max(0, player_dmg - dmg_red)
            turns = getattr(self.player, "_temp_effects", {}).get("dmg_reduction_turns", 1)
            turns -= 1
            if turns > 0:
                self.player._temp_effects["dmg_reduction_turns"] = turns
            else:
                del self.player._temp_effects["dmg_reduction"]
                if "dmg_reduction_turns" in self.player._temp_effects:
                    del self.player._temp_effects["dmg_reduction_turns"]

        if getattr(self.boss, "active_buff", None) == "damage":
            boss_dmg *= 2
            self.boss.buff_turns -= 1
            if self.boss.buff_turns <= 0:
                self.boss.active_buff = None

        boss_dmg_red = getattr(self.boss, "_temp_effects", {}).get("dmg_reduction", 0)
        if boss_dmg_red > 0:
            boss_dmg = max(0, boss_dmg - boss_dmg_red)
            turns = getattr(self.boss, "_temp_effects", {}).get("dmg_reduction_turns", 1)
            turns -= 1
            if turns > 0:
                self.boss._temp_effects["dmg_reduction_turns"] = turns
            else:
                del self.boss._temp_effects["dmg_reduction"]
                if "dmg_reduction_turns" in self.boss._temp_effects:
                    del self.boss._temp_effects["dmg_reduction_turns"]

        text = self._flavor_for_result(move, boss_move, winner, a_name="Iono", b_name=self.boss.name)

        if move.lower() == "distract" and boss_move.lower() == "distract":
            self._set_result_text(text)
            self._awaiting_advance = True
            self._last_result_text = text
            return

        if winner == 1:
            self.boss.hp = max(0, self.boss.hp - player_dmg)
        elif winner == 2:
            if getattr(self, "boss_skip_next", False):
                text += "\nThe foe was stunned and couldn't strike!"
                self.boss_skip_next = False
            elif getattr(self.player, "_skip_next", False):
                text += "\nYou were slowed and couldn't dodge!"
                self.player._skip_next = False
            else:
                self.player.hp = max(0, self.player.hp - boss_dmg)

        # Display the resulting text and wait for player advance (E/Enter/Space)
        self._set_result_text(text)
        self._awaiting_advance = True
        self._last_result_text = text

        if self.player.hp <= 0 or self.boss.hp <= 0:
            self.phase = "ended"

    # ---------------------------
    # Skill execution
    # ---------------------------

    def execute_skill(self, skill):
        st = skill.get("type", "")
        name = skill.get("name", "Skill")
        desc = skill.get("desc", "")
        msg = f"Iono used {name}! {desc}"
        self._set_result_text(msg)
        self._awaiting_advance = True
        self._last_result_text = msg
        if st == "buff":
            self.active_buff = "damage"
            self.buff_turns = skill.get("turns", 1)
        elif st == "heal":
            heal_amt = skill.get("value", 25)
            self.player.hp = min(self.player.max_hp, self.player.hp + heal_amt)
        elif st == "damage":
            dmg = skill.get("value", 30)
            self.boss.hp = max(0, self.boss.hp - dmg)

        self.phase = "iono_menu"
        self.menu_items = list(self.iono_menu)
        self.menu_rects = [pygame.Rect(self.menu_rects[0].x, self.menu_rects[0].y + i * 62, 240, 48)
                           for i in range(len(self.menu_items))]
        self.menu_index = 0

    def _draw_rune_description(self, runes, index):
        """Draw the name + description for the rune at index in the right-hand dialog area."""
        runes = getattr(self.player, "runes", [])
        if not runes or index < 0 or index >= len(runes):
            return
        r = runes[index]
        name = r.get("name", "Unknown Rune")
        desc = r.get("desc", "")
        try:
            from .settings import FONT_PATH
            df = pygame.font.Font(FONT_PATH, 16)
            nf = pygame.font.Font(FONT_PATH, 20)
        except Exception:
            df = pygame.font.SysFont(None, 16)
            nf = pygame.font.SysFont(None, 20)

        right_x = self.screen.get_width() // 2 + 80
        bottom_y = self.screen.get_height() - 220
        name_s = nf.render(name, True, (230,230,230))
        self.screen.blit(name_s, (right_x, bottom_y))
        lines = []
        import textwrap
        wrap_chars = 48
        for chunk in textwrap.wrap(desc, width=wrap_chars):
            lines.append(chunk)
        oy = bottom_y + name_s.get_height() + 8
        for ln in lines:
            s = df.render(ln, True, (200,200,200))
            self.screen.blit(s, (right_x, oy))
            oy += s.get_height() + 4

    # ---------------------------
    # Escape visual + flag
    # ---------------------------

    def fade_and_escape(self):
        surf = self.screen
        fade = pygame.Surface(surf.get_size())
        fade.fill((0, 0, 0))
        for alpha in range(0, 255, 12):
            fade.set_alpha(alpha)
            self.draw_once_nonflipping()
            surf.blit(fade, (0, 0))
            pygame.display.flip()
            self.clock.tick(60)
        pygame.time.delay(500)
        self.return_to_save = True
        self.phase = "ended"

    def fade_out_boss(self, duration_ms=700):
        """
        Animate boss sprite fading out by lowering self._boss_alpha.
        Leaves self.boss_image = None at the end so it won't be drawn further.
        """
        surf = self.screen
        steps = max(1, int(duration_ms / 16))
        try:
            for i in range(steps + 1):
                frac = i / float(steps)
                self._boss_alpha = int(max(0, 255 * (1.0 - frac)))
                self.draw_once_nonflipping()
                pygame.display.flip()
                self.clock.tick(60)
        except Exception:
            pass
        try:
            self.boss_image = None
        except Exception:
            pass
        self._boss_alpha = 255

    # ---------------------------
    # Drawing helpers
    # ---------------------------

    def draw_once_nonflipping(self):
        w, h = self.screen.get_size()
        if self.bg_image:
            self.screen.blit(self.bg_image, (0, 0))
        else:
            self.screen.fill((0, 0, 0))

        # --- Player sprite ---
        if self.player_image:
            px, py = self.player_anchor
            self.screen.blit(self.player_image, (px, py))


        # --- Boss sprite ---
        if self.boss_image:
            bx, by = self.boss_anchor
            try:
                bsurf = self.boss_image.copy()
                bsurf.set_alpha(getattr(self, "_boss_alpha", 255))
                self.screen.blit(bsurf, (bx, by))
            except Exception:
                self.screen.blit(self.boss_image, (bx, by))


        # --- Menu column ---

        for i, rect in enumerate(self.menu_rects):
            color = (210, 210, 210) if i != self.menu_index else (180, 180, 180)
            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            label = self.font_med.render(self.menu_items[i], True, (16, 16, 16))
            self.screen.blit(label, label.get_rect(center=rect.center))

        # --- Result (dialog) box ---
        pygame.draw.rect(self.screen, (0, 0, 0), self.result_box)          
        pygame.draw.rect(self.screen, (255, 255, 255), self.result_box, 2) 

        now = pygame.time.get_ticks()
        if self.result_text and not getattr(self, "_awaiting_advance", False) and now >= getattr(self, "_result_shown_until", 0):
            self.result_text = ""
            self._result_shown_until = 0

        if self.result_text:
            font_for_dialog = self.font_med
            text = self.result_text.replace("\t", " ")
            words = text.split()
            max_w = self.result_box.width - 16
            lines = []
            cur_line = ""
            for wrd in words:
                test_line = cur_line + (" " if cur_line else "") + wrd
                if font_for_dialog.size(test_line)[0] <= max_w:
                    cur_line = test_line
                else:
                    if cur_line:
                        lines.append(cur_line)
                    cur_line = wrd
            if cur_line:
                lines.append(cur_line)
            line_h = font_for_dialog.get_linesize()
            total_h = len(lines) * line_h
            start_y = self.result_box.top + (self.result_box.height - total_h) // 2
            for i, ln in enumerate(lines):
                surf = font_for_dialog.render(ln, True, (255, 255, 255))
                self.screen.blit(surf, surf.get_rect(center=(self.result_box.centerx, start_y + i * line_h + line_h//2)))
        else:

            # --- HP bars inside dialog box (cleaner visual) ---
            pad_x = 16
            pad_y = 14
            bar_gap = 18
            bar_w = self.result_box.width - pad_x * 2
            bar_h = 10
            base_x = self.result_box.left + pad_x
            base_y = self.result_box.top + pad_y

            def draw_hp_bar(label, cur, mx, y, fill_color, bg_color=(30, 30, 30), border_color=(255, 255, 255)):
                pygame.draw.rect(self.screen, bg_color, (base_x, y, bar_w, bar_h))
                ratio = max(0.0, min(1.0, cur / mx))
                fill_w = int(bar_w * ratio)
                if fill_w > 0:
                    pygame.draw.rect(self.screen, fill_color, (base_x, y, fill_w, bar_h))
                    glow = pygame.Surface((fill_w, bar_h + 3), pygame.SRCALPHA)
                    glow.fill((*fill_color, 50))
                    self.screen.blit(glow, (base_x, y - 1))
                pygame.draw.rect(self.screen, border_color, (base_x, y, bar_w, bar_h), 1)
                txt = self.font_small.render(f"{label}: {cur}/{mx}", True, (255, 255, 255))
                self.screen.blit(txt, (base_x + 4, y - txt.get_height() - 2))


            p_cur = getattr(self.player, "hp", 0)
            p_max = getattr(self.player, "max_hp", 100)
            b_cur = getattr(self.boss, "hp", 0)
            b_max = getattr(self.boss, "max_hp", 100)
            box_center_y = self.result_box.centery

            bar_h = 10
            bar_gap = 18

            boss_y = int(box_center_y - (bar_h // 2)) + int(getattr(self, "boss_hp_bar_offset_y", 0))

            default_player_above = bar_h + 15  
            player_y = boss_y - default_player_above + int(getattr(self, "hp_bar_offset_y", 0))

            draw_hp_bar(self.player.name, p_cur, p_max, player_y, (200, 60, 60))
            draw_hp_bar(self.boss.name, b_cur, b_max, boss_y, (230, 210, 60))

        self._hp_pulse_tick += self._hp_pulse_dir * 0.08
        if self._hp_pulse_tick > 1.6 or self._hp_pulse_tick < -1.6:
            self._hp_pulse_dir *= -1


        self._e_alpha += self._e_alpha_dir * 5
        if self._e_alpha <= 100:
            self._e_alpha = 100
            self._e_alpha_dir = 1
        if self._e_alpha >= 255:
            self._e_alpha = 255
            self._e_alpha_dir = -1

        if self.result_text and getattr(self, "_awaiting_advance", False):
            ep = self._e_prompt.copy()
            ep.set_alpha(int(self._e_alpha))
            ex = self.result_box.right - ep.get_width() - 12
            ey = self.result_box.top + 12
            self.screen.blit(ep, (ex, ey))

        now = pygame.time.get_ticks()
        if not self.result_text and not getattr(self, "_awaiting_advance", False) and now - self._last_boss_dialog_time > 8000:
            boss_dialogs = per_boss_combat_dialogs.get(self.boss.name, [])
            if boss_dialogs:
                dialog_text = random.choice(boss_dialogs)
                self._set_result_text(dialog_text, 4000)  
                self._awaiting_advance = True
                self._last_result_text = dialog_text
                self._last_boss_dialog_time = now

    def draw(self):
        self.draw_once_nonflipping()
        if self.phase == "rune_menu":
            runes = getattr(self.player, "runes", None)
            if runes is None:
                runes = getattr(self.player, "skills", []) or []
            self._draw_rune_description(runes, self.menu_index)
        pygame.display.flip()