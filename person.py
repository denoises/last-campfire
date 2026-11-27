import pygame

from load_image import LOW_RES, RENDER_DIVISOR, animation_frame


class Person:
    SPEED = 300
    SPRINT_SPEED = 420
    SPRITE_SIZE = (400, 400)
    SPRITE_ANCHOR = (205, 235)
    STRIDE_LENGTH = 190
    ACTION_PERIOD = 0.24
    SPRITE_PIXELS = tuple(dimension // RENDER_DIVISOR for dimension in SPRITE_SIZE)
    WALK_FRAMES = tuple(range(1, 50, 2))
    ACTION_FRAMES = tuple(range(1, 11))

    def __init__(self, position):
        self.position = pygame.Vector2(position)
        self.direction = "down"
        self.carrying = False
        self.cargo = "tree"
        self.walk_time = 0.0
        self.action = None
        self.action_time = 0.0

    def face(self, offset, *, diagonal=True):
        horizontal = "right" if offset.x > 0 else "left"
        vertical = "down" if offset.y > 0 else "up"
        if diagonal and offset.x and offset.y:
            self.direction = f"{horizontal} {vertical}"
        elif abs(offset.x) >= abs(offset.y):
            self.direction = horizontal
        else:
            self.direction = vertical

    def update(self, dt, movement, fire, sprint=False, pace=1.0):
        if self.action:
            self.action_time += dt
            if self.action_time >= self.ACTION_PERIOD:
                self.carrying = self.action == "take"
                self.action = None
            return

        if not movement:
            self.walk_time = 0.0
            return

        self.face(movement)
        start = self.position
        speed = self.SPRINT_SPEED if sprint and not self.carrying else self.SPEED
        proposed = start + movement.normalize() * speed * pace * min(dt, 0.10)
        self.position = fire.keep_clear(start, proposed)
        distance = self.position.distance_to(start)
        self.walk_time = (self.walk_time + distance) % self.STRIDE_LENGTH if distance else 0.0

    def start_action(self, action, target):
        offset = target - self.position
        if offset:
            self.face(offset, diagonal=False)
        elif " " in self.direction:
            self.direction = self.direction.split()[-1]
        self.action = action
        self.action_time = 0.0

    @property
    def rect(self):
        return pygame.Rect(self.position - self.SPRITE_ANCHOR, self.SPRITE_SIZE)

    def draw(self, screen, origin=(0, 0)):
        direction = self.direction
        # Repeatable animation timing is independent of the display frame rate.
        if self.action and self.cargo == "tree":
            index = min(9, int(self.action_time / self.ACTION_PERIOD * 10))
            frame = 10 - index if self.action == "take" else 1 + index
            slot = frame - 1
            folder = "person_take-throw"
            filename = f"{folder}_{direction}{frame:04d}.png"
        else:
            slot = int(self.walk_time / self.STRIDE_LENGTH * len(self.WALK_FRAMES))
            frame = self.WALK_FRAMES[slot]
            folder = "person_with_tree" if self.carrying and self.cargo == "tree" else "person"
            file_direction = direction.replace(" ", "_")
            prefix = f"{folder}_{file_direction}" if folder == "person_with_tree" else file_direction
            filename = f"{prefix}{frame:04d}.png"

        source = LOW_RES / folder / direction / filename
        image = animation_frame(folder, direction, slot, self.SPRITE_PIXELS, source)
        rect = self.rect
        screen.blit(image, ((rect.x - origin[0]) // RENDER_DIVISOR, (rect.y - origin[1]) // RENDER_DIVISOR))
        if self.cargo != "tree" and (self.carrying or self.action == "take" and self.action_time >= .12):
            if self.action != "throw" or self.action_time < .12:
                self.draw_bundle(screen, origin)

    def draw_bundle(self, screen, origin):
        side = -1 if "left" in self.direction else 1
        lift = 62 if "up" in self.direction else 55
        x = round((self.position.x - origin[0]) / RENDER_DIVISOR) + 13 * side
        y = round((self.position.y - origin[1] - lift) / RENDER_DIVISOR)
        for height in (-3, 2) if self.cargo == "cache" else (0,):
            top = (x + 10 * side, y + height - 6)
            bottom = (x - 8 * side, y + height + 5)
            pygame.draw.line(screen, (35, 24, 17), top, bottom, 6)
            pygame.draw.line(screen, (118, 77, 44), top, bottom, 3)
