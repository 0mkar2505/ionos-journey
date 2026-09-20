import pygame
import os
from .settings import ASSETS_PATH, SCREEN_WIDTH, SCREEN_HEIGHT, FONT_PATH

def show_ending_cutscene(screen, clock, font):
    """
    Ending cutscene: white screen, NPC Ending and Iono Combat facing each other,
    NPC dialogs, play end credits music.
    """
    # Fill screen with white (Holy Looking Background :sob:)
    screen.fill((255, 255, 255))

    # Start music
    music_path = os.path.join(ASSETS_PATH, "Music", "We_re Finally Landing (End Credits).mp3")
    if os.path.exists(music_path):
        pygame.mixer.music.load(music_path)
        pygame.mixer.music.play(loops=0)

    # Load sprites
    npc_path = os.path.join(ASSETS_PATH, "Character sprites", "NPC", "NPC[Ending].png")
    iono_path = os.path.join(ASSETS_PATH, "Character sprites", "Iono [C]", "Iono[Combat].png")

    npc_img = None
    iono_img = None
    try:
        if os.path.exists(npc_path):
            npc_img = pygame.image.load(npc_path).convert_alpha()
        if os.path.exists(iono_path):
            iono_img = pygame.image.load(iono_path).convert_alpha()
    except Exception:
        pass

    # Scaling
    if npc_img:
        npc_img = pygame.transform.scale(npc_img, (npc_img.get_width() * 0.2, npc_img.get_height() * 0.2))
    if iono_img:
        iono_img = pygame.transform.scale(iono_img, (iono_img.get_width() * 0.2, iono_img.get_height() * 0.2))


    iono_x = SCREEN_WIDTH // 4 - 20
    npc_x = 3 * SCREEN_WIDTH // 4 + 20
    y = SCREEN_HEIGHT // 2

    # Dialogs
    dialogs = [
        "Ah, Traveller...",
        "It seems you have vanquished all the sins..",
        "What can i say...",
        "Stand Proud, You are strong...",
        "You have done well to come this far.",
        "Farewell, traveller...",
        "It's Time for you to wake up now.",
        "WAKE UP"
    ]

    try:
        dialog_font = pygame.font.Font(FONT_PATH, 20)
    except Exception:
        dialog_font = pygame.font.SysFont(None, 20)

    for dialog in dialogs:
        screen.fill((255, 255, 255))
        if npc_img:
            screen.blit(npc_img, (npc_x - npc_img.get_width() // 2, y - npc_img.get_height() // 2))
        if iono_img:
            screen.blit(iono_img, (iono_x - iono_img.get_width() // 2, y - iono_img.get_height() // 2))

        text_surf = dialog_font.render(dialog, True, (0, 0, 0))
        box_w = text_surf.get_width() + 40
        box_h = text_surf.get_height() + 20
        box_x = (SCREEN_WIDTH - box_w) // 2
        box_y = SCREEN_HEIGHT - box_h - 50
        pygame.draw.rect(screen, (200, 200, 200), (box_x, box_y, box_w, box_h))
        pygame.draw.rect(screen, (0, 0, 0), (box_x, box_y, box_w, box_h), 2)
        screen.blit(text_surf, (box_x + 20, box_y + 10))

        pygame.display.flip()

        start = pygame.time.get_ticks()
        advance = False
        while pygame.time.get_ticks() - start < 5000 and not advance:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit()
                    raise SystemExit
                if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_e, pygame.K_SPACE, pygame.K_RETURN):
                    advance = True
                    break
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    advance = True
                    break
            clock.tick(60)
            screen.fill((255, 255, 255))
            if npc_img:
                screen.blit(npc_img, (npc_x - npc_img.get_width() // 2, y - npc_img.get_height() // 2))
            if iono_img:
                screen.blit(iono_img, (iono_x - iono_img.get_width() // 2, y - iono_img.get_height() // 2))
            time_left = 5000 - (pygame.time.get_ticks() - start)
            box_alpha = 255 if time_left > 1000 else max(0, int((time_left / 1000) * 255))
            box_surf = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            box_surf.fill((200, 200, 200, box_alpha))
            pygame.draw.rect(box_surf, (0, 0, 0, box_alpha), box_surf.get_rect(), 2)
            text_copy = text_surf.copy()
            text_copy.set_alpha(box_alpha)
            box_surf.blit(text_copy, (20, 10))
            screen.blit(box_surf, (box_x, box_y))
            pygame.display.flip()
        else:
            pass

    # After dialogs, fade out sprites
    fade_steps = 60  
    for step in range(fade_steps + 1):
        alpha = int(255 * (1.0 - step / fade_steps))
        screen.fill((255, 255, 255))
        if npc_img:
            npc_copy = npc_img.copy()
            npc_copy.set_alpha(alpha)
            screen.blit(npc_copy, (npc_x - npc_img.get_width() // 2, y - npc_img.get_height() // 2))
        if iono_img:
            iono_copy = iono_img.copy()
            iono_copy.set_alpha(alpha)
            screen.blit(iono_copy, (iono_x - iono_img.get_width() // 2, y - iono_img.get_height() // 2))
        pygame.display.flip()
        clock.tick(60)

    # Fill screen with black
    screen.fill((0, 0, 0))
    pygame.display.flip()

    # Fade in "As you wake up.."
    try:
        text_font = pygame.font.Font(FONT_PATH, 36)
    except Exception:
        text_font = pygame.font.SysFont(None, 36)
    text1 = text_font.render("As you wake up..", True, (255, 255, 255))
    text_x = (SCREEN_WIDTH - text1.get_width()) // 2
    text_y = (SCREEN_HEIGHT - text1.get_height()) // 2
    for alpha in range(0, 256, 5):
        screen.fill((0, 0, 0))
        text1_copy = text1.copy()
        text1_copy.set_alpha(alpha)
        screen.blit(text1_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)
    # Hold for 5 seconds
    pygame.time.delay(5000)
    # Fade out
    for alpha in range(255, -1, -5):
        screen.fill((0, 0, 0))
        text1_copy = text1.copy()
        text1_copy.set_alpha(alpha)
        screen.blit(text1_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)

    # Fade in "You realize it was all but a dream."
    text2 = text_font.render("You realize it was all but a dream.", True, (255, 255, 255))
    text_x = (SCREEN_WIDTH - text2.get_width()) // 2
    text_y = (SCREEN_HEIGHT - text2.get_height()) // 2
    for alpha in range(0, 256, 5):
        screen.fill((0, 0, 0))
        text2_copy = text2.copy()
        text2_copy.set_alpha(alpha)
        screen.blit(text2_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)
    # Hold for 5 seconds
    pygame.time.delay(5000)
    # Fade out
    for alpha in range(255, -1, -5):
        screen.fill((0, 0, 0))
        text2_copy = text2.copy()
        text2_copy.set_alpha(alpha)
        screen.blit(text2_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)

    # Fade in text3
    text3 = text_font.render("Game made by Ozu :3", True, (255, 255, 255)) #Yessirrr Ozu trademark wherever i go :DDDDD
    text_x = (SCREEN_WIDTH - text3.get_width()) // 2
    text_y = (SCREEN_HEIGHT - text3.get_height()) // 2
    for alpha in range(0, 256, 5):
        screen.fill((0, 0, 0))
        text3_copy = text3.copy()
        text3_copy.set_alpha(alpha)
        screen.blit(text3_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)
    # Hold for 7 seconds
    pygame.time.delay(7000)
    # Fade out
    for alpha in range(255, -1, -5):
        screen.fill((0, 0, 0))
        text3_copy = text3.copy()
        text3_copy.set_alpha(alpha)
        screen.blit(text3_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)

    # Fade in text4
    text4 = text_font.render("I like this song so let it play out", True, (255, 255, 255)) #Yea please let it play out.
    text_x = (SCREEN_WIDTH - text4.get_width()) // 2
    text_y = (SCREEN_HEIGHT - text4.get_height()) // 2
    for alpha in range(0, 256, 5):
        screen.fill((0, 0, 0))
        text4_copy = text4.copy()
        text4_copy.set_alpha(alpha)
        screen.blit(text4_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)
    # Hold for 7 seconds
    pygame.time.delay(7000)
    # Fade out
    for alpha in range(255, -1, -5):
        screen.fill((0, 0, 0))
        text4_copy = text4.copy()
        text4_copy.set_alpha(alpha)
        screen.blit(text4_copy, (text_x, text_y))
        pygame.display.flip()
        clock.tick(60)

    # Delay to match song timing (This looks so fluid i love it. Took me wayy to long to time it :sob:)
    pygame.time.delay(2000)

    # Show "THE END"
    try:
        end_font = pygame.font.Font(FONT_PATH, 48)
    except Exception:
        end_font = pygame.font.SysFont(None, 48)
    end_text = end_font.render("THE END", True, (255, 255, 255))
    text_x = (SCREEN_WIDTH - end_text.get_width()) // 2
    text_y = (SCREEN_HEIGHT - end_text.get_height()) // 2
    screen.fill((0, 0, 0))
    screen.blit(end_text, (text_x, text_y))
    pygame.display.flip()

    # Wait until music finishes or quit (Maybe i could add a button to just skip the music but nah yall listen to it all)
    while pygame.mixer.music.get_busy():
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit
        clock.tick(60)

