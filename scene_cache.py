from collections import OrderedDict

import pygame


PATCH_SIZE = 64


class BlitList:
    """Record sprite blits, keeping their screen bounds for partial redraws."""

    def __init__(self):
        self.items = []

    def blit(self, image, destination, *, special_flags=0):
        point = destination.topleft if isinstance(destination, pygame.Rect) else destination
        self.items.append((image, image.get_rect(topleft=point), None, special_flags))


def repair_areas(rectangles, bounds):
    cells = {}
    for rect in rectangles:
        rect = rect.clip(bounds)
        if rect.w and rect.h:
            for y in range(rect.top // PATCH_SIZE, (rect.bottom - 1) // PATCH_SIZE + 1):
                cells.setdefault(y, set()).update(range(rect.left // PATCH_SIZE, (rect.right - 1) // PATCH_SIZE + 1))

    regions = []
    continued = {}
    for row in range(bounds.top // PATCH_SIZE, (bounds.bottom + PATCH_SIZE - 1) // PATCH_SIZE):
        columns = sorted(cells.get(row, ()))
        spans = []
        for x in columns:
            if spans and x == spans[-1][1]:
                spans[-1] = (spans[-1][0], x + 1)
            else:
                spans.append((x, x + 1))
        next_row = {}
        for left, right in spans:
            key = (left, right)
            if key in continued:
                rect = continued[key]
                rect.h = min(bounds.bottom, (row + 1) * PATCH_SIZE) - rect.y
            else:
                rect = pygame.Rect(left * PATCH_SIZE, row * PATCH_SIZE,
                                   (right - left) * PATCH_SIZE, PATCH_SIZE).clip(bounds)
                regions.append(rect)
            next_row[key] = rect
        continued = next_row
    return regions


class SceneryCache:
    LIMIT = 20

    def __init__(self):
        self.chunks = OrderedDict()

    def clear(self):
        self.chunks.clear()

    def forget(self, chunks):
        for key in chunks:
            self.chunks.pop(key, None)

    def get(self, key):
        image = self.chunks.get(key)
        if image is not None:
            self.chunks.move_to_end(key)
        return image

    def put(self, key, image):
        self.chunks[key] = image
        if len(self.chunks) > self.LIMIT:
            self.chunks.popitem(last=False)

    def draw(self, screen, ground, scenery, operations, dirty):
        bounds = screen.get_clip()
        patches = repair_areas(dirty, bounds) if scenery is not None else ()
        area = sum(rect.w * rect.h for rect in patches)
        if scenery is None or area > bounds.w * bounds.h * .44:
            screen.blits(ground, doreturn=False)
            screen.blits(operations, doreturn=False)
            return

        screen.blits(scenery, doreturn=False)
        if not patches:
            return
        try:
            for patch in patches:
                screen.set_clip(patch)
                screen.blits((item for item in ground if patch.colliderect(item[1])), doreturn=False)
                screen.blits((item for item in operations if patch.colliderect(item[1])), doreturn=False)
        finally:
            screen.set_clip(bounds)
