import pygame

from load_image import WORLD_SIZE


class Light:
    def __init__(self):
        self.shade = pygame.Surface(WORLD_SIZE).convert()
        self.shade.fill((4, 5, 12))
        width, height = WORLD_SIZE
        self.radius_levels = []
        for level in range(33):
            radius = 1.22 - 0.91 * level / 32
            pixels = bytearray()
            for y in range(144):
                dy = (y / 143 - 0.5) * 2
                for x in range(256):
                    dx = (x / 255 - 0.5) * 2
                    distance = (dx * dx + dy * dy) ** 0.5
                    t = max(0, min(1, (distance - radius) / 0.50))
                    pixels.extend((3, 4, 10, round(225 * t * t * (3 - 2 * t))))
            self.radius_levels.append(pygame.image.frombytes(bytes(pixels), (256, 144), "RGBA"))
        self.current_level = None
        self.vignette = pygame.Surface((width, height), pygame.SRCALPHA)

    def draw(self, screen, heat_fraction):
        dark = 1 - max(0, min(1, heat_fraction))
        self.shade.set_alpha(round(185 * dark))
        screen.blit(self.shade, (0, 0))
        level = round(dark * 32)
        if level != self.current_level:
            pygame.transform.smoothscale(self.radius_levels[level], WORLD_SIZE, self.vignette)
            self.current_level = level
        screen.blit(self.vignette, (0, 0))
