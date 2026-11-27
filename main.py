import math
import random
import sqlite3

import pygame

from final_screen import Final, Scores
from fire import Fire
from load_image import ROOT, WORLD_SIZE, load_image, load_sound
from map_generate import Board, Forest
from person import Person
from start_screen_and_cursor import Menu, draw_text, game_font
from timer import format_time
from weather import Light


TITLE = "Последний костёр"
DEFAULT_NICKNAME = "Лесоруб"


class Round:
    MAX_HEAT = 1000
    HEAT_LOSS = 30
    FUEL_HEAT = 150

    def __init__(self, fire):
        seed = random.getrandbits(64)
        self.board = Board(seed)
        self.fire = fire
        self.forest = Forest(seed)
        self.player = Person((1005, 735))
        self.camera = self.player.position.copy()
        self.heat = self.MAX_HEAT
        self.elapsed = 0.0
        self.pending_tree = None

    def interact(self):
        if self.player.action:
            return False

        if self.player.carrying:
            if not self.fire.can_refuel(self.player.position):
                return False
            self.player.start_action("throw", pygame.Vector2(self.fire.CENTER))
            self.heat = min(self.MAX_HEAT, self.heat + self.FUEL_HEAT)
        else:
            tree = self.forest.nearby_tree(self.player.position)
            if tree is None:
                return False
            self.pending_tree = tree
            self.player.start_action("take", pygame.Vector2(tree.base))
        return True

    def update(self, dt, movement):
        dt = min(dt, self.heat / self.HEAT_LOSS)
        self.elapsed += dt
        self.heat = max(0.0, self.heat - dt * self.HEAT_LOSS)
        self.player.update(dt, movement, self.fire)
        self.camera += (self.player.position - self.camera) * (1 - math.exp(-dt * 7))
        if self.pending_tree is not None and self.player.carrying:
            self.forest.remove(self.pending_tree)
            self.pending_tree = None

    def draw(self, screen):
        area = screen.get_rect()
        area.center = (round(self.camera.x), round(self.camera.y))
        origin = area.topleft
        self.board.draw(screen, area)
        if self.fire.RECT.colliderect(area):
            self.fire.draw(screen, self.elapsed, origin)
        trees = sorted(self.forest.trees_in(area, canopy=True), key=lambda tree: tree.base[1])
        foreground = []
        background = []
        for tree in trees:
            layers = foreground if tree.base[1] > self.player.position.y else background
            layers.append((tree.image, tree.rect.move(-area.x, -area.y)))
        screen.blits(background, doreturn=False)
        self.player.draw(screen, origin)
        screen.blits(foreground, doreturn=False)


class Game:
    def __init__(self):
        pygame.display.set_caption(TITLE)
        desktop_width, desktop_height = pygame.display.get_desktop_sizes()[0]
        width = min(1280, int(desktop_width * 0.9), int(desktop_height * 0.85 * 16 / 9))
        self.window = pygame.display.set_mode((width, round(width * 9 / 16)), pygame.RESIZABLE)
        self.screen = pygame.Surface(WORLD_SIZE).convert()
        self.scaled_screen = None
        self.clock = pygame.time.Clock()
        self.font = game_font(40)
        self.small = game_font(30)
        self.final = Final()
        self.scores = Scores()
        self.fire = Fire()
        self.light = Light()
        self.round = Round(self.fire)
        self.menu = Menu()
        self.first_round = True
        self.action_sound = load_sound("take-throw.mp3")
        self.end_sound = load_sound("gg.mp3")
        if pygame.mixer.get_init():
            pygame.mixer.set_reserved(2)
            self.action_channel = pygame.mixer.Channel(0)
            self.end_channel = pygame.mixer.Channel(1)
            self.action_channel.set_volume(0.65)
            self.end_channel.set_volume(0.75)
        else:
            self.action_channel = self.end_channel = None
        self.state = "menu"
        self.dirty = True
        try:
            self.nickname = (ROOT / "nickname.txt").read_text(encoding="utf-8-sig").strip()[:24]
        except (OSError, UnicodeError):
            self.nickname = ""

        pygame.key.start_text_input()
        if pygame.mixer.get_init():
            try:
                pygame.mixer.music.load(ROOT / "other" / "sounds" / "fon.mp3")
                pygame.mixer.music.set_volume(0.5)
                pygame.mixer.music.play(-1)
            except (OSError, pygame.error):
                pass

    def change_state(self, state):
        self.state = state
        self.dirty = True
        if self.action_channel and state != "playing":
            self.action_channel.stop()
        if self.end_channel and state != "final":
            self.end_channel.stop()
        if pygame.mixer.get_init():
            if state == "paused":
                pygame.mixer.music.pause()
            else:
                pygame.mixer.music.unpause()
            pygame.mixer.music.set_volume(0.22 if state == "final" else 0.45)
        if state == "menu":
            pygame.key.start_text_input()
        else:
            pygame.key.stop_text_input()

    def start_round(self):
        if self.action_channel:
            self.action_channel.stop()
        if not self.first_round:
            self.round = Round(self.fire)
        self.first_round = False
        self.change_state("playing")

    def finish_round(self):
        if self.end_channel and self.end_sound:
            self.end_channel.play(self.end_sound)
        self.save_failed = False
        try:
            self.results = self.scores.record(self.nickname.strip() or DEFAULT_NICKNAME, self.round.elapsed)
        except (OSError, sqlite3.Error):
            self.results = []
            self.save_failed = True
        self.change_state("final")

    def handle_event(self, event):
        if event.type in (pygame.WINDOWEXPOSED, pygame.WINDOWRESIZED, pygame.VIDEORESIZE):
            self.dirty = True

        if event.type == pygame.WINDOWFOCUSLOST and self.state == "playing":
            self.change_state("paused")

        if self.state == "menu" and event.type == pygame.TEXTINPUT:
            remaining = 24 - len(self.nickname)
            self.nickname += "".join(char for char in event.text if char.isprintable())[:remaining]
            self.dirty = True

        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_ESCAPE:
            self.change_state("menu")
        elif self.state == "menu":
            if event.key == pygame.K_RETURN:
                self.start_round()
            elif event.key == pygame.K_BACKSPACE:
                self.nickname = self.nickname[:-1]
                self.dirty = True
        elif event.key == pygame.K_r or (self.state == "final" and event.key == pygame.K_RETURN):
            self.start_round()
        elif event.key == pygame.K_p:
            if self.state == "playing":
                self.change_state("paused")
            elif self.state == "paused":
                self.change_state("playing")
        elif event.key == pygame.K_SPACE and self.state == "playing":
            if self.round.interact() and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)

    def update(self, dt):
        keys = pygame.key.get_pressed()
        movement = pygame.Vector2(
            int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a]),
            int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(keys[pygame.K_UP] or keys[pygame.K_w]),
        )
        self.round.update(dt, movement)
        if self.round.heat <= 0:
            self.finish_round()

    def draw_round(self):
        self.round.draw(self.screen)
        self.light.draw(self.screen, self.round.heat / Round.MAX_HEAT)
        pygame.draw.rect(self.screen, (32, 23, 19), (1690, 29, 200, 64), border_radius=10)
        draw_text(self.screen, self.font, format_time(self.round.elapsed), (1790, 35), center=True)

        if self.state == "paused":
            pygame.draw.rect(self.screen, (32, 23, 19), (640, 424, 640, 210), border_radius=16)
            draw_text(self.screen, self.font, "Пауза", (960, 474), center=True)
            draw_text(self.screen, self.small, "P: продолжить    Esc: в меню", (960, 553), center=True)

    def present(self):
        self.window = pygame.display.get_surface()
        width, height = self.window.get_size()
        ratio = min(width / WORLD_SIZE[0], height / WORLD_SIZE[1])
        size = (max(1, round(WORLD_SIZE[0] * ratio)), max(1, round(WORLD_SIZE[1] * ratio)))
        if size == WORLD_SIZE:
            frame = self.screen
        else:
            if self.scaled_screen is None or self.scaled_screen.get_size() != size:
                self.scaled_screen = pygame.Surface(size).convert(self.screen)
            frame = pygame.transform.scale(self.screen, size, self.scaled_screen)
        if size != (width, height):
            self.window.fill((0, 0, 0))
        self.window.blit(frame, ((width - size[0]) // 2, (height - size[1]) // 2))
        pygame.display.flip()

    def run(self):
        while True:
            dt = self.clock.tick(60) / 1000
            previous_round = self.round
            was_playing = self.state == "playing"
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                self.handle_event(event)

            if self.state == "playing":
                dt = dt if was_playing and previous_round is self.round else 0
                self.update(dt)
                self.dirty = True
            if self.dirty:
                if self.state == "menu":
                    self.menu.draw(self.screen, self.nickname)
                elif self.state == "final":
                    self.final.draw(self.screen, self.round.elapsed, self.results, self.save_failed)
                else:
                    self.draw_round()
                self.present()
                self.dirty = False


def main():
    pygame.mixer.pre_init(44100, -16, 2, 1024)
    pygame.init()
    try:
        Game().run()
    finally:
        load_image.cache_clear()
        pygame.quit()


if __name__ == "__main__":
    main()
