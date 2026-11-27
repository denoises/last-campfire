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
    def __init__(self):
        self.background = load_image("image/axeman.png", WORLD_SIZE, alpha=False)
        self.panel = pygame.Surface((1120, 220), pygame.SRCALPHA)
        pygame.draw.rect(self.panel, (19, 15, 13, 236), self.panel.get_rect(), border_radius=12)
        self.title = game_font(74)
        self.body = game_font(34)
        self.small = game_font(29)

    def draw(self, screen, nickname):
        screen.blit(self.background, (0, 0))
        screen.blit(self.panel, (400, 50))
        draw_text(screen, self.title, "Последний костёр", (960, 64), center=True, max_width=1040)
        draw_text(screen, self.body, "Поддерживай огонь, пока есть дрова.", (960, 166), center=True)
        draw_text(screen, self.small, "Стрелки / WASD: идти    Пробел: взять или подбросить", (960, 217), center=True)

        screen.blit(self.panel, (400, 805))
        draw_text(screen, self.small, "Имя игрока", (960, 818), center=True)
        pygame.draw.rect(screen, (58, 41, 33), (625, 864, 670, 54), border_radius=6)
        draw_text(screen, self.body, nickname or "Лесоруб", (960, 865), center=True, max_width=628)
        draw_text(screen, self.body, "Enter — начать игру", (960, 925), center=True, color=(255, 183, 108))
        draw_text(screen, self.small, "P: пауза    R: начать заново    Esc: в меню", (960, 975), center=True)
