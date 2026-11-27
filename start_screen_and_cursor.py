import pygame

def draw_text(screen, font, text, position, *, center=False, color=(246, 233, 216)):
    image = font.render(text, True, color)
    rect = image.get_rect(midtop=position) if center else image.get_rect(topleft=position)
    screen.blit(image, rect)


class Menu:
    def __init__(self, background):
        self.background = background
        self.panel = pygame.Surface((760, 540), pygame.SRCALPHA)
        self.panel.fill((25, 18, 15, 235))
        self.title = pygame.font.Font(None, 96)
        self.body = pygame.font.Font(None, 38)
        self.small = pygame.font.Font(None, 32)

    def draw(self, screen, nickname):
        screen.blit(self.background, (0, 0))
        screen.blit(self.panel, (78, 76))
        draw_text(screen, self.title, "Последний костёр", (120, 121))
        draw_text(screen, self.body, "Поддерживай огонь, пока есть дрова.", (120, 238))
        draw_text(screen, self.small, "Стрелки / WASD: идти    Пробел: взять или подбросить", (120, 309))
        draw_text(screen, self.small, "P: пауза    R: начать заново    Esc: в меню", (120, 354))
        draw_text(screen, self.small, "Имя игрока", (120, 429))
        pygame.draw.rect(screen, (58, 41, 33), (120, 466, 510, 45), border_radius=6)
        draw_text(screen, self.body, nickname or "Лесоруб", (134, 472))
        draw_text(screen, self.body, "Enter — начать игру", (120, 545), color=(255, 183, 108))
