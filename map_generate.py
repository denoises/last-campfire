import random
from dataclasses import dataclass

import pygame

from fire import Fire
from load_image import LOW_RES, WORLD_SIZE, load_image


class Board:
    def __init__(self):
        tile_size = 150
        tiles = tuple(
            load_image(LOW_RES / "new_ground" / f"ground{index:04d}.png", (tile_size, tile_size), alpha=False)
            for index in range(10)
        )
        self.surface = pygame.Surface(WORLD_SIZE).convert()
        width, height = WORLD_SIZE
        self.surface.blits(
            (random.choice(tiles), (x, y))
            for y in range(0, height, tile_size)
            for x in range(0, width, tile_size)
        )


@dataclass
class Tree:
    image: pygame.Surface
    rect: pygame.Rect
    base: tuple[int, int]


class Forest:
    PICKUP_RADIUS = 115
    BOUNDS = pygame.Rect(46, 62, WORLD_SIZE[0] - 92, WORLD_SIZE[1] - 108)

    def __init__(self):
        self.trees = []
        # Share a small set of scaled surfaces across all trees in a round.
        variants = tuple(
            load_image(LOW_RES / "tree" / f"el{index:04d}.png", (width, round(width * 1.3)))
            for index in range(1, 11)
            for width in (210, 235, 260)
        )
        for _ in range(random.randint(70, 140)):
            while True:
                x = random.randrange(self.BOUNDS.left, self.BOUNDS.right)
                y = random.randrange(self.BOUNDS.top, self.BOUNDS.bottom)
                if (x - Fire.CENTER[0]) ** 2 + (y - Fire.CENTER[1]) ** 2 >= 260 ** 2:
                    break
            image = random.choice(variants)
            visible = image.get_bounding_rect(min_alpha=30)
            rect = image.get_rect(topleft=(x - visible.centerx, y - visible.bottom))
            self.trees.append(Tree(image, rect, (x, y)))
        self.trees.sort(key=lambda tree: tree.base[1])

    def nearby_tree(self, position):
        tree = min(
            self.trees,
            key=lambda tree: position.distance_squared_to(tree.base),
            default=None,
        )
        if tree and position.distance_squared_to(tree.base) <= self.PICKUP_RADIUS ** 2:
            return tree
        return None
