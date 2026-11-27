import pygame

from load_image import LOW_RES, load_image


class Person:
    SPEED = 300
    SPRITE_SIZE = (400, 400)
    SPRITE_ANCHOR = (205, 235)
    WALK_PERIOD = 0.7
    ACTION_PERIOD = 0.24

    def __init__(self, position):
        self.position = pygame.Vector2(position)
        self.direction = "down"
        self.carrying = False
        self.walk_time = 0.0
        self.action = None
        self.action_time = 0.0

    def face(self, offset):
        if abs(offset.x) >= abs(offset.y):
            self.direction = "right" if offset.x > 0 else "left"
        else:
            self.direction = "down" if offset.y > 0 else "up"

    def update(self, dt, movement, bounds):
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
        old_position = self.position.copy()
        self.position += movement.normalize() * self.SPEED * dt
        self.position.x = max(bounds.left, min(self.position.x, bounds.right))
        self.position.y = max(bounds.top, min(self.position.y, bounds.bottom))
        self.walk_time = (self.walk_time + dt) % self.WALK_PERIOD if self.position != old_position else 0.0

    def start_action(self, action, target):
        offset = target - self.position
        if offset:
            self.face(offset)
        self.action = action
        self.action_time = 0.0

    @property
    def rect(self):
        return pygame.Rect(self.position - self.SPRITE_ANCHOR, self.SPRITE_SIZE)

    def draw(self, screen):
        direction = self.direction
        # Repeatable animation timing is independent of the display frame rate.
        if self.action:
            index = min(9, int(self.action_time / self.ACTION_PERIOD * 10))
            frame = 10 - index if self.action == "take" else 1 + index
            folder = "person_take-throw"
            filename = f"{folder}_{direction}{frame:04d}.png"
        else:
            frame = 1 + int(self.walk_time / self.WALK_PERIOD * 50)
            folder = "person_with_tree" if self.carrying else "person"
            prefix = f"{folder}_{direction}" if self.carrying else direction
            filename = f"{prefix}{frame:04d}.png"

        image = load_image(LOW_RES / folder / direction / filename, self.SPRITE_SIZE)
        screen.blit(image, self.rect)
