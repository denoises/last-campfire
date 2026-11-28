from functools import lru_cache
from pathlib import Path
from weakref import WeakMethod

import pygame


ROOT = Path(__file__).resolve().parent
WORLD_SIZE = (1920, 1080)
RENDER_DIVISOR = 2
RENDER_SIZE = tuple(dimension // RENDER_DIVISOR for dimension in WORLD_SIZE)
LOW_RES = Path("image/low_settings")
ATLAS_PATH = Path("image/animation_atlases")
ATLAS_PAGE_SIZE = 5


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


@lru_cache(maxsize=20)
def atlas_page(group, direction, page):
    file = ROOT / ATLAS_PATH / group / direction / f"{page}.png"
    if not file.is_file():
        return None
    return pygame.image.load(file).convert_alpha()


def animation_frame(group, direction, slot, size, source):
    page, index = divmod(slot, ATLAS_PAGE_SIZE)
    atlas = atlas_page(group, direction, page)
    if atlas is None:
        return load_image(source, size)
    width, height = size
    return atlas.subsurface((index * width, 0, width, height))


def visible_frame(image):
    bounds = image.get_bounding_rect()
    return image.subsurface(bounds), bounds.topleft


@lru_cache(maxsize=64)
def visible_animation_frame(group, direction, slot, size, source):
    return visible_frame(animation_frame(group, direction, slot, size, source))
