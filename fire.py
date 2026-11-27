import pygame

from load_image import LOW_RES, load_image


class Fire:
    POSITION = (790, 370)
    RECT = pygame.Rect(POSITION, (400, 400))
    CENTER = (990, 610)
    FUEL_RADIUS = 115

    def __init__(self):
        numbers = (*range(18, 51), *range(61, 71))
        self.frames = tuple(
            load_image(LOW_RES / "fire" / f"fire{index:04d}.png", (400, 400))
            for index in numbers
        )

    def can_refuel(self, position):
        return position.distance_squared_to(self.CENTER) <= self.FUEL_RADIUS ** 2

    def draw(self, screen, elapsed):
        frame = int(elapsed * 36) % len(self.frames)
        screen.blit(self.frames[frame], self.POSITION)
