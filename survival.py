import math
import random
from functools import lru_cache

import pygame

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
        self.elapsed = 0.0
        self.pending_tree = None
        self.pending_find = None
        self.carried_fuel = 0
        self.carried_damp = False
        self.dry_progress = 0.0
        self.soaked = 0.0
        self.stamina = 1.0
        self.exhausted = False
        self.footstep = None
        self.stones = 0
        self.embers = Embers()
        self.wind = Wind(seed)
        self.wildlife = Wildlife(seed)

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
            self.player.carrying = False
            self.carried_fuel = 0
            self.carried_damp = False
        else:
            return False
        facing = self.player.direction
        heading = pygame.Vector2(("right" in facing) - ("left" in facing),
                                 ("down" in facing) - ("up" in facing))
        self.wildlife.cast(self.player.position, heading.normalize(), self.elapsed)
        return True

    def on_contact(self, creature):
        self.heat = max(0, self.heat - (48 if creature == "scavenger" else 78))
        self.embers.held_until = 0.0
        if self.player.carrying and self.carried_fuel:
            self.landscape.drop_fuel(self.player.position, self.carried_fuel, self.carried_damp)
        self.player.carrying = False
        self.carried_fuel = 0
        self.carried_damp = False
        self.player.action = None
        self.pending_tree = self.pending_find = None

    def handle_ember(self):
        if self.player.action:
            return False
        position = self.player.position
        if self.embers.holding(self.elapsed):
            if self.fire.can_refuel(position):
                return False
            self.embers.place(position, self.elapsed)
        else:
            if self.heat < self.embers.COST + 30 or not self.fire.can_refuel(position):
                return False
            self.heat -= self.embers.COST
            self.embers.take(self.elapsed)
        return True

    def interact(self):
        if self.player.action:
            return False

        if self.player.carrying:
            if not self.fire.can_refuel(self.player.position):
                return False
            self.player.start_action("throw", pygame.Vector2(self.fire.CENTER))
            fuel = round(self.carried_fuel * 0.58) if self.carried_damp else self.carried_fuel
            self.heat = min(self.MAX_HEAT, self.heat + fuel)
            self.carried_fuel = 0
            self.carried_damp = False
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
        direction, gust = self.wind.sample(self.elapsed)
        shielded = gust and self.wind.shielding(self.player.position, self.fire.CENTER, direction)
        heat_loss = self.HEAT_LOSS + (3 if shielded else 15) * gust
        remaining = self.heat / heat_loss
        dt = min(dt, remaining)
        self.elapsed += dt
        self.heat = 0.0 if dt >= remaining else self.heat - dt * heat_loss
        before = self.player.position.copy()
        terrain = self.landscape.terrain(before)
        self.soaked = 4.5 if terrain == BOG else max(0.0, self.soaked - dt)
        sprinting = sprint and not crouch and not self.exhausted and not self.player.carrying and terrain != BOG
        pace = terrain.speed * (0.88 if self.soaked else 1) * (0.58 if crouch else 1)
        self.player.update(dt, movement, self.fire, sprinting, pace)
        moved = self.player.position != before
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
            self.carried_damp = self.landscape.terrain(self.pending_tree.base) == BOG
            if self.embers.warms(self.pending_tree.base, self.elapsed):
                self.carried_fuel += self.embers.FUEL_BONUS
            self.forest.remove(self.pending_tree)
            self.pending_tree = None
        if self.pending_find is not None and self.player.carrying:
            if self.pending_find.kind == "cairn":
                self.carried_fuel = self.landscape.CACHE_FUEL
                self.carried_damp = False
                self.landscape.activated.add(self.pending_find)
            else:
                self.carried_fuel = self.pending_find.fuel or self.landscape.BRANCH_FUEL
                self.carried_damp = self.pending_find.damp or self.landscape.terrain(self.pending_find.position) == BOG
                self.landscape.collect(self.pending_find)
            self.pending_find = None
        if self.player.carrying and terrain == BOG:
            self.carried_damp = True
        drying = self.player.carrying and self.carried_damp and self.fire.can_refuel(self.player.position)
        self.dry_progress = self.dry_progress + dt if drying else 0.0
        if self.dry_progress >= 2.4:
            self.carried_damp = False
        contact = self.wildlife.update(dt, self.elapsed, self.player.position, self.landscape, self.fire.CENTER,
                                       self.heat / self.MAX_HEAT, self.embers, moving=moved,
                                       sprinting=sprinting, crouched=crouch, burdened=self.player.carrying)
        if contact is not None:
            self.on_contact(contact)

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
        self.wildlife.draw_tracks(screen, area, self.elapsed)
        if self.fire.RECT.colliderect(area):
            self.fire.draw(screen, self.elapsed, origin)
        trees = sorted(self.forest.trees_in(area, canopy=True), key=lambda tree: tree.base[1])
        foreground = []
        background = []
        player_center = self.player.position
        body = pygame.Rect(round(player_center.x) - 36, round(player_center.y) - 104, 72, 104)
        for tree in trees:
            in_front = tree.base[1] > player_center.y
            layers = foreground if in_front else background
            image = tree.image
            if in_front and tree.rect.colliderect(body):
                image = foreground_canopy(image)
            layers.append((image, ((tree.rect.x - area.x) // RENDER_DIVISOR,
                                   (tree.rect.y - area.y) // RENDER_DIVISOR)))
        screen.blits(background, doreturn=False)
        for creature in self.wildlife.creatures:
            if creature.position.y <= player_center.y:
                self.wildlife.draw_creature(creature, screen, area)
        self.player.draw(screen, origin)
        for creature in self.wildlife.creatures:
            if creature.position.y > player_center.y:
                self.wildlife.draw_creature(creature, screen, area)
        screen.blits(foreground, doreturn=False)


