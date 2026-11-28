import sqlite3

import pygame

from audio import sound
from final_screen import Final, Scores
from fire import Fire
from fps_display import FpsDisplay
from load_image import RENDER_SIZE, ROOT, WORLD_SIZE, atlas_page, load_image, visible_animation_frame
from start_screen_and_cursor import Menu, draw_text, game_font
from survival import Round, foreground_canopy
from timer import format_time
from weather import Light


TITLE = "Axeman"
DEFAULT_NICKNAME = "Лесоруб"
ACTION_KEYS = {
    pygame.KSCAN_R: pygame.K_r,
    pygame.KSCAN_P: pygame.K_p,
    pygame.KSCAN_E: pygame.K_e,
}
SECONDARY_HOLD_MS = 425
FRAME_LIMITS = {60: 30, 30: 120, 120: 60}


class Game:
    def __init__(self):
        pygame.display.set_caption(TITLE)
        desktop_width, desktop_height = pygame.display.get_desktop_sizes()[0]
        width = min(RENDER_SIZE[0], int(desktop_width * 0.9), int(desktop_height * 0.85 * 16 / 9))
        self.window = pygame.display.set_mode((width, round(width * 9 / 16)), pygame.RESIZABLE)
        self.screen = pygame.Surface(WORLD_SIZE).convert()
        self.scene = pygame.Surface(RENDER_SIZE).convert()
        self.scaled_screen = None
        self.clock = pygame.time.Clock()
        self.fps_display = FpsDisplay()
        self.font = game_font(20)
        self.small = game_font(15)
        self.final = Final()
        self.scores = Scores()
        self.fire = Fire()
        self.light = Light()
        self.round = None
        self.menu = Menu()
        self.action_sound = sound("pickup")
        self.throw_sound = sound("throw")
        self.end_sound = sound("gg.mp3")
        self.fire_sound = sound("fire_loop")
        self.footstep_sound = sound("step")
        self.fire_mix = pygame.Vector2()
        if pygame.mixer.get_init():
            pygame.mixer.set_reserved(4)
            self.action_channel = pygame.mixer.Channel(0)
            self.end_channel = pygame.mixer.Channel(1)
            self.fire_channel = pygame.mixer.Channel(2)
            self.footstep_channel = pygame.mixer.Channel(3)
            self.action_channel.set_volume(0.65)
            self.end_channel.set_volume(0.75)
        else:
            self.action_channel = self.end_channel = self.fire_channel = self.footstep_channel = None
        self.state = "menu"
        self.dirty = True
        self.frame_limit = 60
        self.pressed_scans = set()
        self.secondary_pressed = None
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
        previous = self.state
        self.state = state
        self.dirty = True
        self.secondary_pressed = None
        if state == "playing" and previous != "playing":
            self.fps_display.reset()
        if state in ("menu", "final") and self.round:
            self.round.release_cached_world()
        if self.action_channel and state != "playing":
            self.action_channel.stop()
        if self.footstep_channel and state != "playing":
            self.footstep_channel.stop()
        if self.end_channel and state != "final":
            self.end_channel.stop()
        if self.fire_channel and self.fire_sound:
            if state == "playing" and previous == "paused":
                self.fire_channel.unpause()
            elif state == "playing":
                self.fire_mix.update(0, 0)
                self.fire_channel.set_volume(0)
                self.fire_channel.play(self.fire_sound, loops=-1)
            elif state == "paused":
                self.fire_channel.pause()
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
        if self.footstep_channel:
            self.footstep_channel.stop()
        if self.round:
            self.round.release_cached_world()
        self.round = Round(self.fire)
        if self.state == "playing":
            self.fps_display.reset()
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

    def primary_action(self):
        effect = self.throw_sound if self.round.player.carrying else self.action_sound
        if self.round.interact() and self.action_channel and effect:
            self.action_channel.play(effect)

    def secondary_action(self, control, pressed):
        if pressed:
            if self.secondary_pressed is None:
                self.secondary_pressed = (control, pygame.time.get_ticks())
        elif self.secondary_pressed and self.secondary_pressed[0] == control:
            _, started = self.secondary_pressed
            self.secondary_pressed = None
            held = pygame.time.get_ticks() - started >= SECONDARY_HOLD_MS
            if self.round.secondary(held) and self.action_channel and self.action_sound:
                self.action_channel.play(self.action_sound)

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

        if self.state == "playing":
            if event.type in (pygame.KEYDOWN, pygame.KEYUP) and ACTION_KEYS.get(scan, event.key) == pygame.K_e:
                self.secondary_action("key", event.type == pygame.KEYDOWN)
                return
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 3:
                self.secondary_action("mouse", event.type == pygame.MOUSEBUTTONDOWN)
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.primary_action()
                return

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

        if key == pygame.K_F8:
            self.frame_limit = FRAME_LIMITS[self.frame_limit]
            self.fps_display.reset()
        elif key == pygame.K_ESCAPE:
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
            self.primary_action()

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
        if self.round.footstep is not None and self.footstep_channel and self.footstep_sound:
            self.footstep_channel.set_volume(self.round.footstep)
            self.footstep_channel.play(self.footstep_sound)
        if self.fire_channel and self.fire_sound:
            player = self.round.player.position
            distance = player.distance_to(self.fire.CENTER)
            volume = max(0, 1 - distance / 950) * (.13 + .27 * self.round.scene_light) if self.round.heat > 0 else 0.0
            pan = max(-1, min(1, (self.fire.CENTER[0] - player.x) / 450))
            target = pygame.Vector2(volume * (1 - max(0, pan)), volume * (1 + min(0, pan)))
            self.fire_mix = self.fire_mix.lerp(target, min(1, dt * 8))
            self.fire_channel.set_volume(*self.fire_mix)
        if self.round.over:
            self.finish_round()

    def draw_round(self, target=None):
        scene = self.scene if target is None else target
        self.round.draw(scene)
        self.light.draw(scene, self.round.visible_light)
        view = self.round.view
        origin = view.topleft
        self.fire.draw_glow(scene, origin, self.round.visible_light if self.round.heat > 0 else 0)
        self.round.embers.draw(scene, origin, self.round.player.position, self.round.elapsed)
        self.round.wind.draw(scene, origin, self.fire.CENTER, self.round.elapsed, self.round.scene_light)
        self.round.landscape.draw_echoes(scene, view, self.round.elapsed)
        self.round.wildlife.draw_listening(
            scene, view, self.round.player.position, self.round.landscape, self.round.elapsed, self.round.listening,
        )
        pygame.draw.rect(scene, (32, 23, 19), (845, 14, 100, 32), border_radius=5)
        draw_text(scene, self.font, format_time(self.round.elapsed), (895, 17), center=True, max_width=94)
        self.fps_display.draw(scene)

        if self.state == "paused":
            pygame.draw.rect(scene, (32, 23, 19), (131, 117, 698, 290), border_radius=10)
            draw_text(scene, self.font, "Пауза", (480, 131), center=True)
            lines = (
                "Пробел / ЛКМ — подобрать ёлку в первую очередь, подбросить дрова.",
                "E / ПКМ — ветка под ногами, угольки, знаки, камни и приманки.",
                "Удерживай E / ПКМ — запас дров, силок или приглушение огня.",
                "Следопыт идёт на шум. Крадись на Ctrl.",
                "Падальщик замечает добычу. Пустые руки его не интересуют.",
                "Страж держится у каменного знака. Обойди его стороной.",
                "P — продолжить    Esc — в меню",
            )
            for index, line in enumerate(lines):
                draw_text(scene, self.small, line, (480, 174 + index * 30), center=True, max_width=642)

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

    def present_round(self):
        window = pygame.display.get_surface()
        if window.get_size() == RENDER_SIZE and window.get_masks() == self.scene.get_masks():
            self.draw_round(window)
            pygame.display.flip()
        else:
            self.draw_round()
            self.present()

    def run(self):
        while True:
            dt = self.clock.tick(self.frame_limit if self.state == 'playing' else 24) / 1000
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
                    self.present()
                elif self.state == "final":
                    self.final.draw(self.screen, self.round.elapsed, self.results, self.save_failed)
                    self.present()
                else:
                    self.present_round()
                    if self.state == "playing":
                        self.fps_display.frame_presented()
                self.dirty = False


def main():
    pygame.mixer.pre_init(44100, -16, 2, 1024)
    pygame.init()
    try:
        Game().run()
    finally:
        load_image.cache_clear()
        atlas_page.cache_clear()
        visible_animation_frame.cache_clear()
        foreground_canopy.cache_clear()
        pygame.quit()


if __name__ == "__main__":
    main()
