import pygame
import time

from .settings import SCREEN_WIDTH, SCREEN_HEIGHT, resource_path
from .pygame_functions import Button
from . import settings

class Slider:
    """Horizontal slider widget. value range 0.0..1.0"""
    def __init__(self, x, y, width, height=16, initial=0.5, handle_radius=10, label=""):
        self.rect = pygame.Rect(x, y, width, height)
        self.handle_radius = handle_radius
        self.value = max(0.0, min(1.0, float(initial)))
        self.dragging = False
        self.label = label

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._handle_rect().collidepoint(event.pos) or self.rect.collidepoint(event.pos):
                self.dragging = True
                self._set_value_from_pos(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
                self.dragging = False
                return True
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._set_value_from_pos(event.pos[0])
            return True
        return False

    def _set_value_from_pos(self, mx):
        left = self.rect.left
        right = self.rect.right
        if mx <= left:
            self.value = 0.0
        elif mx >= right:
            self.value = 1.0
        else:
            self.value = (mx - left) / float(self.rect.width)

    def _handle_rect(self):
        cx = int(self.rect.left + self.value * self.rect.width)
        cy = self.rect.centery
        r = self.handle_radius
        return pygame.Rect(cx - r, cy - r, r * 2, r * 2)

    def draw(self, surface, font=None, value_fmt="{:.0%}"):
        pygame.draw.rect(surface, (90, 90, 90), self.rect)
        inner = self.rect.inflate(-2, -6)
        pygame.draw.rect(surface, (140, 140, 140), inner)

        filled_w = int(self.rect.width * self.value)
        if filled_w > 0:
            filled_rect = pygame.Rect(self.rect.left, self.rect.top, filled_w, self.rect.height)
            pygame.draw.rect(surface, (70, 160, 255), filled_rect)

        hr = self.handle_radius
        cx = int(self.rect.left + self.value * self.rect.width)
        cy = self.rect.centery
        pygame.draw.circle(surface, (240, 240, 240), (cx, cy), hr)
        pygame.draw.circle(surface, (40, 40, 40), (cx, cy), hr, 2)

        if font and self.label:
            label_surf = font.render(self.label, True, (240, 240, 240))
            surface.blit(label_surf, (self.rect.left, self.rect.top - 28))
        if font:
            val_surf = font.render(value_fmt.format(self.value), True, (200, 200, 200))
            surface.blit(val_surf, (self.rect.right + 12, self.rect.top - 6))


class Toggle:
    """Simple on/off toggle button."""
    def __init__(self, x, y, w=40, h=24, initial=False, label=""):
        self.rect = pygame.Rect(x, y, w, h)
        self.on = bool(initial)
        self.label = label

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.on = not self.on
                return True
        return False

    def draw(self, surface, font=None):
        pygame.draw.rect(surface, (80, 80, 80), self.rect, border_radius=6)
        inner = self.rect.inflate(-4, -4)
        if self.on:
            pygame.draw.rect(surface, (70, 160, 255), inner, border_radius=6)
            knob_x = inner.right - inner.height // 2
        else:
            pygame.draw.rect(surface, (40, 40, 40), inner, border_radius=6)
            knob_x = inner.left + inner.height // 2
        pygame.draw.circle(surface, (240, 240, 240), (knob_x, inner.centery), inner.height // 2)
        if font and self.label:
            label_surf = font.render(self.label, True, (240, 240, 240))
            surface.blit(label_surf, (self.rect.right + 12, self.rect.top))

# ----------------------------
# Utility
# ----------------------------
def scale_to_width(image, target_width):
    """Scale image proportionally to the target width."""
    w, h = image.get_size()
    scale = target_width / w
    return pygame.transform.scale(image, (target_width, int(h * scale)))


# ----------------------------
# Loading Screen
# ----------------------------
def show_loading(screen):
    try:
        font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 48)
    except Exception:
        font = pygame.font.SysFont(None, 48)

    text = font.render("Loading...", True, (255, 255, 255))
    screen.fill((0, 0, 0))
    screen.blit(
        text,
        (
            SCREEN_WIDTH // 2 - text.get_width() // 2,
            SCREEN_HEIGHT // 2 - text.get_height() // 2,
        ),
    )
    pygame.display.flip()
    pygame.time.delay(1500)



# ----------------------------
# Options Screen
# ----------------------------
def show_options(screen):
    """
    Options screen with:
      - Music Volume slider
      - SFX Volume slider
      - Brightness slider
      - Mute Music toggle (mutes music only; SFX unaffected)
      - Reset Defaults and Back buttons centered at bottom
    """
    clock = pygame.time.Clock()

    try:
        title_font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 48)
        label_font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 22)
    except Exception:
        title_font = pygame.font.SysFont(None, 48)
        label_font = pygame.font.SysFont(None, 22)

    title_surf = title_font.render("Options", True, (255, 255, 255))

    margin_x = 80
    start_y = 140
    gap_y = 100
    slider_w = 420
    slider_h = 18

    # Create widgets (use existing settings or defaults)
    music_slider = Slider(
        margin_x,
        start_y,
        slider_w,
        height=slider_h,
        initial=getattr(settings, "MUSIC_VOLUME", 0.8),
        label="Music Volume",
    )
    sfx_slider = Slider(
        margin_x,
        start_y + gap_y,
        slider_w,
        height=slider_h,
        initial=getattr(settings, "SFX_VOLUME", 0.9),
        label="SFX Volume",
    )
    brightness_slider = Slider(
        margin_x,
        start_y + gap_y * 2,
        slider_w,
        height=slider_h,
        initial=getattr(settings, "BRIGHTNESS", 1.0),
        label="Brightness",
    )

    mute_toggle = Toggle(
        margin_x,
        start_y + gap_y * 3 + 6,
        w=56,
        h=28,
        initial=getattr(settings, "MUSIC_MUTED", False),
        label="Mute Music",
    )


    try:
        small_font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 18)
        btn_font_small = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 20)
    except Exception:
        small_font = pygame.font.SysFont(None, 18)
        btn_font_small = pygame.font.SysFont(None, 20)

    btn_w, btn_h = 160, 44
    btn_gap = 40

    running = True
    while running:
        dt = clock.tick(60)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit

            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
                try:
                    from .SaveRoom import save_options
                    save_options({
                        "music_volume": settings.MUSIC_VOLUME,
                        "sfx_volume": settings.SFX_VOLUME,
                        "brightness": settings.BRIGHTNESS,
                        "music_muted": settings.MUSIC_MUTED
                    })
                except Exception:
                    pass

            if music_slider.handle_event(event):
                settings.MUSIC_VOLUME = music_slider.value
                if not getattr(settings, "MUSIC_MUTED", False):
                    try:
                        pygame.mixer.music.set_volume(settings.MUSIC_VOLUME)
                    except Exception:
                        pass

            if sfx_slider.handle_event(event):
                settings.SFX_VOLUME = sfx_slider.value

            if brightness_slider.handle_event(event):
                settings.BRIGHTNESS = brightness_slider.value

            if mute_toggle.handle_event(event):
                settings.MUSIC_MUTED = mute_toggle.on
                try:
                    if settings.MUSIC_MUTED:
                        pygame.mixer.music.set_volume(0.0)
                    else:
                        pygame.mixer.music.set_volume(settings.MUSIC_VOLUME)
                except Exception:
                    pass

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                total_w = btn_w * 2 + btn_gap
                start_x = (SCREEN_WIDTH - total_w) // 2
                reset_rect = pygame.Rect(start_x, SCREEN_HEIGHT - 80, btn_w, btn_h)
                back_rect = pygame.Rect(start_x + btn_w + btn_gap, SCREEN_HEIGHT - 80, btn_w, btn_h)

                if back_rect.collidepoint((mx, my)):
                    running = False
                    try:
                        from .SaveRoom import save_options
                        save_options({
                            "music_volume": settings.MUSIC_VOLUME,
                            "sfx_volume": settings.SFX_VOLUME,
                            "brightness": settings.BRIGHTNESS,
                            "music_muted": settings.MUSIC_MUTED
                        })
                    except Exception:
                        pass
                elif reset_rect.collidepoint((mx, my)):
                    # reset to defaults
                    settings.MUSIC_VOLUME = 0.8
                    settings.SFX_VOLUME = 0.9
                    settings.BRIGHTNESS = 1.0
                    settings.MUSIC_MUTED = False
                    # update widgets
                    music_slider.value = settings.MUSIC_VOLUME
                    sfx_slider.value = settings.SFX_VOLUME
                    brightness_slider.value = settings.BRIGHTNESS
                    mute_toggle.on = settings.MUSIC_MUTED
                    # apply music volume
                    try:
                        pygame.mixer.music.set_volume(settings.MUSIC_VOLUME)
                    except Exception:
                        pass
                    try:
                        from .SaveRoom import save_options
                        save_options({
                            "music_volume": settings.MUSIC_VOLUME,
                            "sfx_volume": settings.SFX_VOLUME,
                            "brightness": settings.BRIGHTNESS,
                            "music_muted": settings.MUSIC_MUTED
                        })
                    except Exception:
                        pass

        screen.fill((20, 20, 20))

        if getattr(settings, "BRIGHTNESS", 1.0) < 1.0:
            alpha = int((1.0 - settings.BRIGHTNESS) * 200)
            overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, alpha))
            screen.blit(overlay, (0, 0))

        screen.blit(title_surf, (SCREEN_WIDTH // 2 - title_surf.get_width() // 2, 40))

        music_slider.draw(screen, font=label_font)
        sfx_slider.draw(screen, font=label_font)
        brightness_slider.draw(screen, font=label_font)
        mute_toggle.draw(screen, font=label_font)

        note_text = "Mute music silences only background music; SFX remain at SFX Volume."
        max_width = SCREEN_WIDTH - (margin_x * 2)
        words = note_text.split()
        lines = []
        cur = ""
        for w in words:
            test = (cur + " " + w).strip()
            if small_font.size(test)[0] <= max_width:
                cur = test
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        for i, line in enumerate(lines):
            note_surf = small_font.render(line, True, (180, 180, 180))
            screen.blit(note_surf, (margin_x, start_y + gap_y * 3 + 48 + i * (small_font.get_height() + 2)))

        total_w = btn_w * 2 + btn_gap
        start_x = (SCREEN_WIDTH - total_w) // 2
        reset_rect = pygame.Rect(start_x, SCREEN_HEIGHT - 80, btn_w, btn_h)
        back_rect = pygame.Rect(start_x + btn_w + btn_gap, SCREEN_HEIGHT - 80, btn_w, btn_h)

        pygame.draw.rect(screen, (70, 70, 70), reset_rect, border_radius=6)
        pygame.draw.rect(screen, (70, 70, 70), back_rect, border_radius=6)

        reset_label = btn_font_small.render("Reset", True, (240, 240, 240))
        back_label = btn_font_small.render("Back", True, (240, 240, 240))

        screen.blit(
            reset_label,
            (
                reset_rect.centerx - reset_label.get_width() // 2,
                reset_rect.centery - reset_label.get_height() // 2,
            ),
        )
        screen.blit(
            back_label,
            (
                back_rect.centerx - back_label.get_width() // 2,
                back_rect.centery - back_label.get_height() // 2,
            ),
        )

        pygame.display.flip()


# ----------------------------
# Controls Screen
# ----------------------------
def show_controls(screen):
    running = True
    try:
        font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 35)
    except Exception:
        font = pygame.font.SysFont(None, 35)

    controls = [
        "Controls",
        "",
        "W:        Up",
        "A:        Left",
        "S:        Down",
        "D:        Right",
        "Space:   Jump",
        "E:      Interact",
        "ESC:     Pause/Menu",
    ]
    texts = [font.render(line, True, (255, 255, 255)) for line in controls]

    while running:
        screen.fill((0, 0, 0))
        for i, text in enumerate(texts):
            screen.blit(text, (80, 80 + i * 60))

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        pygame.display.flip()


# ----------------------------
# Main Menu
# ----------------------------

def main_menu(screen):
    from .game import play
    MENU_MUSIC = "Assets/Music/Native (Main menu theme).mp3"
    # Start or restart music
    try:
        pygame.mixer.music.stop()
        pygame.mixer.music.load(resource_path(MENU_MUSIC))
        pygame.mixer.music.play(-1)
    except Exception:
        pass

    clock = pygame.time.Clock()
    background = pygame.image.load(resource_path("Assets/Menu background/Menu Background.jpg"))
    background = pygame.transform.scale(background, (SCREEN_WIDTH, SCREEN_HEIGHT))

    try:
        iono_font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 100)
    except Exception:
        iono_font = pygame.font.SysFont(None, 100)
    try:
        journey_font = pygame.font.Font(resource_path("Assets/Font/font.ttf"), 60)
    except Exception:
        journey_font = pygame.font.SysFont(None, 60)

    title_color = (220, 20, 20)
    iono_surface = iono_font.render("Iono's", True, title_color)
    journey_surface = journey_font.render("Journey", True, title_color)

    BUTTON_WIDTH = 200
    play_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Play Button.png")), BUTTON_WIDTH
    )
    play_hover_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Play col_Button.png")), BUTTON_WIDTH
    )

    options_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Options Button.png")), BUTTON_WIDTH
    )
    options_hover_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Options  col_Button.png")), BUTTON_WIDTH
    )

    controls_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Controls Button.png")), BUTTON_WIDTH
    )
    controls_hover_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Controls  col_Button.png")), BUTTON_WIDTH
    )

    exit_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Exit Button.png")), BUTTON_WIDTH
    )
    exit_hover_img = scale_to_width(
        pygame.image.load(resource_path("Assets/Menu Buttons/Exit  col_Button.png")), BUTTON_WIDTH
    )

    play_height = play_img.get_height()
    options_height = options_img.get_height()
    controls_height = controls_img.get_height()
    exit_height = exit_img.get_height()
    spacing = 20
    left_margin = 80
    iono_y = 40
    journey_y = iono_y + iono_surface.get_height() + 5
    buttons_start_y = journey_y + journey_surface.get_height() + 30

    play_button = Button(
        left_margin + BUTTON_WIDTH // 2,
        buttons_start_y + play_height // 2,
        play_img,
        play_hover_img,
    )
    options_button = Button(
        left_margin + BUTTON_WIDTH // 2,
        buttons_start_y + play_height + spacing + options_height // 2,
        options_img,
        options_hover_img,
    )
    controls_button = Button(
        left_margin + BUTTON_WIDTH // 2,
        buttons_start_y
        + play_height
        + spacing
        + options_height
        + spacing
        + controls_height // 2,
        controls_img,
        controls_hover_img,
    )
    exit_button = Button(
        left_margin + BUTTON_WIDTH // 2,
        buttons_start_y
        + play_height
        + spacing
        + options_height
        + spacing
        + controls_height
        + spacing
        + exit_height // 2,
        exit_img,
        exit_hover_img,
    )

    buttons = [play_button, options_button, controls_button, exit_button]

    running = True
    while running:
        if not pygame.mixer.music.get_busy():
            try:
                pygame.mixer.music.load(resource_path(MENU_MUSIC))
                pygame.mixer.music.play(-1)
            except Exception:
                pass

        screen.blit(background, (0, 0))
        screen.blit(iono_surface, (left_margin, iono_y))
        screen.blit(journey_surface, (left_margin, journey_y))

        mouse_pos = pygame.mouse.get_pos()
        mouse_pressed = pygame.mouse.get_pressed()

        for button in buttons:
            button.update(mouse_pos)
            button.draw(screen)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                pygame.quit()
                return
        if play_button.is_clicked(mouse_pos, mouse_pressed):
            pygame.mixer.music.fadeout(1500)
            show_loading(screen)
            play()

        elif options_button.is_clicked(mouse_pos, mouse_pressed):
            show_options(screen)

        elif controls_button.is_clicked(mouse_pos, mouse_pressed):
            show_controls(screen)

        elif exit_button.is_clicked(mouse_pos, mouse_pressed):
            try:
                pygame.mixer.music.fadeout(1500)
            except Exception:
                pass
            pygame.time.delay(1500)
            pygame.quit()
            import sys

            sys.exit()

        pygame.display.flip()
        clock.tick(60)
