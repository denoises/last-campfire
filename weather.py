import pygame

from load_image import RENDER_SIZE


class Light:
    MASK_SIZE = (192, 108)
    LEVELS = 96

    def __init__(self):
        width, height = self.MASK_SIZE
        self.distances = [
            ((2 * x / (width - 1) - 1) ** 2 + (2 * y / (height - 1) - 1) ** 2) ** 0.5
            for y in range(height) for x in range(width)
        ]
        self.current_level = None
        self.vignette = pygame.Surface(RENDER_SIZE, pygame.SRCALPHA).convert_alpha()

    def draw(self, screen, heat_fraction):
        dark = 1 - max(0, min(1, heat_fraction))
        level = round(dark * self.LEVELS)
        if not level:
            return
        if level != self.current_level:
            dark = level / self.LEVELS
            radius = 1.22 - 0.91 * dark
            ambient = 185 * dark
            pixels = bytearray()
            for distance in self.distances:
                t = max(0, min(1, (distance - radius) * 2))
                edge = 225 * t * t * (3 - 2 * t)
                opacity = ambient + edge * (1 - ambient / 255)
                pixels.extend((4, 5, 12, round(opacity)))
            mask = pygame.image.frombytes(bytes(pixels), self.MASK_SIZE, "RGBA").convert_alpha()
            pygame.transform.smoothscale(mask, RENDER_SIZE, self.vignette)
            self.current_level = level
        screen.blit(self.vignette, (0, 0), special_flags=pygame.BLEND_ALPHA_SDL2)
