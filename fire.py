import pygame

from load_image import LOW_RES, load_image


class Fire:
    POSITION = (790, 370)
    RECT = pygame.Rect(POSITION, (400, 400))
    CENTER = (990, 610)
    FUEL_RADIUS = 115
    SOLID_RADIUS = 55

    def __init__(self):
        numbers = (*range(18, 51), *range(61, 71))
        self.frames = tuple(
            load_image(LOW_RES / "fire" / f"fire{index:04d}.png", (400, 400))
            for index in numbers
        )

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
        screen.blit(self.frames[frame], self.RECT.move(-origin[0], -origin[1]))
