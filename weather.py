import pygame

from load_image import RENDER_SIZE
from native_lighting import apply_kernel, load_kernel


class Light:
    MASK_SIZE = (192, 108)
    LEVELS = 96

    def __init__(self):
        width, height = self.MASK_SIZE
        self.distances = bytes(
            round(180 * ((2 * x / (width - 1) - 1) ** 2 + (2 * y / (height - 1) - 1) ** 2) ** 0.5)
            for y in range(height) for x in range(width)
        )
        self.mask_pixels = bytearray((4, 5, 12, 0)) * (width * height)
        self.current_level = None
        self.vignette = pygame.Surface(RENDER_SIZE, pygame.SRCALPHA).convert_alpha()
        self.kernel = load_kernel()

    def draw(self, screen, heat_fraction):
        dark = 1 - max(0, min(1, heat_fraction))
        level = round(dark * self.LEVELS)
        if not level:
            return
        if level != self.current_level:
            dark = level / self.LEVELS
            radius = 1.22 - 0.91 * dark
            ambient = 185 * dark
            ramp = bytearray()
            for distance in range(256):
                t = max(0, min(1, (distance / 180 - radius) * 2))
                edge = 225 * t * t * (3 - 2 * t)
                opacity = ambient + edge * (1 - ambient / 255)
                ramp.append(round(opacity))
            self.mask_pixels[3::4] = self.distances.translate(ramp)
            mask = pygame.image.frombytes(bytes(self.mask_pixels), self.MASK_SIZE, "RGBA").convert_alpha()
            pygame.transform.smoothscale(mask, RENDER_SIZE, self.vignette)
            self.current_level = level
        if self.kernel is None or not apply_kernel(self.kernel, screen, self.vignette):
            screen.blit(self.vignette, (0, 0), special_flags=pygame.BLEND_ALPHA_SDL2)
