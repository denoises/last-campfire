import math
import random
from functools import lru_cache

import pygame

from camp import Camp
from embers import Embers
from forest_rules import BOG, Landscape
from load_image import RENDER_DIVISOR, WORLD_SIZE
from map_generate import CHUNK_SIZE, Board, Forest, chunk_positions
from person import Person
from props import sprite
from scene_cache import BlitList, SceneryCache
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
        self.scenery = SceneryCache()
        self.scenery_region = None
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

    def secondary(self, held):
        if self.player.action:
            return False
        position = self.player.position
        near_fire = self.fire.can_refuel(position)
        if held:
            if self.player.carrying:
                return self.tend_supply()
            stock = pygame.Vector2(self.fire.CENTER) + self.camp.STOCK_OFFSET
            if near_fire and self.camp.reserve and position.distance_squared_to(stock) <= 64 ** 2:
                return self.tend_supply()
            return self.bank_fire()
        if near_fire or self.embers.holding(self.elapsed):
            return self.handle_ember()
        return self.investigate() or self.handle_ember() or self.cast_decoy()

    def release_cached_world(self):
        self.scenery.clear()
        self.scenery_region = None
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
            self.scenery.forget(chunk_positions(self.pending_tree.rect))
            self.scenery_region = None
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

    def scenery_layers(self, area):
        layers = []
        for tree in self.forest.trees_in(area, canopy=True):
            x, y = tree.draw_offset
            destination = ((tree.rect.x - area.x) // RENDER_DIVISOR + x,
                           (tree.rect.y - area.y) // RENDER_DIVISOR + y)
            layers.append((tree.base[1], tree.image, tree.image.get_rect(topleft=destination), tree))
        for item in self.landscape.visible_finds(area.inflate(120, 120)):
            if item.kind == "cairn":
                landmark = sprite("cairn")
                point = Landscape.screen_point(item.position, area)
                layers.append((item.position[1], landmark, landmark.get_rect(midbottom=point), None))
        layers.sort(key=lambda layer: layer[0])
        return layers

    def build_scenery(self, key, ground):
        x, y = key
        area = pygame.Rect(x * CHUNK_SIZE, y * CHUNK_SIZE, CHUNK_SIZE, CHUNK_SIZE)
        image = ground.copy()
        image.blits(((sprite_image, rect) for _, sprite_image, rect, _ in self.scenery_layers(area)), doreturn=False)
        self.scenery.put(key, image)

    def view_layers(self, area, chunks):
        left, top = chunks[0][0]
        right, bottom = chunks[-1][0]
        region = pygame.Rect(left * CHUNK_SIZE, top * CHUNK_SIZE,
                             (right - left + 1) * CHUNK_SIZE, (bottom - top + 1) * CHUNK_SIZE)
        if region != self.scenery_region:
            self.scenery_region = region
            self.sorted_scenery = self.scenery_layers(region)
        x = (area.x - region.x) // RENDER_DIVISOR
        y = (area.y - region.y) // RENDER_DIVISOR
        visible = pygame.Rect(x, y, area.w // RENDER_DIVISOR, area.h // RENDER_DIVISOR)
        return [(depth, image, rect.move(-x, -y), tree)
                for depth, image, rect, tree in self.sorted_scenery if visible.colliderect(rect)]

    def draw(self, screen):
        area = self.view
        origin = area.topleft
        chunks = self.board.frame_chunks(area)
        ground = [(image, rect) for _, image, rect in chunks]
        scenery = []
        missing = None
        for key, image, rect in chunks:
            cached = self.scenery.get(key)
            if cached is None:
                if missing is None:
                    missing = (key, image)
            else:
                scenery.append((cached, rect))

        ground_items = BlitList()
        self.landscape.draw(ground_items, area, self.elapsed)
        self.camp.draw(ground_items, area, self.fire.CENTER)
        self.wildlife.draw_tracks(ground_items, area, self.elapsed)
        if self.fire.RECT.colliderect(area):
            self.fire.draw(ground_items, self.elapsed, origin, light=self.scene_light, lit=self.heat > 0)
        operations = ground_items.items.copy()
        dirty = [item[1] for item in operations]

        player_center = self.player.position
        body = pygame.Rect(round(player_center.x) - 36, round(player_center.y) - 104, 72, 104)
        layers = self.view_layers(area, chunks)
        actor_area = area.inflate(150, 150)
        actors = [(player_center.y, None)]
        actors.extend((creature.position.y, creature) for creature in self.wildlife.creatures
                      if actor_area.collidepoint(creature.position))
        actors.sort(key=lambda item: item[0])
        cursor = 0
        for depth, creature in (*actors, (math.inf, None)):
            while cursor < len(layers) and layers[cursor][0] <= depth:
                depth_y, image, destination, tree = layers[cursor]
                cursor += 1
                if tree is not None and depth_y > player_center.y and tree.rect.colliderect(body):
                    image = foreground_canopy(image)
                    dirty.append(destination)
                operations.append((image, destination))
                if tree is not None and tree.resin and player_center.distance_squared_to(tree.base) <= 380 ** 2:
                    x, y = Landscape.screen_point(tree.base, area)
                    mark = sprite("resin")
                    rect = mark.get_rect(midbottom=(x, y - 2))
                    operations.append((mark, rect))
                    dirty.append(rect)
            actor = BlitList()
            if creature is not None:
                self.wildlife.draw_creature(creature, actor, area)
            elif depth != math.inf:
                self.player.draw(actor, origin)
                if self.chill > 0:
                    x, y = Landscape.screen_point(player_center, area)
                    phase = self.elapsed * 2 % 1
                    actor.blit(self.breath(), (x + 7, y - 31 - round(phase * 9)))
            operations.extend(actor.items)
            dirty.extend(item[1] for item in actor.items)

        self.scenery.draw(screen, ground, scenery if missing is None else None, operations, dirty)
        if missing is not None:
            self.build_scenery(*missing)
        else:
            upcoming = next((key for key in self.board.prefetch_area if key not in self.scenery.chunks), None)
            if upcoming is not None:
                self.build_scenery(upcoming, self.board.chunk(*upcoming))

    @staticmethod
    @lru_cache(maxsize=1)
    def breath():
        image = pygame.Surface((5, 5), pygame.SRCALPHA).convert_alpha()
        pygame.draw.circle(image, (82, 95, 97), (2, 2), 2)
        return image
