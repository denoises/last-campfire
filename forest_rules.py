import math
import random
from collections import deque
from dataclasses import dataclass

import pygame

from fire import Fire
from load_image import RENDER_DIVISOR, cache_owner_method


@dataclass(frozen=True)
class Terrain:
    kind: str
    speed: float
    recovery: float


OPEN = Terrain("clearing", 1.0, 1.55)
TRAIL = Terrain("trail", 1.12, 1.15)
THICKET = Terrain("thicket", 0.76, 0.65)
BOG = Terrain("bog", 0.55, 0.55)
STONES = Terrain("stones", 0.95, 1.0)


@dataclass(frozen=True)
class Find:
    kind: str
    position: tuple[int, int]
    fuel: int = 0
    damp: bool = False
    resin: bool = False


class Landscape:
    FIND_CELL = 450
    BRANCH_FUEL = 90
    CACHE_FUEL = 240

    def __init__(self, seed):
        self.seed = seed
        self.phase = random.Random(seed).uniform(-math.pi, math.pi)
        self.find_cell = cache_owner_method(self.make_find_cell, 96)
        self.collected = set()
        self.activated = set()
        self.echoes = deque(maxlen=3)
        self.dropped = deque(maxlen=24)
        self.stone_sites = set()
        self.tracks = deque(maxlen=90)
        self.track_position = None

    def terrain(self, position):
        x, y = position
        dx, dy = x - Fire.CENTER[0], y - Fire.CENTER[1]
        if dx * dx + dy * dy <= 270 ** 2:
            return OPEN
        relief = math.sin(x / 330 + self.phase + math.sin(y / 460)) * math.cos(y / 340)
        trail = abs(dy - 205 * math.sin(dx / 440) - 92 * math.sin(dx / 1300)) < 54
        trail |= abs(dx - 185 * math.sin(dy / 370)) < 46
        if relief < -0.58:
            return STONES if trail else BOG
        if trail:
            return TRAIL
        return THICKET if relief > 0.24 else OPEN

    def make_find_cell(self, cx, cy):
        rng = random.Random(hash((self.seed, cx, cy, 17)))
        size = self.FIND_CELL
        position = (cx * size + rng.randint(80, size - 80), cy * size + rng.randint(80, size - 80))
        if pygame.Vector2(position).distance_squared_to(Fire.CENTER) <= 230 ** 2:
            return None
        if rng.random() < 0.20 and self.terrain(position) != BOG:
            return Find("cairn", position)
        return Find("branch", position)

    def visible_finds(self, area):
        size = self.FIND_CELL
        for cy in range(area.top // size, (area.bottom - 1) // size + 1):
            for cx in range(area.left // size, (area.right - 1) // size + 1):
                item = self.find_cell(cx, cy)
                if item and area.collidepoint(item.position) and item not in self.collected:
                    yield item
        yield from (item for item in self.dropped if item not in self.collected and area.collidepoint(item.position))

    def drop_fuel(self, position, fuel, damp, resin=False):
        point = (round(position[0]), round(position[1]))
        item = Find("branch", point, fuel, damp, resin)
        self.collected.discard(item)
        if item not in self.dropped:
            self.dropped.append(item)

    def collect(self, item):
        if item in self.dropped:
            self.dropped.remove(item)
        else:
            self.collected.add(item)

    def take_stone(self, position):
        site = (int(position[0] // 110), int(position[1] // 110))
        if self.terrain(position) != STONES or site in self.stone_sites:
            return False
        self.stone_sites.add(site)
        return True

    def echo(self, item, elapsed):
        for origin, start in self.echoes:
            if item.position == origin and elapsed - start < 6:
                return False
        self.echoes.append((item.position, elapsed))
        return True

    def draw_echoes(self, screen, area, elapsed):
        for origin, start in self.echoes:
            age = elapsed - start
            if age >= 3.6:
                continue
            origin = pygame.Vector2(origin)
            delta = pygame.Vector2(Fire.CENTER) - origin
            if not delta:
                continue
            direction = delta.normalize()
            across = pygame.Vector2(-direction.y, direction.x)
            for index in range(8):
                distance = 26 + age * 76 - index * 16
                if distance <= 0:
                    continue
                point = origin + direction * min(delta.length(), distance) + across * (index % 3 - 1) * 5
                if area.collidepoint(point):
                    fade = (1 - age / 3.6) * (1 - index / 11)
                    color = (round(255 * fade), round(190 * fade), round(107 * fade))
                    pygame.draw.circle(screen, color, self.screen_point(point, area), 2)

    def nearby(self, position, kind, radius=98):
        area = pygame.Rect(0, 0, radius * 2 + 3, radius * 2 + 3)
        area.center = (round(position.x), round(position.y))
        item = min(
            (item for item in self.visible_finds(area) if item.kind == kind),
            key=lambda item: position.distance_squared_to(item.position), default=None,
        )
        if item and position.distance_squared_to(item.position) <= radius ** 2:
            return item
        return None

    def step(self, position, direction, elapsed, *, quiet=False):
        spacing = 65 if quiet else 47
        if self.track_position is not None and position.distance_squared_to(self.track_position) < spacing ** 2:
            return False
        self.track_position = position.copy()
        self.tracks.append((tuple(position), direction, elapsed, quiet))
        return True

    def draw(self, screen, area, elapsed):
        for position, direction, time, quiet in self.tracks:
            remaining = 1 - (elapsed - time) / (12 if quiet else 18)
            if remaining <= 0 or not area.collidepoint(position):
                continue
            x, y = self.screen_point(position, area)
            color = (round(26 + 25 * remaining), round(20 + 17 * remaining), 16)
            dx, dy = direction
            pygame.draw.ellipse(screen, color, (x + dy * 3 - 3, y - dx * 3 - 2, 5, 4))
            pygame.draw.ellipse(screen, color, (x - dy * 3 - 3, y + dx * 3 - 5, 5, 4))
        for item in self.visible_finds(area):
            x, y = self.screen_point(item.position, area)
            if item.kind == "branch":
                pygame.draw.line(screen, (24, 18, 14), (x - 13, y + 6), (x + 12, y - 2), 5)
                pygame.draw.line(screen, (104, 73, 47), (x - 12, y + 3), (x + 11, y - 5), 3)
                pygame.draw.line(screen, (83, 56, 33), (x, y - 1), (x + 3, y - 9), 2)
            else:
                pygame.draw.ellipse(screen, (25, 24, 25), (x - 12, y - 6, 29, 15))
                pygame.draw.polygon(screen, (88, 87, 83), [(x - 10, y), (x - 6, y - 14), (x + 3, y - 17), (x + 10, y - 5), (x + 8, y + 2)])
                pygame.draw.line(screen, (139, 130, 105), (x - 5, y - 9), (x + 3, y - 12), 2)

    @staticmethod
    def screen_point(position, area):
        return ((round(position[0]) - area.x) // RENDER_DIVISOR,
                (round(position[1]) - area.y) // RENDER_DIVISOR)
