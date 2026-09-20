import pygame
import logging
import os
from .settings import (
    PLAYER_SPEED,
    GRAVITY,
    JUMP_FORCE,
    ANIM_BASE_FPS,
    ANIM_MULTIPLIER_JUMP,
    ANIM_MULTIPLIER_SWORD,
    ANIM_MAX_ADVANCES,
    JUMP_COOLDOWN_MS,
    ASSETS_PATH,
)

logger = logging.getLogger(__name__)

EXPECTED_ANIMATIONS = ["idle", "left", "right", "jump", "draw", "sheathe"]


class Player(pygame.sprite.Sprite):
    def __init__(self, x, y, animations, validate=True):
        super().__init__()
        self.rect = pygame.Rect(x, y, 32, 32)
        self.vel_x = 0.0
        self.vel_y = 0.0
        self.grounded = False

        # animations
        self.animations = animations or {}
        self.current_animation = "idle"
        self.frame_index = 0
        self.frame_timer = 0.0
        self.frame_speed = float(ANIM_BASE_FPS)
        self.image = self._make_placeholder_surface()

        # state
        self.moving_last_frame = False
        self.last_dir = 1  # 1 => right, -1 => left
        self.sword_anim_done = True
        self.next_animation = None

        # jump cooldown to avoid spam jumping (ms) from settings
        self._jump_cooldown_ms = int(JUMP_COOLDOWN_MS)
        self._last_jump_time = -9999

        # Jump feel improvements (coyote time & jump buffer)
        self._coyote_timer = 0.0
        self._jump_buffer_timer = 0.0
        self.particles = []

        # track when current animation started (ms)
        self._anim_started_at = pygame.time.get_ticks()

        # --- Health (for combat) ---
        # default starting max HP = 80 per spec
        self.max_hp = 80
        self.hp = 80

        # name for combat UI
        self.name = "Iono"

        # runes for combat (earned from bosses)
        self.runes = []

        

        if validate:
            self.validate_animations()

        # ensure valid start image
        if self.current_animation not in self.animations or not self.animations[self.current_animation]:
            fallback = next((k for k, v in self.animations.items() if v), None)
            self.current_animation = fallback or "idle"
            if not fallback:
                self.image = self._make_placeholder_surface()

    # -------------------------------------------------
    # UTILITIES
    # -------------------------------------------------
    def _make_placeholder_surface(self):
        s = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.line(s, (255, 0, 255), (0, 0), (31, 31))
        pygame.draw.line(s, (255, 0, 255), (31, 0), (0, 31))
        return s

    def validate_animations(self):
        missing, empty = [], []
        for key in EXPECTED_ANIMATIONS:
            if key not in self.animations:
                missing.append(key)
            elif not self.animations[key]:
                empty.append(key)
        if missing or empty:
            logger.warning("Missing/empty animations: %s %s", missing, empty)
            for key in EXPECTED_ANIMATIONS:
                if key not in self.animations or not self.animations[key]:
                    self.animations[key] = [self._make_placeholder_surface()]

    # -------------------------------------------------
    # INPUT + MOVEMENT
    # -------------------------------------------------
    def handle_input(self, keys):
        """
        Reads keyboard state (pygame.key.get_pressed() result) and updates velocities
        and animation transitions. Supports WASD and Arrow Keys.
        """
        moving = False
        desired_vel_x = 0

        # Horizontal movement: A/D or Left/Right arrows
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            desired_vel_x = -PLAYER_SPEED
            moving = True
            self.last_dir = -1
        elif keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            desired_vel_x = PLAYER_SPEED
            moving = True
            self.last_dir = 1
        else:
            desired_vel_x = 0

        self.vel_x = float(desired_vel_x)

        # Jump: Space, W, or Up Arrow with Coyote time and Jump Buffering
        jump_requested = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
        now = pygame.time.get_ticks()

        if jump_requested:
            self._jump_buffer_timer = 0.14  # buffer for 140ms

        can_jump = (self.grounded or getattr(self, "_coyote_timer", 0.0) > 0) and (now - self._last_jump_time >= self._jump_cooldown_ms)
        if self._jump_buffer_timer > 0 and can_jump:
            self.vel_y = -JUMP_FORCE
            self.grounded = False
            self._coyote_timer = 0.0
            self._jump_buffer_timer = 0.0
            self._last_jump_time = now
            self.change_animation("jump")
            self._play_jumping_sound()
            self._spawn_jump_dust()

        # Sword draw/sheath transitions:
        #   - moving -> stopped: draw (unsheath)
        #   - stopped -> moving: sheathe
        if self.grounded and self.sword_anim_done:
            if (not moving) and self.moving_last_frame:
                self.change_animation("draw")
                self.sword_anim_done = False
            elif moving and (not self.moving_last_frame):
                self.change_animation("sheathe")
                self.sword_anim_done = False

        # Walking / Idle when grounded and sword animation finished
        if self.grounded and self.sword_anim_done and (self.current_animation != "jump"):
            if moving:
                target = "right" if self.last_dir >= 0 else "left"
                self.change_animation(target)
            else:
                self.change_animation("idle")

        self.moving_last_frame = moving

    def apply_gravity(self):
        self.vel_y += GRAVITY
        if self.vel_y > 20:
            self.vel_y = 20

    def move_and_collide(self, walls):
        # Horizontal movement
        self.rect.x += int(self.vel_x)
        for wall in walls:
            if self.rect.colliderect(wall):
                if self.vel_x > 0:
                    self.rect.right = wall.left
                elif self.vel_x < 0:
                    self.rect.left = wall.right
                self.vel_x = 0

        # Vertical movement
        self.rect.y += int(self.vel_y)
        self.grounded = False
        for wall in walls:
            if self.rect.colliderect(wall):
                if self.vel_y > 0:
                    self.rect.bottom = wall.top
                    self.vel_y = 0
                    self.grounded = True
                elif self.vel_y < 0:
                    self.rect.top = wall.bottom
                    self.vel_y = 0

        # small damping when grounded to prevent infinite slide
        if self.grounded and abs(self.vel_x) > 0:
            self.vel_x *= 0.85

    def handle_landing_on_platform(self, platform_rect):
        """
        Ensure landing only happens when player is moving downward into the top of the platform.
        Also reset animation/state properly and apply a small 'coyote time' forgiveness.
        """
        LAND_TOL = 6

        prev_vy = getattr(self, "_prev_vel_y", None)
        if prev_vy is None:
            prev_vy = self.vel_y

        if prev_vy >= 0 and (self.rect.bottom - platform_rect.top) <= LAND_TOL:
            self.rect.bottom = platform_rect.top
            self.vel_y = 0
            self.grounded = True

            if hasattr(self, "can_double_jump"):
                self.can_double_jump = True

            if hasattr(self, "anim"):
                try:
                    self.anim.set_state("idle")  
                except Exception:
                    if hasattr(self, "state"):
                        self.state = "idle"
                    if hasattr(self, "frame_index"):
                        self.frame_index = 0
            else:
                if hasattr(self, "state"):
                    self.state = "idle"
                if hasattr(self, "frame_index"):
                    self.frame_index = 0

            self._coyote_timer = getattr(self, "_coyote_timer", 0.0)
            self._coyote_timer = 0.12  
            return True

        return False

    # -------------------------------------------------
    # ANIMATION CONTROL
    # -------------------------------------------------
    def change_animation(self, name):
        frames = self.animations.get(name)
        if not frames:
            frames = self.animations.get("idle", [])
            name = "idle"
        if self.current_animation != name:
            self.current_animation = name
            self.frame_index = 0
            self.frame_timer = 0.0
            self.next_animation = None
            try:
                self._anim_started_at = pygame.time.get_ticks()
            except Exception:
                self._anim_started_at = 0
            if name in ("idle", "left", "right"):
                self.sword_anim_done = True

    def update(self, dt_ms: int = 0):
        """
        dt_ms: time since last frame in milliseconds (pass clock.tick() result)
        """
        frames = self.animations.get(self.current_animation, [])
        if not frames:
            self.image = self._make_placeholder_surface()
            return

        # --- prevent an enormous dt from breaking animation timing ---
        dt_anim = float(dt_ms)

        if dt_anim > 200:
            dt_anim = 200.0

        # ---- animation pacing (float math) ----
        speed_multiplier = 1.0
        fps = self.frame_speed
        if self.current_animation in ("left", "right"):
            fps *= 1.0
        elif self.current_animation == "jump":
            fps *= float(ANIM_MULTIPLIER_JUMP)
        elif self.current_animation in ("draw", "sheathe"):
            fps *= float(ANIM_MULTIPLIER_SWORD)

        # use float math to avoid integer rounding errors
        ms_per_frame = 1000.0 / (fps * speed_multiplier)

        self.frame_timer += dt_anim

        # avoid huge frame jumps on extreme lag spikes but allow many advances
        max_advances = int(ANIM_MAX_ADVANCES)
        advances = 0
        while self.frame_timer >= ms_per_frame and advances < max_advances:
            self.frame_timer -= ms_per_frame
            advances += 1
            # For draw/sheathe/jump, advance until last frame then mark done for sword animations
            if self.current_animation in ("draw", "sheathe", "jump"):
                if self.frame_index < len(frames) - 1:
                    self.frame_index += 1
                else:
                    # animation ended
                    if self.current_animation in ("draw", "sheathe"):
                        self.sword_anim_done = True
                    # for jump: hold last frame until landing
                    break
            else:
                # For walking animations, cycle if multiple frames, otherwise hold single frame
                if len(frames) == 1:
                    self.frame_index = 0
                else:
                    self.frame_index = (self.frame_index + 1) % len(frames)


        max_allowed_timer = ms_per_frame * max_advances
        if self.frame_timer > max_allowed_timer:
            self.frame_timer = self.frame_timer % ms_per_frame

        # ----------------------------
        # LANDING: ALWAYS transition off jump when grounded
        # ----------------------------
        if self.grounded and self.current_animation == "jump" and self.vel_y == 0:
            if abs(self.vel_x) > 0.1:
                target = "right" if self.last_dir >= 0 else "left"
                self.change_animation(target)
            else:
                self.change_animation("idle")
        # ----------------------------

        try:
            now = pygame.time.get_ticks()
            anim_elapsed = now - int(self._anim_started_at or 0)
            if self.current_animation == "jump" and not self.grounded:
                expected = len(frames) * ms_per_frame
                if expected > 0 and anim_elapsed > expected * 4:
                    self.frame_index = min(self.frame_index, len(frames) - 1)
                    self.frame_timer = 0.0
                    self._anim_started_at = now
        except Exception:
            pass

        self.frame_index = max(0, min(self.frame_index, len(frames) - 1))
        self.image = frames[self.frame_index]

        dt_sec = dt_anim / 1000.0
        if not self.grounded:
            self._coyote_timer = max(0.0, getattr(self, "_coyote_timer", 0.0) - dt_sec)
        else:
            self._coyote_timer = 0.12

        if getattr(self, "_jump_buffer_timer", 0.0) > 0:
            self._jump_buffer_timer = max(0.0, self._jump_buffer_timer - dt_sec)

        # Update dust particles
        for p in self.particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["life"] -= p["decay"] * dt_sec
        self.particles = [p for p in self.particles if p["life"] > 0]

        self._prev_vel_y = self.vel_y

        from .settings import SCREEN_WIDTH
        if self.rect.left < 0:
            self.rect.left = 0
        if self.rect.right > SCREEN_WIDTH:
            self.rect.right = SCREEN_WIDTH

    def _spawn_jump_dust(self):
        import random
        for _ in range(6):
            self.particles.append({
                "x": float(self.rect.centerx + random.uniform(-10, 10)),
                "y": float(self.rect.bottom - 2),
                "vx": random.uniform(-1.5, 1.5),
                "vy": random.uniform(-1.0, -0.2),
                "life": 1.0,
                "decay": random.uniform(2.5, 4.0),
                "radius": random.uniform(2.0, 3.5),
                "color": (210, 200, 190)
            })

    # -------------------------------------------------
    # DRAW
    # -------------------------------------------------
    def draw(self, surface, offset=(0, 0)):
        if not (isinstance(offset, (tuple, list)) and len(offset) >= 2):
            offset = (0, 0)
        ox, oy = int(offset[0]), int(offset[1])

        # Draw particles behind player
        for p in self.particles:
            alpha = int(255 * max(0.0, min(1.0, p["life"])))
            px = int(p["x"] - ox)
            py = int(p["y"] - oy)
            rad = max(1, int(p["radius"] * p["life"]))
            dust_surf = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(dust_surf, (*p["color"], alpha), (rad + 1, rad + 1), rad)
            surface.blit(dust_surf, (px - rad - 1, py - rad - 1))

        draw_pos = (self.rect.x - ox, self.rect.y - oy)
        surface.blit(self.image, draw_pos)

    def _play_jumping_sound(self):
        try:
            from .settings import play_sfx
            play_sfx("Jumping.mp3", 0.9)
        except Exception:
            pass

    def take_damage(self, amount):
        """
        Apply damage to the player. Keeps hp >= 0.
        Combat and other systems call this.
        """
        try:
            self.hp = max(0, int(self.hp) - int(amount))
        except Exception:
            self.hp = 0

    def heal(self, amount):
        try:
            self.hp = min(self.max_hp, int(self.hp) + int(amount))
        except Exception:
            self.hp = self.max_hp
