import math
import random
from functools import lru_cache

import pygame

from camp import Camp
from embers import Embers
from forest_rules import BOG, Landscape
from load_image import RENDER_DIVISOR, WORLD_SIZE
from map_generate import Board, Forest
from person import Person
from wildlife import Wildlife
from wind import Wind


@lru_cache(maxsize=30)
def foreground_canopy(image):
    canopy = image.copy()
    canopy.set_alpha(105)
    return canopy


@lru_cache(maxsize=1)
def resin_mark():
    mark = pygame.Surface((12, 8), pygame.SRCALPHA).convert_alpha()
    pygame.draw.ellipse(mark, (61, 37, 23, 205), (0, 2, 12, 6))
    pygame.draw.ellipse(mark, (158, 100, 42, 195), (3, 1, 6, 4))
    pygame.draw.circle(mark, (218, 155, 68, 180), (5, 2), 1)
    return mark


class Round:
    MAX_HEAT = 1000
    HEAT_LOSS = 30

    def __init__(self, fire):
        seed = random.getrandbits(64)
        self.landscape = Landscape(seed)
        self.board = Board(seed, self.landscape)
        self.fire = fire
        self.forest = Forest(seed, self.landscape)
        self.player = Person((1005, 735))
        self.camera = self.player.position.copy()
        self.heat = self.MAX_HEAT
        self.visible_light = 1.0
        self.elapsed = 0.0
        self.pending_tree = None
        self.pending_find = None
        self.carried_fuel = 0
        self.carried_damp = False
        self.carried_resin = False
        self.dry_progress = 0.0
        self.soaked = 0.0
        self.stamina = 1.0
        self.exhausted = False
        self.footstep = None
        self.chill = 0.0
        self.listening = 0.0
        self.stones = 0
        self.embers = Embers()
        self.camp = Camp()
        self.wind = Wind(seed)
        self.wildlife = Wildlife(seed)

    @property
    def scene_light(self):
        return self.camp.light(self.heat / self.MAX_HEAT, self.elapsed)

    def has_live_ember(self):
        return self.embers.holding(self.elapsed) or any(
            beacon.expires_at > self.elapsed for beacon in self.embers.beacons
        )

    @property
    def over(self):
        return self.heat <= 0 and not self.camp.recoverable(self.elapsed, self.has_live_ember())

    def bank_fire(self):
        if self.player.action or self.heat <= 0 or not self.fire.can_refuel(self.player.position):
            return False
        self.camp.banked = not self.camp.banked
        return True

    def tend_supply(self):
        if self.player.action:
            return False
        near_fire = self.fire.can_refuel(self.player.position)
        if self.player.carrying:
            if near_fire:
                placed = self.camp.stash(
                    self.carried_fuel, self.carried_damp, self.player.cargo, self.carried_resin, self.elapsed,
                )
            else:
                placed = (self.player.cargo == "branch" and
                          self.wildlife.set_snare(self.player.position, self.elapsed))
            if placed:
                self.clear_cargo()
            return placed
        if near_fire and self.camp.reserve:
            wood = self.camp.reserve.pop(0)
            self.carried_fuel = wood.fuel
            self.carried_damp = wood.damp
            self.carried_resin = wood.resin
            self.player.cargo = wood.cargo
            self.player.carrying = True
            return True
        return False

    def clear_cargo(self):
        self.player.carrying = False
        self.carried_fuel = 0
        self.carried_damp = False
        self.carried_resin = False

    def release_cached_world(self):
        self.board.chunk.cache_clear()
        self.forest.chunk.cache_clear()
        self.landscape.find_cell.cache_clear()

    def investigate(self):
        if self.player.action:
            return False
        position = self.player.position
        cairn = self.landscape.nearby(position, "cairn")
        if cairn:
            echoed = self.landscape.echo(cairn, self.elapsed)
            lit = self.embers.holding(self.elapsed) or self.embers.warms(cairn.position, self.elapsed)
            if lit and not self.player.carrying and cairn not in self.landscape.activated:
                self.pending_find = cairn
                self.player.cargo = "cache"
                self.player.start_action("take", pygame.Vector2(cairn.position))
                return True
            return echoed
        if self.stones < 3 and self.landscape.take_stone(position):
            self.stones += 1
            return True
        return False

    def cast_decoy(self):
        if self.player.action:
            return False
        if self.stones:
            self.stones -= 1
        elif self.player.carrying and 0 < self.carried_fuel <= self.landscape.BRANCH_FUEL:
            self.clear_cargo()
        else:
            return False
        facing = self.player.direction
        heading = pygame.Vector2(("right" in facing) - ("left" in facing),
                                 ("down" in facing) - ("up" in facing))
        self.wildlife.cast(self.player.position, heading.normalize(), self.elapsed)
        return True

    def on_contact(self, creature):
        self.heat = max(0, self.heat - (48 if creature == "scavenger" else 78))
        self.chill = 6.0
        self.embers.held_until = 0.0
        if self.player.carrying and self.carried_fuel:
            self.landscape.drop_fuel(self.player.position, self.carried_fuel, self.carried_damp, self.carried_resin)
        self.clear_cargo()
        self.player.action = None
        self.pending_tree = self.pending_find = None

    def handle_ember(self):
        if self.player.action:
            return False
        position = self.player.position
        near_fire = self.fire.can_refuel(position)
        if self.embers.holding(self.elapsed):
            if near_fire and self.heat <= 0 and not self.over:
                self.heat = self.camp.REKINDLE_HEAT
                self.camp.kindle()
                self.embers.held_until = 0.0
                return True
            if near_fire:
                return False
            self.embers.place(position, self.elapsed)
        else:
            if self.embers.recover(position, self.elapsed):
                return True
            if self.heat < self.embers.COST + 30 or not near_fire:
                return False
            self.heat -= self.embers.COST
            self.embers.take(self.elapsed)
        return True

    def interact(self):
        if self.player.action:
            return False

        if self.player.carrying:
            if self.heat <= 0 or not self.fire.can_refuel(self.player.position):
                return False
            self.player.start_action("throw", pygame.Vector2(self.fire.CENTER))
            fuel = round(self.carried_fuel * 0.58) if self.carried_damp else self.carried_fuel
            self.heat = min(self.MAX_HEAT, self.heat + fuel)
            if self.carried_resin and not self.carried_damp:
                self.camp.flare_until = self.elapsed + 4.5
            self.carried_fuel = 0
            self.carried_damp = False
            self.carried_resin = False
        else:
            tree = self.forest.nearby_tree(self.player.position)
            branch = self.landscape.nearby(self.player.position, "branch", 84)
            position = self.player.position
            if branch and (tree is None or position.distance_squared_to(branch.position) < position.distance_squared_to(tree.base)):
                self.pending_find = branch
                self.player.cargo = "branch"
                target = branch.position
            elif tree is not None:
                self.pending_tree = tree
                self.player.cargo = "tree"
                target = tree.base
            else:
                return False
            self.player.start_action("take", pygame.Vector2(target))
        return True

    def update(self, dt, movement, sprint=False, crouch=False):
        if self.heat > 0:
            direction, gust = self.wind.sample(self.elapsed)
            shielded = gust and self.wind.shielding(self.player.position, self.fire.CENTER, direction)
            base_loss = self.HEAT_LOSS * (.67 if self.camp.banked else 1)
            heat_loss = base_loss + (3 if shielded else 15) * gust
            remaining = self.heat / heat_loss
            dt = min(dt, remaining)
            self.heat = 0.0 if dt >= remaining else self.heat - dt * heat_loss
        elif self.over:
            return
        else:
            dt = min(dt, self.camp.dark_until - self.elapsed)
        self.elapsed += dt
        before = self.player.position.copy()
        terrain = self.landscape.terrain(before)
        self.soaked = 4.5 if terrain == BOG else max(0.0, self.soaked - dt)
        sprinting = sprint and not crouch and not self.exhausted and not self.player.carrying and terrain != BOG
        warm = self.heat > 0 and self.fire.can_refuel(before)
        self.chill = max(0.0, self.chill - dt * (3.8 if warm else 1))
        pace = terrain.speed * (0.88 if self.soaked else 1) * (0.58 if crouch else 1) * (.77 if self.chill else 1)
        self.player.update(dt, movement, self.fire, sprinting, pace)
        moved = self.player.position != before
        self.listening = min(1.0, self.listening + dt) if crouch and not movement else 0.0
        self.footstep = None
        if moved and self.landscape.step(self.player.position, tuple(movement.normalize()), self.elapsed, quiet=crouch):
            self.footstep = .10 if crouch else .44 if sprinting else .26
        stamina_change = -0.38 if sprinting and moved else 0.19 * terrain.recovery
        self.stamina = max(0, min(1, self.stamina + dt * stamina_change))
        if self.stamina == 0:
            self.exhausted = True
        elif self.stamina >= 0.35 and not sprint:
            self.exhausted = False
        self.camera += (self.player.position - self.camera) * (1 - math.exp(-dt * 7))
        self.embers.update(self.elapsed)
        if self.pending_tree is not None and self.player.carrying:
            self.carried_fuel = self.pending_tree.fuel
            self.carried_resin = self.pending_tree.resin
            self.carried_damp = self.landscape.terrain(self.pending_tree.base) == BOG
            if self.embers.warms(self.pending_tree.base, self.elapsed):
                self.carried_fuel += self.embers.FUEL_BONUS
            self.forest.remove(self.pending_tree)
            self.pending_tree = None
        if self.pending_find is not None and self.player.carrying:
            if self.pending_find.kind == "cairn":
                self.carried_fuel = self.landscape.CACHE_FUEL
                self.carried_damp = False
                self.carried_resin = False
                self.landscape.activated.add(self.pending_find)
            else:
                self.carried_fuel = self.pending_find.fuel or self.landscape.BRANCH_FUEL
                self.carried_damp = self.pending_find.damp or self.landscape.terrain(self.pending_find.position) == BOG
                self.carried_resin = self.pending_find.resin
                self.landscape.collect(self.pending_find)
            self.pending_find = None
        if self.player.carrying and terrain == BOG:
            self.carried_damp = True
        drying = self.player.carrying and self.carried_damp and self.heat > 0 and self.fire.can_refuel(self.player.position)
        self.dry_progress = self.dry_progress + dt if drying else 0.0
        if self.dry_progress >= 2.4:
            self.carried_damp = False
        self.camp.update(self.elapsed, self.heat > 0)
        contact = self.wildlife.update(dt, self.elapsed, self.player.position, self.landscape, self.fire.CENTER,
                                       self.scene_light, self.embers, moving=moved,
                                       sprinting=sprinting, crouched=crouch, burdened=self.player.carrying)
        if contact is not None:
            self.on_contact(contact)
        if self.heat <= 0:
            self.camp.prepare_outage(self.elapsed, self.has_live_ember())
        self.visible_light += (self.scene_light - self.visible_light) * (1 - math.exp(-4 * dt))

    @property
    def view(self):
        area = pygame.Rect((0, 0), WORLD_SIZE)
        area.center = (round(self.camera.x / RENDER_DIVISOR) * RENDER_DIVISOR,
                       round(self.camera.y / RENDER_DIVISOR) * RENDER_DIVISOR)
        return area

    def draw(self, screen):
        area = self.view
        origin = area.topleft
        self.board.draw(screen, area)
        self.landscape.draw(screen, area, self.elapsed)
        self.camp.draw(screen, area, self.fire.CENTER)
        self.wildlife.draw_tracks(screen, area, self.elapsed)
        if self.fire.RECT.colliderect(area):
            self.fire.draw(screen, self.elapsed, origin, light=self.scene_light, lit=self.heat > 0)
        trees = sorted(self.forest.trees_in(area, canopy=True), key=lambda tree: tree.base[1])
        player_center = self.player.position
        body = pygame.Rect(round(player_center.x) - 36, round(player_center.y) - 104, 72, 104)
        actors = [(player_center.y, None)]
        actors.extend((creature.position.y, creature) for creature in self.wildlife.creatures
                      if area.inflate(150, 150).collidepoint(creature.position))
        actors.sort(key=lambda item: item[0])
        cursor = 0
        for depth, creature in (*actors, (math.inf, None)):
            batch = []
            while cursor < len(trees) and trees[cursor].base[1] <= depth:
                tree = trees[cursor]
                cursor += 1
                image = tree.image
                if tree.base[1] > player_center.y and tree.rect.colliderect(body):
                    image = foreground_canopy(image)
                batch.append((image, ((tree.rect.x - area.x) // RENDER_DIVISOR,
                                      (tree.rect.y - area.y) // RENDER_DIVISOR)))
                if tree.resin and player_center.distance_squared_to(tree.base) <= 380 ** 2:
                    x, y = Landscape.screen_point(tree.base, area)
                    batch.append((resin_mark(), (x - 4, y - 11)))
            screen.blits(batch, doreturn=False)
            if creature is not None:
                self.wildlife.draw_creature(creature, screen, area)
            elif depth != math.inf:
                self.player.draw(screen, origin)
                if self.chill > 0:
                    x, y = Landscape.screen_point(player_center, area)
                    phase = self.elapsed * 2 % 1
                    pygame.draw.circle(screen, (82, 95, 97), (x + 9, y - 29 - round(phase * 9)), 2)


