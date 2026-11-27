import pygame

def game_font(size):
    return pygame.font.Font(pygame.font.get_default_font(), size)


def draw_text(screen, font, text, position, *, center=False, max_width=None, color=(246, 233, 216)):
    image = font.render(text, True, color)
    if max_width is not None and image.get_width() > max_width:
        height = max(1, round(image.get_height() * max_width / image.get_width()))
        image = pygame.transform.smoothscale(image.convert_alpha(), (max_width, height))
    rect = image.get_rect(midtop=position) if center else image.get_rect(topleft=position)
    screen.blit(image, rect)


class Menu:
    def __init__(self, background):
        self.background = background
        self.panel = pygame.Surface((760, 540), pygame.SRCALPHA)
        self.panel.fill((25, 18, 15, 235))
        self.title = game_font(96)
        self.body = game_font(38)
        self.small = game_font(32)

    def draw(self, screen, nickname):
        screen.blit(self.background, (0, 0))
        screen.blit(self.panel, (78, 76))
        draw_text(screen, self.title, "Последний костёр", (120, 121), max_width=676)
        draw_text(screen, self.body, "Поддерживай огонь, пока есть дрова.", (120, 238))
        draw_text(screen, self.small, "Стрелки / WASD: идти    Пробел: взять или подбросить", (120, 309))
        draw_text(screen, self.small, "P: пауза    R: начать заново    Esc: в меню", (120, 354))
        draw_text(screen, self.small, "Имя игрока", (120, 429))
        pygame.draw.rect(screen, (58, 41, 33), (120, 466, 510, 45), border_radius=6)
        draw_text(screen, self.body, nickname or "Лесоруб", (134, 472), max_width=482)
        draw_text(screen, self.body, "Enter — начать игру", (120, 545), color=(255, 183, 108))
