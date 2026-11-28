import random
from collections import deque
from dataclasses import dataclass
from functools import lru_cache

import pygame

from fire import Fire
from forest_rules import BOG, STONES, THICKET, TRAIL
from load_image import LOW_RES, RENDER_DIVISOR, cache_owner_method, load_image, visible_frame
from props import draw_prop, sprite


TILE_SIZE = 150
CHUNK_SIZE = 600
TILE_PIXELS = TILE_SIZE // RENDER_DIVISOR
STAMP_PIXELS = TILE_PIXELS * 2
TREE_DENSITY = {TRAIL: 0.06, THICKET: 0.7, BOG: 0.2, STONES: 0.05}
CHUNK_PIXELS = CHUNK_SIZE // RENDER_DIVISOR


def chunk_positions(area):
    for y in range(area.top // CHUNK_SIZE, (area.bottom - 1) // CHUNK_SIZE + 1):
        for x in range(area.left // CHUNK_SIZE, (area.right - 1) // CHUNK_SIZE + 1):
            yield x, y


class Board:
    def __init__(self, seed, landscape):
        self.seed = seed
        self.landscape = landscape
        self.chunk = cache_owner_method(self.make_chunk, 40)
        self.prefetch_area = ()
        self.pending_chunks = deque()
        self.base, self.details, self.terrain_details, self.stone, self.ripple = self.make_textures()

    @staticmethod
    @lru_cache(maxsize=1)
    def make_textures():
        tiles = [
            load_image(LOW_RES / "new_ground" / f"ground{i:04d}.png", (STAMP_PIXELS, STAMP_PIXELS), alpha=False)
            for i in range(10)
        ]
        soil = pygame.transform.scale(tiles[5], (TILE_PIXELS, TILE_PIXELS))
        base = {
            (x, y): pygame.transform.flip(soil, x, y)
            for y in (False, True) for x in (False, True)
        }
        # Stagger overlapping patches in world space so there is no repeating tile edge.
        mask = bytearray()
        for y in range(STAMP_PIXELS):
            for x in range(STAMP_PIXELS):
                distance = ((x / (STAMP_PIXELS - 1) * 2 - 1) ** 2 + (y / (STAMP_PIXELS - 1) * 2 - 1) ** 2) ** 0.5
                fade = max(0, min(1, (1 - distance) / 0.53))
                mask.extend((255, 255, 255, round(255 * fade * fade * (3 - 2 * fade))))
        opacity = pygame.image.frombytes(bytes(mask), (STAMP_PIXELS, STAMP_PIXELS), "RGBA")
        details = [tile.convert_alpha() for tile in tiles]
        for tile in details:
            tile.blit(opacity, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        terrain_details = {}
        for terrain, color in ((BOG, (111, 151, 158)), (STONES, (171, 176, 156)),
                               (TRAIL, (232, 194, 145)), (THICKET, (157, 180, 127))):
            surfaces = [tile.copy() for tile in details]
            for tile in surfaces:
                if terrain in (TRAIL, STONES):
                    tile.fill((21, 18, 12), special_flags=pygame.BLEND_RGB_ADD)
                tile.fill(color, special_flags=pygame.BLEND_RGB_MULT)
            terrain_details[terrain] = surfaces
        stone = sprite("stone")
        ripple = sprite("ripple", opacity=125)
        return base, details, terrain_details, stone, ripple

    def make_chunk(self, cx, cy):
        return self.make_region(pygame.Rect(cx * CHUNK_PIXELS, cy * CHUNK_PIXELS, CHUNK_PIXELS, CHUNK_PIXELS))

    def make_region(self, area):
        surface = pygame.Surface(area.size).convert()
        for y in range(area.top // TILE_PIXELS, (area.bottom - 1) // TILE_PIXELS + 1):
            for x in range(area.left // TILE_PIXELS, (area.right - 1) // TILE_PIXELS + 1):
                surface.blit(self.base[(bool(x % 2), bool(y % 2))],
                             (x * TILE_PIXELS - area.x, y * TILE_PIXELS - area.y))
        spacing = TILE_PIXELS - 12
        radius = STAMP_PIXELS // 2
        margin = radius + 22
        for y in range((area.top - margin) // spacing, (area.bottom + margin) // spacing + 1):
            for x in range((area.left - margin) // spacing, (area.right + margin) // spacing + 1):
                rng = random.Random(hash((self.seed, x, y)))
                px = x * spacing + rng.randint(-21, 21)
                py = y * spacing + rng.randint(-21, 21)
                terrain = self.landscape.terrain((px * RENDER_DIVISOR, py * RENDER_DIVISOR))
                tiles = self.terrain_details.get(terrain, self.details)
                surface.blit(rng.choice(tiles), (px - radius - area.x, py - radius - area.y))
        spacing = 32
        for y in range((area.top - 20) // spacing, (area.bottom + 20) // spacing + 1):
            for x in range((area.left - 20) // spacing, (area.right + 20) // spacing + 1):
                seed = hash((self.seed, x, y, 81))
                px = x * spacing + seed % 13 - 6
                py = y * spacing + (seed // 13) % 13 - 6
                terrain = self.landscape.terrain((px * RENDER_DIVISOR, py * RENDER_DIVISOR))
                sx, sy = px - area.x, py - area.y
                if terrain == STONES:
                    draw_prop(surface, self.stone, (sx, sy))
                elif terrain == BOG and seed % 5 < 2:
                    draw_prop(surface, self.ripple, (sx, sy))
        return surface

    def frame_chunks(self, area):
        visible = tuple(chunk_positions(area))
        offsets = (area.x // RENDER_DIVISOR, area.y // RENDER_DIVISOR)
        chunks = [
            ((x, y), self.chunk(x, y), pygame.Rect(x * CHUNK_PIXELS - offsets[0], y * CHUNK_PIXELS - offsets[1],
                                                  CHUNK_PIXELS, CHUNK_PIXELS))
            for x, y in visible
        ]
        nearby = tuple(chunk_positions(area.inflate(280, 280)))
        if nearby != self.prefetch_area:
            pending = set(self.pending_chunks)
            known = set(self.prefetch_area) - pending
            self.pending_chunks = deque(tile for tile in nearby if tile not in known and tile not in visible)
            self.prefetch_area = nearby
        while self.pending_chunks:
            tile = self.pending_chunks.popleft()
            if tile not in visible:
                self.chunk(*tile)
                break
        return chunks


@dataclass
class Tree:
    image: pygame.Surface
    rect: pygame.Rect
    base: tuple[int, int]
    fuel: int
    resin: bool
    draw_offset: tuple[int, int] = (0, 0)


class Forest:
    PICKUP_RADIUS = 115

    def __init__(self, seed, landscape):
        self.seed = seed
        self.landscape = landscape
        self.chunk = cache_owner_method(self.make_chunk, 48)
        self.removed = set()
        self.variants = self.make_variants()

    @staticmethod
    @lru_cache(maxsize=1)
    def make_variants():
        variants = []
        for i in range(1, 11):
            for width, fuel in ((210, 140), (235, 180), (260, 225)):
                image = load_image(LOW_RES / "tree" / f"el{i:04d}.png", (width // RENDER_DIVISOR, round(width * 1.3) // RENDER_DIVISOR))
                visible = image.get_bounding_rect(min_alpha=30)
                cropped, offset = visible_frame(image)
                variants.append((cropped, offset, image.get_size(), visible.centerx * RENDER_DIVISOR,
                                 visible.bottom * RENDER_DIVISOR, fuel))
        return variants

    def make_chunk(self, cx, cy):
        rng = random.Random(hash((self.seed, cx, cy, 1)))
        trees = []
        # One tree per cell leaves space between trunks across chunk boundaries.
        for y in range(0, CHUNK_SIZE, 100):
            for x in range(0, CHUNK_SIZE, 100):
                base = (cx * CHUNK_SIZE + x + rng.randint(24, 76), cy * CHUNK_SIZE + y + rng.randint(24, 76))
                terrain = self.landscape.terrain(base)
                density = TREE_DENSITY.get(terrain, 0.35)
                if rng.random() > density:
                    continue
                fire_x, fire_y = Fire.CENTER
                if (base[0] - fire_x) ** 2 + (base[1] - fire_y) ** 2 < 265 ** 2:
                    continue
                image, offset, size, anchor_x, anchor_y, fuel = rng.choice(self.variants)
                rect = pygame.Rect(base[0] - anchor_x, base[1] - anchor_y,
                                   size[0] * RENDER_DIVISOR, size[1] * RENDER_DIVISOR)
                resin = hash((self.seed, base[0], base[1], 73)) % 14 == 0
                trees.append(Tree(image, rect, base, fuel, resin, offset))
        return trees

    def trees_in(self, area, *, canopy=False):
        scan = area.inflate(540, 700) if canopy else area
        for x, y in chunk_positions(scan):
            for tree in self.chunk(x, y):
                intersects = tree.rect.colliderect(area) if canopy else area.collidepoint(tree.base)
                if intersects and tree.base not in self.removed:
                    yield tree

    def nearby_tree(self, position):
        radius = self.PICKUP_RADIUS
        area = pygame.Rect(0, 0, 2 * radius + 3, 2 * radius + 3)
        area.center = (round(position.x), round(position.y))
        tree = min(self.trees_in(area), key=lambda item: position.distance_squared_to(item.base), default=None)
        if tree is not None and position.distance_squared_to(tree.base) <= radius ** 2:
            return tree
        return None

    def remove(self, tree):
        self.removed.add(tree.base)
