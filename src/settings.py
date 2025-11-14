import pygame
import os

# --- Universal path fixer ---
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def resource_path(relative_path: str) -> str:
    """Build an absolute path relative to the project root."""
    return os.path.join(PROJECT_ROOT, relative_path)

# --- Correct asset path ---
_candidate1 = os.path.join(PROJECT_ROOT, "Assets")
_candidate2 = os.path.join(PROJECT_ROOT, "assets")
if os.path.exists(_candidate1):
    ASSETS_PATH = _candidate1
else:
    ASSETS_PATH = _candidate2

# --- Screen setup ---
SCREEN_WIDTH, SCREEN_HEIGHT = 1280, 720

# --- Asset references ---
BACKGROUND_IMAGE = resource_path("assets/Menu Background.jpg")
PLAYER_SPRITESHEET = resource_path("assets/iono_spritesheet.png")

# --- Physics settings ---
PLAYER_SPEED = 6.5     
JUMP_FORCE = 12.5      
GRAVITY = 0.7      
FPS = 60

# --- Animation tuning ---
ANIM_BASE_FPS = 10.0
ANIM_MULTIPLIER_JUMP = 0.95
ANIM_MULTIPLIER_SWORD = 1.5
ANIM_MAX_ADVANCES = 12
JUMP_COOLDOWN_MS = 180

# --- Display / visuals ---
ROOM_COLOR_DEFAULT = (30, 30, 30)
PLAYER_SIZE = 32

# --- Tiles & viewport ---
TILE = 32
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

# --- Arena generation tunables ---
ARENA_WIDTH_TILES = 64
ARENA_HEIGHT_TILES = 24
ARENA_SEGMENT_WIDTH = 8
ARENA_MIN_PLATFORM_LEN = 3
ARENA_MAX_PLATFORM_LEN = 12
ARENA_MAX_HORIZ_GAP = 5
ARENA_MAX_VERTICAL_RISE = 2
ARENA_GROUND_ROW_OFFSET = 2
ARENA_WAVES_TO_OPEN_DOOR = 4
ARENA_ENEMIES_BASE_PER_WAVE = 3

# --- Optional / tuning helpers ---
ARENA_RANDOM_SEED = None
ARENA_PREGENERATE_VARIANTS = 8

# --- Audio / UI tunables ---
MUSIC_VOLUME = 0.8
SFX_VOLUME = 0.9
MUSIC_MUTED = False

# --- Display ---
BRIGHTNESS = 1.0  # 0.0 (dark) .. 1.0 (normal)

# --- Floor settings ---
FLOOR_H = 64

FONT_PATH = os.path.join(ASSETS_PATH, "Font", "font.ttf")
