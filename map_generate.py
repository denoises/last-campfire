import random
from dataclasses import dataclass
from functools import lru_cache

import pygame

from fire import Fire
from load_image import LOW_RES, RENDER_DIVISOR, load_image


TILE_SIZE = 150
CHUNK_SIZE = 600
TILE_PIXELS = TILE_SIZE // RENDER_DIVISOR
CHUNK_PIXELS = CHUNK_SIZE // RENDER_DIVISOR


def chunk_positions(area):
    for y in range(area.top // CHUNK_SIZE, (area.bottom - 1) // CHUNK_SIZE + 1):
        for x in range(area.left // CHUNK_SIZE, (area.right - 1) // CHUNK_SIZE + 1):
            yield x, y


class Board:
    def __init__(self, seed):
        self.seed = seed
        self.chunk = lru_cache(maxsize=40)(self.make_chunk)
        tiles = [
            load_image(LOW_RES / "new_ground" / f"ground{i:04d}.png", (TILE_PIXELS, TILE_PIXELS), alpha=False)
            for i in range(10)
        ]
        soil = tiles[5]
        self.base = {
            (x, y): pygame.transform.flip(soil, x, y)
            for y in (False, True) for x in (False, True)
        }
        # Fade each variant into the mirrored soil at the tile edges.
        mask = bytearray()
        for y in range(TILE_PIXELS):
            for x in range(TILE_PIXELS):
                edge = min(x, y, TILE_PIXELS - x - 1, TILE_PIXELS - y - 1)
                fade = min(1, edge / 14)
                mask.extend((255, 255, 255, round(255 * fade * fade * (3 - 2 * fade))))
        opacity = pygame.image.frombytes(bytes(mask), (TILE_PIXELS, TILE_PIXELS), "RGBA")
        self.details = [tile.convert_alpha() for tile in tiles]
        for tile in self.details:
            tile.blit(opacity, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    def make_chunk(self, cx, cy):
        rng = random.Random(hash((self.seed, cx, cy)))
        surface = pygame.Surface((CHUNK_PIXELS, CHUNK_PIXELS)).convert()
        for y in range(0, CHUNK_PIXELS, TILE_PIXELS):
            for x in range(0, CHUNK_PIXELS, TILE_PIXELS):
                surface.blit(self.base[(bool(x // TILE_PIXELS % 2), bool(y // TILE_PIXELS % 2))], (x, y))
                surface.blit(rng.choice(self.details), (x, y))
        return surface

    def draw(self, screen, area):
        screen.blits(
            (
                (self.chunk(x, y), (x * CHUNK_PIXELS - area.x // RENDER_DIVISOR, y * CHUNK_PIXELS - area.y // RENDER_DIVISOR))
                for x, y in chunk_positions(area)
            ),
            doreturn=False,
        )


@dataclass
class Tree:
    image: pygame.Surface
    rect: pygame.Rect
    base: tuple[int, int]
    fuel: int


class Forest:
    PICKUP_RADIUS = 115

    def __init__(self, seed):
        self.seed = seed
        self.chunk = lru_cache(maxsize=48)(self.make_chunk)
        self.removed = set()
        self.variants = []
        for i in range(1, 11):
            for width, fuel in ((210, 140), (235, 180), (260, 225)):
                image = load_image(LOW_RES / "tree" / f"el{i:04d}.png", (width // RENDER_DIVISOR, round(width * 1.3) // RENDER_DIVISOR))
                visible = image.get_bounding_rect(min_alpha=30)
                self.variants.append((image, visible.centerx * RENDER_DIVISOR, visible.bottom * RENDER_DIVISOR, fuel))

    def make_chunk(self, cx, cy):
        rng = random.Random(hash((self.seed, cx, cy, 1)))
        trees = []
        # One tree per cell leaves space between trunks across chunk boundaries.
        for y in range(0, CHUNK_SIZE, 100):
            for x in range(0, CHUNK_SIZE, 100):
                if rng.random() > 0.55:
                    continue
                base = (cx * CHUNK_SIZE + x + rng.randint(24, 76), cy * CHUNK_SIZE + y + rng.randint(24, 76))
                fire_x, fire_y = Fire.CENTER
                if (base[0] - fire_x) ** 2 + (base[1] - fire_y) ** 2 < 265 ** 2:
                    continue
                image, anchor_x, anchor_y, fuel = rng.choice(self.variants)
                rect = pygame.Rect(base[0] - anchor_x, base[1] - anchor_y, image.get_width() * RENDER_DIVISOR, image.get_height() * RENDER_DIVISOR)
                trees.append(Tree(image, rect, base, fuel))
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
