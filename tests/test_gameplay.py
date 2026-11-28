import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import load_image
from build_windows import create_pages
from final_screen import Scores
from forest_rules import BOG, OPEN, STONES, THICKET, TRAIL, Find
from fps_display import FpsDisplay
from load_image import RENDER_SIZE
from main import Game, Round
from map_generate import CHUNK_PIXELS
from wildlife import Creature


class GameplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.game = Game()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        random.seed(40)
        self.round = Round(self.game.fire)
        self.round.wildlife.next_spawn = float("inf")
        self.near_fire = pygame.Vector2(990, 688)
        self.search_area = pygame.Rect(-2400, -2400, 5400, 5400)

    def test_adjacent_chunks_join_and_cache_is_bounded(self):
        board = self.round.board
        for x, y in ((-3, -2), (-1, 0), (0, 0), (7, 3)):
            area = pygame.Rect(x * CHUNK_PIXELS, y * CHUNK_PIXELS, 2 * CHUNK_PIXELS, 2 * CHUNK_PIXELS)
            combined = board.make_region(area)
            for dx in range(2):
                for dy in range(2):
                    assembled = combined.subsurface((dx * CHUNK_PIXELS, dy * CHUNK_PIXELS, CHUNK_PIXELS, CHUNK_PIXELS))
                    self.assertEqual(pygame.image.tobytes(board.chunk(x + dx, y + dy), "RGB"),
                                     pygame.image.tobytes(assembled, "RGB"))
        for x in range(45):
            board.chunk(x, 0)
        self.assertLessEqual(board.chunk.cache_info().currsize, 40)

    def test_cached_forest_matches_full_render(self):
        current = self.round
        screen = pygame.Surface(RENDER_SIZE).convert()
        current.camp.stash(150, True, "tree", False, 0)
        current.chill = 5
        current.landscape.step(current.player.position, (1, 0), 0)
        for offset, age in (((-45, 15), .4), ((35, -22), 1.2)):
            point = current.player.position + offset
            current.wildlife.creatures.append(Creature("stalker", point, point.copy(), pygame.Vector2(1, 0), age=age))
        current.draw(screen)
        full = pygame.image.tobytes(screen, "RGB")
        for _ in range(26):
            current.draw(screen)
        self.assertEqual(pygame.image.tobytes(screen, "RGB"), full)
        self.assertLessEqual(len(current.scenery.chunks), current.scenery.LIMIT)
        tree = next(current.forest.trees_in(current.view, canopy=True))
        current.pending_tree = tree
        current.player.carrying = True
        current.update(.02, pygame.Vector2())
        self.assertIn(tree.base, current.forest.removed)
        current.draw(screen)
        updated = pygame.image.tobytes(screen, "RGB")
        for _ in range(12):
            current.draw(screen)
        self.assertEqual(pygame.image.tobytes(screen, "RGB"), updated)

    def test_diagonal_assets_camera_and_campfire_collision(self):
        current = self.round
        screen = pygame.Surface(RENDER_SIZE)
        for x, y in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            movement = pygame.Vector2(x, y)
            for carrying in (False, True):
                current.player.carrying = carrying
                current.player.face(movement)
                for index in range(50):
                    current.player.walk_time = (index + .5) * current.player.STRIDE_LENGTH / 50
                    current.player.draw(screen)
        current.player.carrying = False
        current.player.position = self.near_fire.copy()
        current.update(.10, pygame.Vector2(0, -1))
        self.assertGreaterEqual(current.player.position.distance_to(current.fire.CENTER),
                                current.fire.SOLID_RADIUS - 1e-6)
        current.camera = current.player.position.copy()
        original_x = current.camera.x
        current.update(1 / 60, pygame.Vector2(1, 0))
        self.assertLess(original_x, current.camera.x)
        self.assertLess(current.camera.x, current.player.position.x)

    def test_ember_warms_fuel_and_burned_trees_stay_removed(self):
        current = self.round
        current.player.position = self.near_fire.copy()
        self.assertTrue(current.handle_ember())
        self.assertEqual(current.heat, current.MAX_HEAT - current.embers.COST)
        tree = next(tree for tree in current.forest.trees_in(self.search_area)
                    if current.landscape.terrain(tree.base) not in (BOG, STONES))
        current.player.position.update(tree.base)
        self.assertTrue(current.handle_ember())
        self.assertTrue(current.interact())
        self.assertFalse(current.interact())
        current.update(.25, pygame.Vector2())
        self.assertEqual(current.carried_fuel, tree.fuel)
        current.forest.chunk.cache_clear()
        self.assertFalse(any(item.base == tree.base for item in current.forest.trees_in(self.search_area)))
        current.player.position = self.near_fire.copy()
        self.assertTrue(current.interact())
        current.update(.25, pygame.Vector2())
        current.update(2.5, pygame.Vector2())
        self.assertTrue(current.embers.warms(tree.base, current.elapsed))

    def test_terrain_tradeoffs_and_drying(self):
        current = self.round
        sample = {}
        for x in range(-1500, 2200, 38):
            for y in range(-1500, 2200, 38):
                sample[current.landscape.terrain((x, y))] = (x, y)
        self.assertEqual(set(sample), {OPEN, TRAIL, THICKET, BOG, STONES})
        self.assertGreater(TRAIL.speed, THICKET.speed)
        self.assertGreater(STONES.speed, BOG.speed)
        current.player.position.update(sample[BOG])
        current.update(.05, pygame.Vector2(1, 0))
        self.assertGreater(current.soaked, 0)
        current.player.position = self.near_fire.copy()
        current.player.carrying = current.carried_damp = True
        current.update(2.5, pygame.Vector2())
        self.assertFalse(current.carried_damp)

    def test_wind_protection_and_cairn_cache(self):
        current = self.round
        current.elapsed = 19.5
        center = pygame.Vector2(current.fire.CENTER)
        direction, _ = current.wind.sample(current.elapsed)
        losses = []
        for side in (-1, 1):
            current.player.position = center + direction * side * 75
            current.heat = 900
            current.elapsed = 19.5
            current.update(.5, pygame.Vector2())
            losses.append(900 - current.heat)
        self.assertLess(losses[0], losses[1])
        cairn = next(item for item in current.landscape.visible_finds(self.search_area) if item.kind == "cairn")
        current.player.position.update(cairn.position)
        self.assertTrue(current.investigate())
        self.assertIsNone(current.pending_find)
        current.embers.take(current.elapsed)
        self.assertTrue(current.investigate())
        current.update(.25, pygame.Vector2())
        self.assertEqual(current.carried_fuel, current.landscape.CACHE_FUEL)
        self.assertIn(cairn, current.landscape.activated)

    def test_wildlife_wards_decoy_and_resource_recovery(self):
        current = self.round
        current.player.position.update(-1000, -1000)
        current.player.carrying = True
        current.carried_fuel = 213
        anchor = current.player.position + (11, 0)
        enemy = Creature("stalker", anchor.copy(), anchor.copy(), pygame.Vector2(-1, 0))
        current.wildlife.creatures.append(enemy)
        current.embers.take(current.elapsed)
        current.update(.05, pygame.Vector2())
        self.assertTrue(current.player.carrying)
        current.embers.held_until = 0
        enemy.position = anchor.copy()
        current.update(.05, pygame.Vector2())
        self.assertFalse(current.player.carrying)
        self.assertEqual(current.landscape.dropped[0].fuel, 213)
        self.assertTrue(current.secondary(False))
        current.update(.25, pygame.Vector2())
        self.assertEqual(current.carried_fuel, 213)
        current.stones = 1
        self.assertTrue(current.cast_decoy())
        self.assertEqual(current.stones, 0)
        self.assertIsNotNone(current.wildlife.lure)

    def test_sprinting_is_audible_and_decoys_redirect_pursuit(self):
        current = self.round
        current.player.position.update(-2300, -1700)
        position = current.player.position + (340, 0)
        enemy = Creature("stalker", position.copy(), position.copy(), pygame.Vector2(-1, 0))
        current.wildlife.creatures.append(enemy)
        current.update(.04, pygame.Vector2(0, 1), crouch=True)
        self.assertIsNone(enemy.focus)
        current.update(.04, pygame.Vector2(0, 1), sprint=True)
        self.assertIsNotNone(enemy.focus)
        current.stones = 1
        self.assertTrue(current.cast_decoy())
        current.update(.04, pygame.Vector2())
        self.assertEqual(enemy.focus, current.wildlife.lure)

    def test_first_stalker_notices_walking_before_the_fire_expires(self):
        current = self.round
        current.wildlife.next_spawn = 8
        current.player.position.update(1385, 635)
        current.elapsed = 8
        current.update(.01, pygame.Vector2(0, 1))
        stalker = current.wildlife.creatures[0]
        self.assertEqual(stalker.kind, "stalker")
        self.assertLess(stalker.position.distance_to(current.player.position), 360)
        stalker.position = current.player.position + (235, 0)
        current.update(.01, pygame.Vector2(0, 1))
        self.assertGreater(stalker.chase_until, current.elapsed)
        other = Creature("scavenger", stalker.position.copy(), stalker.home.copy(), pygame.Vector2(-1, 0))
        current.player.carrying = True
        current.wildlife.creatures.append(other)
        current.update(.01, pygame.Vector2(0, 1))
        self.assertEqual(other.chase_until, 0)

    def test_tree_takes_priority_over_closer_branch(self):
        current = self.round
        tree = next(current.forest.trees_in(self.search_area))
        current.player.position.update(tree.base[0] + 50, tree.base[1])
        branch = Find("branch", (round(current.player.position.x), round(current.player.position.y)))
        with patch.object(current.landscape, "nearby", return_value=branch):
            self.assertTrue(current.interact())
            self.assertIsNotNone(current.pending_tree)
            self.assertIsNone(current.pending_find)
            current.player.action = None
            current.pending_tree = None
            self.assertTrue(current.secondary(False))
            self.assertEqual(current.pending_find, branch)

    def test_darkness_deepens_at_edges_and_audio_loops_are_trimmed(self):
        scene = self.game.scene
        scene.fill((190, 190, 190))
        self.game.light.draw(scene, .20)
        self.assertLess(scene.get_at((5, 5)).r, scene.get_at(scene.get_rect().center).r)
        self.assertGreater(self.game.fire_sound.get_length(), 10)
        self.assertLess(self.game.fire_sound.get_length(), 12)
        self.assertLess(self.game.action_sound.get_length(), self.game.throw_sound.get_length())

    def test_physical_keys_and_frame_limit_toggle(self):
        game = self.game
        game.start_round()
        original = game.round.player.position.copy()
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=0, scancode=pygame.KSCAN_D))
        game.update(.04)
        self.assertGreater(game.round.player.position.x, original.x)
        game.handle_event(pygame.event.Event(pygame.KEYUP, key=0, scancode=pygame.KSCAN_D))
        after = game.round.player.position.copy()
        game.update(.04)
        self.assertEqual(game.round.player.position, after)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F8))
        self.assertEqual(game.frame_limit, 30)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F8))
        self.assertEqual(game.frame_limit, 120)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F8))
        self.assertEqual(game.frame_limit, 60)

    def test_fps_uses_presented_frames_instead_of_the_limit(self):
        badge = FpsDisplay()
        badge.reset(10)
        for frame in range(1, 29):
            badge.frame_presented(10 + frame / 56)
        self.assertEqual(badge.fps, 56)
        badge.reset(20)
        self.assertIsNone(badge.fps)

    def test_banked_coals_and_emergency_rekindling(self):
        current = self.round
        current.player.position = self.near_fire.copy()
        self.assertTrue(current.bank_fire())
        current.update(1, pygame.Vector2())
        self.assertGreater(current.heat, 970)
        self.assertLess(current.scene_light, .6)
        self.assertTrue(current.handle_ember())
        current.heat = 1
        current.update(.10, pygame.Vector2())
        self.assertEqual(current.heat, 0)
        self.assertFalse(current.over)
        current.update(.20, pygame.Vector2(1, 0))
        self.assertTrue(current.handle_ember())
        self.assertEqual(current.heat, current.camp.REKINDLE_HEAT)
        current.embers.take(current.elapsed)
        current.heat = 1
        current.update(.10, pygame.Vector2())
        self.assertTrue(current.over)

    def test_two_buttons_with_keyboard_or_mouse(self):
        game = self.game
        game.start_round()
        current = game.round
        current.player.position = self.near_fire.copy()
        with patch.object(pygame.time, "get_ticks", side_effect=(100, 190)):
            game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=0, scancode=pygame.KSCAN_E))
            game.handle_event(pygame.event.Event(pygame.KEYUP, key=0, scancode=pygame.KSCAN_E))
        self.assertTrue(current.embers.holding(current.elapsed))
        with patch.object(pygame.time, "get_ticks", side_effect=(250, 800)):
            game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3))
            game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=3))
        self.assertTrue(current.camp.banked)
        current.player.carrying = True
        current.carried_fuel = 120
        current.heat = 500
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
        self.assertEqual(current.heat, 620)

    def test_reserve_drying_and_resin_flare(self):
        current = self.round
        current.player.position = self.near_fire.copy()
        current.player.carrying = True
        current.carried_fuel, current.carried_damp, current.carried_resin = 180, True, True
        self.assertTrue(current.tend_supply())
        self.assertFalse(current.player.carrying)
        current.update(9.1, pygame.Vector2())
        self.assertTrue(current.tend_supply())
        self.assertEqual(current.carried_fuel, 180)
        self.assertFalse(current.carried_damp)
        self.assertTrue(current.carried_resin)
        self.assertTrue(current.interact())
        self.assertGreater(current.camp.flare_until, current.elapsed)

    def test_ember_recovery_keeps_expiry_and_snare_stops_creature(self):
        current = self.round
        current.player.position.update(-1400, -1600)
        current.embers.take(current.elapsed)
        self.assertTrue(current.handle_ember())
        original_expiry = current.embers.beacons[0].expires_at
        current.update(3, pygame.Vector2())
        self.assertTrue(current.handle_ember())
        self.assertTrue(current.handle_ember())
        self.assertEqual(current.embers.beacons[0].expires_at, original_expiry)
        current.embers.beacons.clear()
        current.player.carrying = True
        current.player.cargo = "branch"
        current.carried_fuel = current.landscape.BRANCH_FUEL
        self.assertTrue(current.tend_supply())
        self.assertFalse(current.player.carrying)
        origin = current.player.position + (10, 0)
        creature = Creature("stalker", origin.copy(), origin.copy(), pygame.Vector2(-1, 0))
        current.wildlife.creatures.append(creature)
        current.update(.05, pygame.Vector2())
        self.assertGreater(creature.trapped_until, current.elapsed)
        self.assertFalse(current.wildlife.snares)
        current.update(.7, pygame.Vector2(), crouch=True)
        self.assertGreaterEqual(current.listening, .62)

    def test_generated_atlas_matches_source_frames(self):
        source = load_image.ROOT / "image/low_settings/person/right up"
        originals = [source / f"right_up{number:04d}.png" for number in range(1, 14, 2)]
        size = (200, 200)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            create_pages(destination / load_image.ATLAS_PATH / "person" / "right up", originals, size)
            load_image.atlas_page.cache_clear()
            try:
                with patch.object(load_image, "ROOT", destination):
                    for slot, source_path in enumerate(originals):
                        actual = load_image.animation_frame("person", "right up", slot, size, source_path)
                        expected = pygame.transform.scale(pygame.image.load(source_path).convert_alpha(), size)
                        self.assertEqual(pygame.image.tobytes(actual, "RGBA"), pygame.image.tobytes(expected, "RGBA"))
            finally:
                load_image.atlas_page.cache_clear()

    def test_score_save_and_restart(self):
        game = self.game
        with tempfile.TemporaryDirectory() as directory:
            game.scores = Scores(Path(directory) / "scores.db")
            game.start_round()
            first = game.round
            game.round.heat = .001
            game.update(1)
            self.assertEqual(game.state, "final")
            self.assertFalse(game.save_failed)
            self.assertGreaterEqual(len(game.results), 1)
            game.start_round()
            self.assertIsNot(game.round, first)
            self.assertEqual(game.round.heat, Round.MAX_HEAT)
            self.assertEqual(game.round.elapsed, 0)
