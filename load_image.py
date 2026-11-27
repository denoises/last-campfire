from functools import lru_cache
from pathlib import Path
from weakref import WeakMethod

import pygame


ROOT = Path(__file__).resolve().parent
WORLD_SIZE = (1920, 1080)
RENDER_DIVISOR = 2
RENDER_SIZE = tuple(dimension // RENDER_DIVISOR for dimension in WORLD_SIZE)
LOW_RES = Path("image/low_settings")


def cache_owner_method(method, size):
    reference = WeakMethod(method)

    @lru_cache(maxsize=size)
    def cached(*args):
        return reference()(*args)

    return cached


@lru_cache(maxsize=128)
def load_image(path, size=None, *, alpha=True):
    image = pygame.image.load(ROOT / path)
    image = image.convert_alpha() if alpha else image.convert()
    return pygame.transform.scale(image, size) if size and image.get_size() != size else image
