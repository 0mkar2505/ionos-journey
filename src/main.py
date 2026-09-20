import sys
import os
import pygame

# Support running directly via `python src/main.py`
if __package__ is None or __package__ == "":
    parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent not in sys.path:
        sys.path.insert(0, parent)
    from src.menu import main_menu
    from src.settings import FONT_PATH
else:
    from .menu import main_menu
    from .settings import FONT_PATH

def start_game():
    pygame.init()
    try:
        pygame.mixer.init()
    except Exception:
        pass

    screen = pygame.display.set_mode((1280, 720))
    pygame.display.set_caption("Iono's Journey")

    while True:
        if not pygame.get_init():
            break
        try:
            main_menu(screen)
        except SystemExit:
            break
        except Exception:
            if not pygame.get_init():
                break
            raise

if __name__ == "__main__":
    start_game()

