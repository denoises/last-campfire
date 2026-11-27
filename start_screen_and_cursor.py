import pygame

from load_image import ROOT, WORLD_SIZE, load_image


def game_font(size):
    return pygame.font.Font(ROOT / "other/fonts/CampfireSerif.ttf", size)


def draw_text(screen, font, text, position, *, center=False, max_width=None, color=(246, 233, 216)):
    image = font.render(text, True, color)
    if max_width is not None and image.get_width() > max_width:
        height = max(1, round(image.get_height() * max_width / image.get_width()))
        image = pygame.transform.smoothscale(image.convert_alpha(), (max_width, height))
    rect = image.get_rect(midtop=position) if center else image.get_rect(topleft=position)
    screen.blit(image, rect)


class Menu:
    START = pygame.Rect(720, 918, 480, 76)

    def __init__(self):
        original = load_image("image/axeman.png", alpha=False)
        artwork = original.subsurface((28, 4, 896, 504))
        self.background = pygame.transform.smoothscale(artwork, WORLD_SIZE)
        self.body = game_font(37)
        self.button = game_font(44)

    def draw(self, screen, nickname):
        screen.blit(self.background, (0, 0))
        pygame.draw.rect(screen, (29, 22, 19), (625, 826, 670, 70), border_radius=10)
        draw_text(screen, self.body, nickname or "Ник", (960, 833), center=True, max_width=620)
        pygame.draw.rect(screen, (54, 34, 25), self.START, border_radius=10)
        pygame.draw.rect(screen, (255, 183, 108), self.START, width=2, border_radius=10)
        draw_text(screen, self.button, "Старт", (960, 925), center=True, color=(255, 183, 108))
