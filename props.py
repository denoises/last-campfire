from functools import lru_cache

import pygame

from load_image import load_image


NAMES = ("twig", "cairn", "stone", "logs", "snare", "ember", "resin", "tracks", "ripple")


@lru_cache(maxsize=56)
def sprite(name, *, angle=0, opacity=255, flip=False, width=None):
    sheet = load_image("image/forest_props.png")
    slot = sheet.subsurface((NAMES.index(name) * 48, 0, 48, 48))
    image = slot.subsurface(slot.get_bounding_rect())
    if width:
        size = (width, max(1, round(image.get_height() * width / image.get_width())))
        image = pygame.transform.smoothscale(image, size)
    if flip:
        image = pygame.transform.flip(image, True, False)
    if angle:
        image = pygame.transform.rotate(image, angle)
    if opacity < 255:
        image = image.copy()
        image.set_alpha(opacity)
    return image


def draw_prop(screen, image, position, *, grounded=False):
    rect = image.get_rect(midbottom=position) if grounded else image.get_rect(center=position)
    screen.blit(image, rect)
