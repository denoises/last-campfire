from dataclasses import dataclass

import pygame

from load_image import RENDER_DIVISOR


@dataclass(frozen=True)
class Beacon:
    position: tuple[float, float]
    placed_at: float
    expires_at: float


class Embers:
    COST = 95
    HELD_SECONDS = 22
    BEACON_SECONDS = 32
    WARMUP_SECONDS = 2
    WARM_RADIUS = 150
    FUEL_BONUS = 145
    MAX_BEACONS = 3

    def __init__(self):
        self.held_until = 0.0
        self.replant_limit = None
        self.beacons = []
        self.glows = []
        for level in range(1, 9):
            pixels = bytearray()
            for y in range(36):
                for x in range(48):
                    distance = ((x / 23.5 - 1) ** 2 + (y / 17.5 - 1) ** 2) ** 0.5
                    value = max(0, 1 - distance) ** 2 * level / 8
                    pixels.extend((round(110 * value), round(55 * value), round(13 * value)))
            texture = pygame.image.frombytes(bytes(pixels), (48, 36), "RGB").convert()
            self.glows.append(pygame.transform.smoothscale(texture, (150, 112)))

    def holding(self, elapsed):
        return self.held_until > elapsed

    def take(self, elapsed):
        self.held_until = elapsed + self.HELD_SECONDS
        self.replant_limit = None

    def recover(self, position, elapsed):
        closest = min(
            (beacon for beacon in self.beacons if beacon.expires_at > elapsed),
            key=lambda beacon: position.distance_squared_to(beacon.position),
            default=None,
        )
        if closest is None or position.distance_squared_to(closest.position) > 80 ** 2:
            return False
        self.beacons.remove(closest)
        self.replant_limit = closest.expires_at
        self.held_until = min(elapsed + self.HELD_SECONDS, closest.expires_at)
        return True

    def place(self, position, elapsed):
        self.held_until = 0.0
        if len(self.beacons) >= self.MAX_BEACONS:
            self.beacons.pop(0)
        expires = min(elapsed + self.BEACON_SECONDS, self.replant_limit) if self.replant_limit is not None else elapsed + self.BEACON_SECONDS
        self.beacons.append(Beacon(tuple(position), elapsed, expires))
        self.replant_limit = None

    def update(self, elapsed):
        self.beacons[:] = [
            beacon for beacon in self.beacons if elapsed < beacon.expires_at
        ]

    def warms(self, position, elapsed):
        point = pygame.Vector2(position)
        return any(
            elapsed - beacon.placed_at >= self.WARMUP_SECONDS
            and elapsed < beacon.expires_at
            and point.distance_squared_to(beacon.position) <= self.WARM_RADIUS ** 2
            for beacon in self.beacons
        )

    def draw(self, screen, origin, player, elapsed):
        for beacon in self.beacons:
            left = (beacon.expires_at - elapsed) / self.BEACON_SECONDS
            self.draw_ember(screen, origin, beacon.position, left)
        if self.holding(elapsed):
            left = (self.held_until - elapsed) / self.HELD_SECONDS
            self.draw_ember(screen, origin, (player.x + 20, player.y - 52), left)

    def draw_ember(self, screen, origin, position, remaining):
        level = min(8, max(1, round(remaining * 8)))
        center = (round((position[0] - origin[0]) / RENDER_DIVISOR),
                  round((position[1] - origin[1]) / RENDER_DIVISOR))
        image = self.glows[level - 1]
        bounds = image.get_rect(center=center)
        if screen.get_rect().colliderect(bounds):
            screen.blit(image, bounds, special_flags=pygame.BLEND_RGB_ADD)
            pygame.draw.circle(screen, (146 + level * 8, 47 + level * 11, 14), center, 3)
            if level > 2:
                pygame.draw.circle(screen, (247, 189, 99), center, 1)
