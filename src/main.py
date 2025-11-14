import pygame, sys
from .menu import main_menu
from .settings import FONT_PATH

# Initialize pygame before importing modules that create fonts/surfaces blah blah
pygame.init()
try:
    pygame.mixer.init()
except Exception:
    pass

SCREEN = pygame.display.set_mode((1280, 720))
pygame.display.set_caption("Iono's Journey")

while True:
    main_menu(SCREEN)

