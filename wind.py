import math

import pygame

from load_image import RENDER_DIVISOR


class Wind:
    PERIOD = 26
    GUST_START = 16
    GUST_LENGTH = 7

    def __init__(self, seed):
        self.seed = seed

    def sample(self, elapsed):
        cycle = int(elapsed // self.PERIOD)
        angle = (hash((self.seed, cycle, 94)) % 8) * math.tau / 8
        direction = pygame.Vector2(math.cos(angle), math.sin(angle))
        phase = (elapsed % self.PERIOD - self.GUST_START) / self.GUST_LENGTH
        strength = math.sin(phase * math.pi) if 0 < phase < 1 else 0
        return direction, strength

    def shielding(self, position, center, direction):
        offset = position - center
        distance = offset.length_squared()
        return 0 < distance < 109 ** 2 and offset.normalize().dot(direction) < -0.73

    def draw(self, screen, origin, center, elapsed, heat_fraction):
        direction, strength = self.sample(elapsed)
        if strength <= 0 or heat_fraction <= 0.03:
            return
        sideways = pygame.Vector2(-direction.y, direction.x)
        start = pygame.Vector2(center) - (0, 40)
        for index in range(11):
            life = (elapsed * (1.2 + index % 3 * .11) + index * .194) % 1
            if life > strength:
                continue
            point = start + direction * (life * (65 + 94 * strength)) + sideways * (index % 5 - 2) * 7 * life
            point.y -= life * 27
            anchor = (round((point.x - origin[0]) / RENDER_DIVISOR),
                      round((point.y - origin[1]) / RENDER_DIVISOR))
            fade = (1 - life) * (0.52 + 0.48 * heat_fraction)
            pygame.draw.circle(screen, (round(220 * fade), round(110 * fade), round(41 * fade)), anchor, 1)
