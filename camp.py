from dataclasses import dataclass

import pygame

from forest_rules import Landscape


@dataclass
class StoredFuel:
    fuel: int
    damp: bool
    cargo: str
    resin: bool
    dry_at: float


class Camp:
    RESERVE_LIMIT = 3
    REKINDLE_HEAT = 365
    OUTAGE_SECONDS = 15

    def __init__(self):
        self.reserve = []
        self.banked = False
        self.dark_until = None
        self.rekindled = False
        self.flare_until = 0.0

    def stash(self, fuel, damp, cargo, resin, elapsed):
        if len(self.reserve) >= self.RESERVE_LIMIT:
            return False
        self.reserve.append(StoredFuel(fuel, damp, cargo, resin, elapsed + 9))
        return True

    def update(self, elapsed, lit):
        for wood in self.reserve:
            if wood.damp and lit and elapsed >= wood.dry_at:
                wood.damp = False
            elif wood.damp and not lit:
                wood.dry_at = elapsed + 9

    def prepare_outage(self, elapsed, can_save):
        if can_save and not self.rekindled and self.dark_until is None:
            self.dark_until = elapsed + self.OUTAGE_SECONDS
            self.banked = False

    def recoverable(self, elapsed, has_ember):
        return self.dark_until is not None and elapsed < self.dark_until and has_ember

    def kindle(self):
        self.dark_until = None
        self.rekindled = True
        self.banked = False

    def light(self, heat_fraction, elapsed):
        if heat_fraction <= 0:
            return 0.0
        usual = heat_fraction * (.51 if self.banked else 1)
        return min(1.0, usual + (.23 if elapsed < self.flare_until else 0))

    def draw(self, screen, area, center):
        if not self.reserve or not area.collidepoint(center):
            return
        x, y = Landscape.screen_point((center[0] + 61, center[1] + 33), area)
        pygame.draw.ellipse(screen, (24, 20, 16), (x - 11, y - 4, 32, 17))
        for index, wood in enumerate(self.reserve):
            offset = index * 4
            color = (74, 65, 54) if wood.damp else (115, 76, 47)
            pygame.draw.line(screen, (37, 23, 16), (x - 7, y + offset + 4), (x + 16, y + offset - 4), 5)
            pygame.draw.line(screen, color, (x - 7, y + offset + 2), (x + 16, y + offset - 6), 2)
