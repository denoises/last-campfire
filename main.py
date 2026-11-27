import math
import random
import sqlite3
from functools import lru_cache

import pygame

from embers import Embers
from final_screen import Final, Scores
from fire import Fire
from forest_rules import BOG, Landscape
from load_image import RENDER_DIVISOR, RENDER_SIZE, ROOT, WORLD_SIZE, load_image, load_sound
from map_generate import Board, Forest
from person import Person
from start_screen_and_cursor import Menu, draw_text, game_font
from timer import format_time
from weather import Light
from wildlife import Wildlife
from wind import Wind


TITLE = "Последний костёр"
DEFAULT_NICKNAME = "Лесоруб"
ACTION_KEYS = {
    pygame.KSCAN_R: pygame.K_r,
    pygame.KSCAN_P: pygame.K_p,
    pygame.KSCAN_E: pygame.K_e,
    pygame.KSCAN_F: pygame.K_f,
    pygame.KSCAN_Q: pygame.K_q,
}


@lru_cache(maxsize=30)
def foreground_canopy(image):
    canopy = image.copy()
    canopy.set_alpha(105)
    return canopy


class Round:
    MAX_HEAT = 1000
    HEAT_LOSS = 30
    def __init__(self, fire):
        seed = random.getrandbits(64)
        self.landscape = Landscape(seed)
        self.board = Board(seed, self.landscape)
        self.fire = fire
        self.forest = Forest(seed, self.landscape)
        self.player = Person((1005, 735))
        self.camera = self.player.position.copy()
        self.heat = self.MAX_HEAT
        self.elapsed = 0.0
        self.pending_tree = None
        self.pending_find = None
        self.carried_fuel = 0
        self.carried_damp = False
        self.dry_progress = 0.0
        self.soaked = 0.0
        self.stamina = 1.0
        self.exhausted = False
        self.stones = 0
        self.embers = Embers()
        self.wind = Wind(seed)
        self.wildlife = Wildlife(seed)

    def investigate(self):
        if self.player.action:
            return False
        position = self.player.position
        cairn = self.landscape.nearby(position, "cairn")
        if cairn:
            echoed = self.landscape.echo(cairn, self.elapsed)
            lit = self.embers.holding(self.elapsed) or self.embers.warms(cairn.position, self.elapsed)
            if lit and not self.player.carrying and cairn not in self.landscape.activated:
                self.pending_find = cairn
                self.player.start_action("take", pygame.Vector2(cairn.position))
                return True
            return echoed
        if self.stones < 3 and self.landscape.take_stone(position):
            self.stones += 1
            return True
        return False

    def cast_decoy(self):
        if self.player.action:
            return False
        if self.stones:
            self.stones -= 1
        elif self.player.carrying and 0 < self.carried_fuel <= self.landscape.BRANCH_FUEL:
            self.player.carrying = False
            self.carried_fuel = 0
            self.carried_damp = False
        else:
            return False
        facing = self.player.direction
        heading = pygame.Vector2(("right" in facing) - ("left" in facing),
                                 ("down" in facing) - ("up" in facing))
        self.wildlife.cast(self.player.position, heading.normalize(), self.elapsed)
        return True

    def on_contact(self, creature):
        self.heat = max(0, self.heat - (48 if creature == "scavenger" else 78))
        self.embers.held_until = 0.0
        if self.player.carrying and self.carried_fuel:
            self.landscape.drop_fuel(self.player.position, self.carried_fuel, self.carried_damp)
        self.player.carrying = False
        self.carried_fuel = 0
        self.carried_damp = False
        self.player.action = None
        self.pending_tree = self.pending_find = None

    def handle_ember(self):
        if self.player.action:
            return False
        position = self.player.position
        if self.embers.holding(self.elapsed):
            if self.fire.can_refuel(position):
                return False
            self.embers.place(position, self.elapsed)
        else:
            if self.heat < self.embers.COST + 30 or not self.fire.can_refuel(position):
                return False
            self.heat -= self.embers.COST
            self.embers.take(self.elapsed)
        return True

    def interact(self):
        if self.player.action:
            return False

        if self.player.carrying:
            if not self.fire.can_refuel(self.player.position):
                return False
            self.player.start_action("throw", pygame.Vector2(self.fire.CENTER))
            fuel = round(self.carried_fuel * 0.58) if self.carried_damp else self.carried_fuel
            self.heat = min(self.MAX_HEAT, self.heat + fuel)
            self.carried_fuel = 0
            self.carried_damp = False
        else:
            tree = self.forest.nearby_tree(self.player.position)
            branch = self.landscape.nearby(self.player.position, "branch", 84)
            position = self.player.position
            if branch and (tree is None or position.distance_squared_to(branch.position) < position.distance_squared_to(tree.base)):
                self.pending_find = branch
                target = branch.position
            elif tree is not None:
                self.pending_tree = tree
                target = tree.base
            else:
                return False
            self.player.start_action("take", pygame.Vector2(target))
        return True

    def update(self, dt, movement, sprint=False, crouch=False):
        direction, gust = self.wind.sample(self.elapsed)
        shielded = gust and self.wind.shielding(self.player.position, self.fire.CENTER, direction)
        heat_loss = self.HEAT_LOSS + (3 if shielded else 15) * gust
        remaining = self.heat / heat_loss
        dt = min(dt, remaining)
        self.elapsed += dt
        self.heat = 0.0 if dt >= remaining else self.heat - dt * heat_loss
        before = self.player.position.copy()
        terrain = self.landscape.terrain(before)
        self.soaked = 4.5 if terrain == BOG else max(0.0, self.soaked - dt)
        sprinting = sprint and not crouch and not self.exhausted and not self.player.carrying and terrain != BOG
        pace = terrain.speed * (0.88 if self.soaked else 1) * (0.58 if crouch else 1)
        self.player.update(dt, movement, self.fire, sprinting, pace)
        moved = self.player.position != before
        if moved:
            self.landscape.step(self.player.position, tuple(movement.normalize()), self.elapsed, quiet=crouch)
        stamina_change = -0.38 if sprinting and moved else 0.19 * terrain.recovery
        self.stamina = max(0, min(1, self.stamina + dt * stamina_change))
        if self.stamina == 0:
            self.exhausted = True
        elif self.stamina >= 0.35:
            self.exhausted = False
        self.camera += (self.player.position - self.camera) * (1 - math.exp(-dt * 7))
        self.embers.update(self.elapsed)
        if self.pending_tree is not None and self.player.carrying:
            self.carried_fuel = self.pending_tree.fuel
            self.carried_damp = self.landscape.terrain(self.pending_tree.base) == BOG
            if self.embers.warms(self.pending_tree.base, self.elapsed):
                self.carried_fuel += self.embers.FUEL_BONUS
            self.forest.remove(self.pending_tree)
            self.pending_tree = None
        if self.pending_find is not None and self.player.carrying:
            if self.pending_find.kind == "cairn":
                self.carried_fuel = self.landscape.CACHE_FUEL
                self.carried_damp = False
                self.landscape.activated.add(self.pending_find)
            else:
                self.carried_fuel = self.pending_find.fuel or self.landscape.BRANCH_FUEL
                self.carried_damp = self.pending_find.damp or self.landscape.terrain(self.pending_find.position) == BOG
                self.landscape.collect(self.pending_find)
            self.pending_find = None
        if self.player.carrying and terrain == BOG:
            self.carried_damp = True
        drying = self.player.carrying and self.carried_damp and self.fire.can_refuel(self.player.position)
        self.dry_progress = self.dry_progress + dt if drying else 0.0
        if self.dry_progress >= 2.4:
            self.carried_damp = False
        contact = self.wildlife.update(dt, self.elapsed, self.player.position, self.landscape, self.fire.CENTER,
                                       self.heat / self.MAX_HEAT, self.embers, moving=moved,
                                       sprinting=sprinting, crouched=crouch, burdened=self.player.carrying)
        if contact is not None:
            self.on_contact(contact)

    @property
    def view(self):
        area = pygame.Rect((0, 0), WORLD_SIZE)
        area.center = (round(self.camera.x / RENDER_DIVISOR) * RENDER_DIVISOR,
                       round(self.camera.y / RENDER_DIVISOR) * RENDER_DIVISOR)
        return area

    def draw(self, screen):
        area = self.view
        origin = area.topleft
        self.board.draw(screen, area)
        self.landscape.draw(screen, area, self.elapsed)
        self.wildlife.draw_tracks(screen, area, self.elapsed)
        if self.fire.RECT.colliderect(area):
            self.fire.draw(screen, self.elapsed, origin)
        trees = sorted(self.forest.trees_in(area, canopy=True), key=lambda tree: tree.base[1])
        foreground = []
        background = []
        player_center = self.player.position
        body = pygame.Rect(round(player_center.x) - 36, round(player_center.y) - 104, 72, 104)
        for tree in trees:
            in_front = tree.base[1] > player_center.y
            layers = foreground if in_front else background
            image = tree.image
            if in_front and tree.rect.colliderect(body):
                image = foreground_canopy(image)
            layers.append((image, ((tree.rect.x - area.x) // RENDER_DIVISOR,
                                   (tree.rect.y - area.y) // RENDER_DIVISOR)))
        screen.blits(background, doreturn=False)
        for creature in self.wildlife.creatures:
            if creature.position.y <= player_center.y:
                self.wildlife.draw_creature(creature, screen, area)
        self.player.draw(screen, origin)
        for creature in self.wildlife.creatures:
            if creature.position.y > player_center.y:
                self.wildlife.draw_creature(creature, screen, area)
        screen.blits(foreground, doreturn=False)


class Game:
    def __init__(self):
        pygame.display.set_caption(TITLE)
        desktop_width, desktop_height = pygame.display.get_desktop_sizes()[0]
        width = min(1280, int(desktop_width * 0.9), int(desktop_height * 0.85 * 16 / 9))
        self.window = pygame.display.set_mode((width, round(width * 9 / 16)), pygame.RESIZABLE)
        self.screen = pygame.Surface(WORLD_SIZE).convert()
        self.scene = pygame.Surface(RENDER_SIZE).convert()
        self.scaled_screen = None
        self.clock = pygame.time.Clock()
        self.font = game_font(20)
        self.small = game_font(15)
        self.final = Final()
        self.scores = Scores()
        self.fire = Fire()
        self.light = Light()
        self.round = None
        self.menu = Menu()
        self.action_sound = load_sound("take-throw.mp3")
        self.end_sound = load_sound("gg.mp3")
        self.fire_sound = load_sound("fire.mp3")
        if pygame.mixer.get_init():
            pygame.mixer.set_reserved(3)
            self.action_channel = pygame.mixer.Channel(0)
            self.end_channel = pygame.mixer.Channel(1)
            self.fire_channel = pygame.mixer.Channel(2)
            self.action_channel.set_volume(0.65)
            self.end_channel.set_volume(0.75)
        else:
            self.action_channel = self.end_channel = self.fire_channel = None
        self.state = "menu"
        self.dirty = True
        self.pressed_scans = set()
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
        if self.fire_channel and self.fire_sound:
            if state == "playing":
                self.fire_channel.set_volume(0)
                self.fire_channel.play(self.fire_sound, loops=-1)
            else:
                self.fire_channel.stop()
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
        self.round = Round(self.fire)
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

        if event.type == pygame.WINDOWFOCUSLOST:
            self.pressed_scans.clear()
            if self.state == "playing":
                self.change_state("paused")

        scan = getattr(event, "scancode", None)
        if event.type == pygame.KEYUP:
            self.pressed_scans.discard(scan)
        elif event.type == pygame.KEYDOWN and scan is not None:
            self.pressed_scans.add(scan)

        if self.state == "menu" and event.type == pygame.TEXTINPUT:
            remaining = 24 - len(self.nickname)
            self.nickname += "".join(char for char in event.text if char.isprintable())[:remaining]
            self.dirty = True

        if self.state == "menu" and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            viewport = self.viewport(pygame.display.get_surface())
            if viewport.collidepoint(event.pos):
                x = (event.pos[0] - viewport.x) * WORLD_SIZE[0] / viewport.width
                y = (event.pos[1] - viewport.y) * WORLD_SIZE[1] / viewport.height
                if self.menu.START.collidepoint(x, y):
                    self.start_round()
        if event.type != pygame.KEYDOWN:
            return
        key = ACTION_KEYS.get(scan, event.key)

        if key == pygame.K_ESCAPE:
            self.change_state("menu")
        elif self.state == "menu":
            if key == pygame.K_RETURN:
                self.start_round()
            elif key == pygame.K_BACKSPACE:
                self.nickname = self.nickname[:-1]
                self.dirty = True
        elif key == pygame.K_r or (self.state == "final" and key == pygame.K_RETURN):
            self.start_round()
        elif key == pygame.K_p:
            if self.state == "playing":
                self.change_state("paused")
            elif self.state == "paused":
                self.change_state("playing")
        elif key == pygame.K_SPACE and self.state == "playing":
            if self.round.interact() and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)
        elif key == pygame.K_e and self.state == "playing":
            if self.round.handle_ember() and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)
        elif key == pygame.K_f and self.state == "playing":
            if self.round.investigate() and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)
        elif key == pygame.K_q and self.state == "playing":
            if self.round.cast_decoy() and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)

    def update(self, dt):
        keys = pygame.key.get_pressed()
        scans = self.pressed_scans
        movement = pygame.Vector2(
            int(keys[pygame.K_RIGHT] or pygame.KSCAN_D in scans) - int(keys[pygame.K_LEFT] or pygame.KSCAN_A in scans),
            int(keys[pygame.K_DOWN] or pygame.KSCAN_S in scans) - int(keys[pygame.K_UP] or pygame.KSCAN_W in scans),
        )
        sprint = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        crouch = keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]
        self.round.update(dt, movement, sprint, crouch)
        if self.fire_channel and self.fire_sound:
            player = self.round.player.position
            distance = player.distance_to(self.fire.CENTER)
            volume = max(0, 1 - distance / 950) * (0.18 + 0.22 * self.round.heat / Round.MAX_HEAT)
            pan = max(-1, min(1, (self.fire.CENTER[0] - player.x) / 450))
            self.fire_channel.set_volume(volume * (1 - max(0, pan)), volume * (1 + min(0, pan)))
        if self.round.heat <= 0:
            self.finish_round()

    def draw_round(self):
        self.round.draw(self.scene)
        self.light.draw(self.scene, self.round.heat / Round.MAX_HEAT)
        origin = self.round.view.topleft
        self.fire.draw_glow(self.scene, origin, self.round.heat / Round.MAX_HEAT)
        self.round.embers.draw(self.scene, origin, self.round.player.position, self.round.elapsed)
        self.round.wind.draw(self.scene, origin, self.fire.CENTER, self.round.elapsed, self.round.heat / Round.MAX_HEAT)
        self.round.landscape.draw_echoes(self.scene, self.round.view, self.round.elapsed)
        pygame.draw.rect(self.scene, (32, 23, 19), (845, 14, 100, 32), border_radius=5)
        draw_text(self.scene, self.font, format_time(self.round.elapsed), (895, 17), center=True)

        if self.state == "paused":
            pygame.draw.rect(self.scene, (32, 23, 19), (320, 212, 320, 105), border_radius=8)
            draw_text(self.scene, self.font, "Пауза", (480, 237), center=True)
            draw_text(self.scene, self.small, "P: продолжить    Esc: в меню", (480, 276), center=True)

    @staticmethod
    def viewport(window):
        width, height = window.get_size()
        ratio = min(width / WORLD_SIZE[0], height / WORLD_SIZE[1])
        viewport = pygame.Rect(0, 0, max(1, round(WORLD_SIZE[0] * ratio)), max(1, round(WORLD_SIZE[1] * ratio)))
        viewport.center = window.get_rect().center
        return viewport

    def present(self):
        self.window = pygame.display.get_surface()
        viewport = self.viewport(self.window)
        size = viewport.size
        source = self.screen if self.state in ('menu', 'final') else self.scene
        if size == source.get_size():
            frame = source
        else:
            if self.scaled_screen is None or self.scaled_screen.get_size() != size:
                self.scaled_screen = pygame.Surface(size).convert(self.screen)
            frame = pygame.transform.scale(source, size, self.scaled_screen)
        if size != self.window.get_size():
            self.window.fill((0, 0, 0))
        self.window.blit(frame, viewport)
        pygame.display.flip()

    def run(self):
        while True:
            dt = self.clock.tick(60 if self.state == 'playing' else 24) / 1000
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
        foreground_canopy.cache_clear()
        pygame.quit()


if __name__ == "__main__":
    main()
