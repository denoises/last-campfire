import math
import random
from collections import deque
from dataclasses import dataclass
from functools import lru_cache

import pygame

from forest_rules import THICKET, Landscape
from load_image import load_image
from props import draw_prop, sprite


@lru_cache(maxsize=24)
def faded_creature(image, opacity):
    result = image.copy()
    result.set_alpha(opacity)
    return result


@dataclass
class Creature:
    kind: str
    position: pygame.Vector2
    home: pygame.Vector2
    heading: pygame.Vector2
    age: float = 0
    focus: pygame.Vector2 | None = None
    attention: float = 0
    step_in: float = 0
    trapped_until: float = 0
    moving: bool = False
    chase_until: float = 0
    rest_until: float = 0
    facing_left: bool | None = None
    retreating: bool = False


@dataclass(frozen=True)
class Snare:
    position: tuple[float, float]
    expires_at: float


class Wildlife:
    KINDS = ("stalker", "scavenger", "keeper")

    def __init__(self, seed):
        self.random = random.Random(seed ^ 70183)
        self.creatures = []
        self.next_spawn = 8.0
        self.first_encounter = True
        self.grace = 0.0
        self.lure = None
        self.lure_until = 0.0
        self.tracks = deque(maxlen=36)
        self.snares = []
        self.sprites = {kind: self.make_sprites(kind) for kind in self.KINDS}

    @staticmethod
    @lru_cache(maxsize=3)
    def make_sprites(kind):
        sheet = load_image(f"image/wildlife/{kind}.png")
        width, height = sheet.get_size()
        stride = width // 4
        frames = [sheet.subsurface((index * stride, 0, stride, height)) for index in range(4)]
        return [(frame, pygame.transform.flip(frame, True, False)) for frame in frames]

    def cast(self, position, heading, elapsed):
        self.lure = position + heading * 225
        self.lure_until = elapsed + 5.4

    def set_snare(self, position, elapsed):
        if len(self.snares) >= 3 or any(position.distance_squared_to(snare.position) < 105 ** 2 for snare in self.snares):
            return False
        self.snares.append(Snare(tuple(position), elapsed + 85))
        return True

    def spawn(self, player, landscape, center):
        kind = "stalker" if self.first_encounter else self.random.choice(self.KINDS)
        angle = self.random.uniform(0, math.tau)
        distance = self.random.randint(285, 355)
        outward = player - center
        heading = outward.normalize().rotate(self.random.uniform(-65, 65)) if outward.length_squared() > 120 ** 2 else pygame.Vector2(math.cos(angle), math.sin(angle))
        offset = heading * distance
        anchor = player + offset
        if kind == "keeper":
            cairn = landscape.nearby(anchor, "cairn", 280)
            if cairn is None:
                kind = "stalker"
            else:
                anchor = pygame.Vector2(cairn.position) + (105, 45)
        if anchor.distance_squared_to(center) < 275 ** 2:
            return False
        self.creatures.append(Creature(kind, anchor, anchor.copy(), -offset.normalize()))
        self.first_encounter = False
        return True

    def update(self, dt, elapsed, player, landscape, center, heat, embers, *, moving, sprinting, crouched, burdened):
        self.grace = max(0, self.grace - dt)
        self.snares[:] = [snare for snare in self.snares if elapsed < snare.expires_at]
        self.creatures[:] = [creature for creature in self.creatures if creature.position.distance_squared_to(player) < 1550 ** 2]
        if elapsed >= self.next_spawn:
            if len(self.creatures) < 3 and not self.spawn(player, landscape, center):
                self.next_spawn = elapsed + 3
            else:
                self.next_spawn = elapsed + self.random.uniform(13, 21)
        safe_radius = 105 + heat * 85
        wards = [(center, safe_radius)] if heat > 0 else []
        wards.extend((beacon.position, 130) for beacon in embers.beacons)
        if embers.holding(elapsed):
            wards.append((player, 69))
        player_safe = any(player.distance_squared_to(anchor) < radius ** 2 for anchor, radius in wards)
        pursuer = next((animal for animal in self.creatures if elapsed < animal.chase_until), None)
        contact = None
        for creature in self.creatures:
            creature.age += dt
            creature.moving = False
            if elapsed < creature.trapped_until:
                continue
            creature.attention = max(0, creature.attention - dt)
            creature.step_in = max(0, creature.step_in - dt)
            position = creature.position
            distance = position.distance_squared_to(player)
            margin = 65 if creature.retreating else 25
            ward = next(((anchor, radius) for anchor, radius in wards
                         if position.distance_squared_to(anchor) < (radius + margin) ** 2), None)
            creature.retreating = ward is not None
            home_distance = player.distance_squared_to(creature.home)
            keeper = creature.kind == "keeper"
            scavenger = creature.kind == "scavenger"
            if creature.chase_until and (elapsed >= creature.chase_until or player_safe or ward
                                        or (scavenger and not burdened)
                                        or (keeper and home_distance > 175 ** 2)):
                creature.chase_until = 0
                creature.attention = 0
                creature.focus = None
                creature.rest_until = elapsed + 3.5
                if pursuer is creature:
                    pursuer = None
            if ward is not None:
                offset = position - ward[0]
                target = pygame.Vector2(ward[0]) + (offset or creature.heading).normalize() * (ward[1] + 76)
                rate = 150
            else:
                if keeper:
                    hearing = 195 if home_distance <= 175 ** 2 else 0
                elif scavenger:
                    hearing = 365 if burdened else 0
                elif crouched:
                    hearing = 95 if moving else 48
                elif sprinting and moving:
                    hearing = 535
                else:
                    hearing = 345 if moving else 125
                if landscape.terrain(player) == THICKET:
                    hearing *= 0.86
                if (self.lure is not None and elapsed < self.lure_until
                        and position.distance_squared_to(self.lure) < 430 ** 2
                        and (not keeper or creature.home.distance_squared_to(self.lure) < 175 ** 2)):
                    if pursuer is creature:
                        pursuer = None
                    creature.chase_until = 0
                    creature.rest_until = self.lure_until + 2
                    creature.focus = self.lure
                    creature.attention = 2
                elif creature.chase_until or (pursuer is None and elapsed >= creature.rest_until
                                              and distance < hearing ** 2 and not player_safe):
                    if not creature.chase_until:
                        creature.chase_until = elapsed + (4 if keeper else 6)
                        pursuer = creature
                    creature.focus = player.copy()
                    creature.attention = creature.chase_until - elapsed
                if creature.attention and creature.focus is not None:
                    target = creature.focus
                    rate = {"scavenger": 285, "stalker": 260, "keeper": 205}[creature.kind]
                else:
                    orbit = creature.age * .21
                    radius = 85 if keeper else 180
                    target = creature.home + pygame.Vector2(math.cos(orbit), math.sin(orbit)) * radius
                    for anchor, limit in wards:
                        if target.distance_squared_to(anchor) < (limit + 75) ** 2:
                            away = position - anchor
                            target = pygame.Vector2(anchor) + (away or creature.heading).normalize() * (limit + 80)
                    rate = 69
            offset = target - position
            if offset.length_squared() > 16:
                creature.heading = offset.normalize()
                if abs(creature.heading.x) > .36 or creature.facing_left is None:
                    creature.facing_left = creature.heading.x < 0
                creature.moving = True
                creature.position += creature.heading * min(offset.length(), rate * min(dt, .1))
                if creature.step_in == 0:
                    self.tracks.append((tuple(creature.position), elapsed))
                    creature.step_in = .32
            snare = next((item for item in self.snares if creature.position.distance_squared_to(item.position) < 43 ** 2), None)
            if snare is not None:
                self.snares.remove(snare)
                creature.trapped_until = elapsed + 3.8
                creature.moving = False
                creature.attention = 0
                creature.focus = None
                continue
            if creature.chase_until and not self.grace and creature.position.distance_squared_to(player) < 45 ** 2:
                self.grace = 3.4
                creature.chase_until = 0
                creature.rest_until = elapsed + 5
                creature.attention = 0
                creature.focus = None
                creature.position += (creature.position - player or creature.heading).normalize() * 70
                contact = creature.kind
        return contact

    def draw_tracks(self, screen, area, elapsed):
        for position, time in self.tracks:
            if elapsed - time < 7 and area.collidepoint(position):
                x, y = Landscape.screen_point(position, area)
                draw_prop(screen, sprite("tracks", angle=90, opacity=55, width=9), (x, y))
        if self.lure is not None and elapsed < self.lure_until and area.collidepoint(self.lure):
            x, y = Landscape.screen_point(self.lure, area)
            offset = round((self.lure_until - elapsed) * 2)
            draw_prop(screen, sprite("stone", width=7), (x, y - max(0, offset - 6)))
        for snare in self.snares:
            if area.collidepoint(snare.position):
                x, y = Landscape.screen_point(snare.position, area)
                draw_prop(screen, sprite("snare"), (x, y), grounded=True)

    def draw_listening(self, screen, area, player, landscape, elapsed, charge):
        if charge < .62:
            return
        cues = [
            (creature.position, (127, 146, 148))
            for creature in self.creatures if creature.age > .55
        ]
        cairn = landscape.nearby(player, "cairn", 330)
        if cairn:
            cues.append((cairn.position, (163, 142, 106)))
        for position, color in cues:
            if area.collidepoint(position) and player.distance_squared_to(position) < 410 ** 2:
                x, y = Landscape.screen_point(position, area)
                phase = (elapsed * 1.5) % 1
                fade = 0.34 + .46 * (1 - phase)
                pygame.draw.ellipse(screen, tuple(round(channel * fade) for channel in color),
                                    (x - 7 - round(phase * 8), y - 3, 14 + round(phase * 16), 7), 1)

    def draw_creature(self, creature, screen, area):
        x, y = Landscape.screen_point(creature.position, area)
        frame = int(creature.age * (11 if creature.attention else 7)) % 4 if creature.moving else 0
        facing_left = creature.heading.x < 0 if creature.facing_left is None else creature.facing_left
        sprite = self.sprites[creature.kind][frame][int(facing_left)]
        opacity = min(255, round(creature.age * 155))
        if opacity < 255:
            sprite = faded_creature(sprite, opacity)
        screen.blit(sprite, (x - sprite.get_width() // 2, y - 51), special_flags=pygame.BLEND_ALPHA_SDL2)
