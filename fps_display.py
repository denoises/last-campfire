import time

import pygame


class FpsDisplay:
    SAMPLE_SECONDS = .5

    def __init__(self):
        self.font = pygame.font.Font(None, 21)
        self.panel = pygame.Surface((91, 29)).convert()
        self.reset()

    def reset(self, now=None):
        self.started = time.perf_counter() if now is None else now
        self.frames = 0
        self.fps = None
        self.redraw()

    def frame_presented(self, now=None):
        now = time.perf_counter() if now is None else now
        self.frames += 1
        elapsed = now - self.started
        if elapsed < self.SAMPLE_SECONDS:
            return
        fps = round(self.frames / elapsed)
        self.started = now
        self.frames = 0
        if self.fps != fps:
            self.fps = fps
            self.redraw()

    def redraw(self):
        self.panel.fill((32, 23, 19))
        value = "–" if self.fps is None else str(self.fps)
        text = self.font.render(f"{value} FPS", True, (246, 233, 216))
        self.panel.blit(text, text.get_rect(center=self.panel.get_rect().center))

    def draw(self, screen):
        screen.blit(self.panel, (15, 15))
