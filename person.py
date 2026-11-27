import pygame

from load_image import LOW_RES, RENDER_DIVISOR, load_image


class Person:
    SPEED = 300
    SPRINT_SPEED = 420
    SPRITE_SIZE = (400, 400)
    SPRITE_ANCHOR = (205, 235)
    STRIDE_LENGTH = 190
    ACTION_PERIOD = 0.24

    def __init__(self, position):
        self.position = pygame.Vector2(position)
        self.direction = "down"
        self.carrying = False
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
        if self.action:
            index = min(9, int(self.action_time / self.ACTION_PERIOD * 10))
            frame = 10 - index if self.action == "take" else 1 + index
            folder = "person_take-throw"
            filename = f"{folder}_{direction}{frame:04d}.png"
        else:
            frame = 1 + int(self.walk_time / self.STRIDE_LENGTH * 50)
            folder = "person_with_tree" if self.carrying else "person"
            file_direction = direction.replace(" ", "_")
            prefix = f"{folder}_{file_direction}" if self.carrying else file_direction
            filename = f"{prefix}{frame:04d}.png"

        size = tuple(dimension // RENDER_DIVISOR for dimension in self.SPRITE_SIZE)
        image = load_image(LOW_RES / folder / direction / filename, size)
        screen.blit(image, ((self.rect.x - origin[0]) // RENDER_DIVISOR, (self.rect.y - origin[1]) // RENDER_DIVISOR))
