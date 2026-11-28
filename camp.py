from dataclasses import dataclass

import pygame

from forest_rules import Landscape
from props import draw_prop, sprite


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
    STOCK_OFFSET = (61, 33)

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
        x, y = Landscape.screen_point(pygame.Vector2(center) + self.STOCK_OFFSET, area)
        for index, wood in enumerate(self.reserve):
            logs = sprite("logs", opacity=155 if wood.damp else 255)
            draw_prop(screen, logs, (x + index * 7, y + index * 6), grounded=True)
