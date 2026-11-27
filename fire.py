import pygame

from load_image import LOW_RES, RENDER_DIVISOR, load_image


class Fire:
    POSITION = (790, 370)
    RECT = pygame.Rect(POSITION, (400, 400))
    CENTER = (990, 610)
    FUEL_RADIUS = 115
    SOLID_RADIUS = 55

    def __init__(self):
        numbers = (*range(18, 51), *range(61, 71))
        self.frames = tuple(
            load_image(LOW_RES / "fire" / f"fire{index:04d}.png", (self.RECT.w // RENDER_DIVISOR, self.RECT.h // RENDER_DIVISOR))
            for index in numbers
        )
        self.glows = []
        for level in range(1, 9):
            light = bytearray()
            for y in range(48):
                for x in range(64):
                    distance = ((x / 31.5 - 1) ** 2 + (y / 23.5 - 1) ** 2) ** 0.5
                    strength = max(0, 1 - distance) ** 2 * level / 8
                    light.extend((round(96 * strength), round(43 * strength), round(12 * strength)))
            texture = pygame.image.frombytes(bytes(light), (64, 48), "RGB").convert()
            self.glows.append(pygame.transform.smoothscale(texture, (250, 190)))

    def can_refuel(self, position):
        return position.distance_squared_to(self.CENTER) <= self.FUEL_RADIUS ** 2

    def keep_clear(self, start, proposed):
        center = pygame.Vector2(self.CENTER)
        offset = proposed - center
        if offset.length_squared() >= self.SOLID_RADIUS ** 2:
            return proposed
        if not offset:
            offset = start - center or pygame.Vector2(0, 1)
        return center + offset.normalize() * self.SOLID_RADIUS

    def draw(self, screen, elapsed, origin=(0, 0)):
        frame = int(elapsed * 36) % len(self.frames)
        screen.blit(self.frames[frame], ((self.RECT.x - origin[0]) // RENDER_DIVISOR, (self.RECT.y - origin[1]) // RENDER_DIVISOR))

    def draw_glow(self, screen, origin, heat_fraction):
        level = min(8, round(heat_fraction * 8))
        if level < 1:
            return
        image = self.glows[level - 1]
        center = ((self.CENTER[0] - origin[0]) // RENDER_DIVISOR,
                  (self.CENTER[1] - 28 - origin[1]) // RENDER_DIVISOR)
        rect = image.get_rect(center=center)
        if rect.colliderect(screen.get_rect()):
            screen.blit(image, rect, special_flags=pygame.BLEND_RGB_ADD)
