import ctypes
import sys
from functools import lru_cache

import pygame

from load_image import ROOT


TARGET_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0)
ALPHA_MASKS = (*TARGET_MASKS[:3], 0xFF000000)
PF_AVX2_INSTRUCTIONS_AVAILABLE = 40


def apply_kernel(kernel, screen, mask):
    width, height = screen.get_size()
    if (mask.get_size() != (width, height) or width % 4 or
            screen.get_masks() != TARGET_MASKS or mask.get_masks() != ALPHA_MASKS or
            screen.get_pitch() != width * 4 or mask.get_pitch() != width * 4 or
            screen.get_clip() != screen.get_rect()):
        return False

    with memoryview(screen.get_view("0")) as destination, memoryview(mask.get_view("0")) as source:
        kernel(
            ctypes.addressof(ctypes.c_ubyte.from_buffer(destination)),
            ctypes.addressof(ctypes.c_ubyte.from_buffer(source)),
            width * height,
        )
    return True


def verify_kernel(kernel):
    # Check SDL's blend rounding for every alpha before selecting the fast path.
    width, height = 256, 32
    rgb = bytes((x * 3 + y * 11 + channel * 53) % 256
                for y in range(height) for x in range(width) for channel in range(3))
    rgba = bytes((x if channel == 3 else (x * 7 + y * 13 + channel * 21) % 256)
                 for y in range(height) for x in range(width) for channel in range(4))
    screen = pygame.image.frombytes(rgb, (width, height), "RGB").convert()
    mask = pygame.image.frombytes(rgba, (width, height), "RGBA").convert_alpha()
    expected = screen.copy()
    expected.blit(mask, (0, 0), special_flags=pygame.BLEND_ALPHA_SDL2)
    if not apply_kernel(kernel, screen, mask):
        return False
    return pygame.image.tobytes(screen, "RGB") == pygame.image.tobytes(expected, "RGB")


@lru_cache(maxsize=3)
def load_library(name="axeman_lighting"):
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        return None
    try:
        return ctypes.CDLL(str(ROOT / "native" / f"{name}.dll"))
    except OSError:
        return None


@lru_cache(maxsize=1)
def load_kernel():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        return None
    supports_avx2 = ctypes.windll.kernel32.IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE)
    names = ("axeman_lighting_avx2", "axeman_lighting") if supports_avx2 else ("axeman_lighting",)
    for name in names:
        library = load_library(name)
        kernel = getattr(library, "axeman_shade", None)
        if kernel is not None:
            kernel.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)
            kernel.restype = None
            if verify_kernel(kernel):
                return kernel
    return None
