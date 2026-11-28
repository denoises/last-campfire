from array import array
import ctypes
from itertools import chain

import pygame

from native_lighting import load_library


class NativeScenePlanner:
    MAX_PATCHES = 128
    MAX_ITEMS = 640
    FULL_REDRAW = -2

    def __init__(self, plan):
        self.plan = plan
        self.patches = (ctypes.c_int * (self.MAX_PATCHES * 4))()
        self.indices = (ctypes.c_uint16 * (self.MAX_PATCHES * self.MAX_ITEMS))()
        self.counts = (ctypes.c_uint * self.MAX_PATCHES)()

    @classmethod
    def create(cls):
        library = load_library("axeman_scene")
        plan = getattr(library, "axeman_scene_plan", None)
        if plan is None:
            return None
        plan.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int,
                         ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
                         ctypes.c_void_p, ctypes.c_void_p)
        plan.restype = ctypes.c_int
        return cls(plan)

    def arrange(self, dirty, bounds, items):
        total = len(items)
        if bounds.topleft != (0, 0) or total > self.MAX_ITEMS:
            return None
        rectangles = array("i", chain.from_iterable(dirty))
        destinations = array("i", chain.from_iterable(item[1] for item in items))
        count = self.plan(rectangles.buffer_info()[0], len(dirty), bounds.width, bounds.height,
                          destinations.buffer_info()[0], total, self.patches, self.MAX_PATCHES,
                          self.indices, self.counts)
        if count == self.FULL_REDRAW:
            return False
        if count < 0:
            return None
        return [
            (
                pygame.Rect(*self.patches[patch * 4:patch * 4 + 4]),
                [items[index] for index in self.indices[patch * total:patch * total + self.counts[patch]]],
            )
            for patch in range(count)
        ]
