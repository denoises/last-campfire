from load_image import load_image


class Light:
    def __init__(self):
        self.levels = tuple(
            (threshold, load_image(f"other/light/{amount}.png"))
            for threshold, amount in ((80, 80), (160, 50), (300, 40), (550, 30), (650, 20), (850, 10))
        )

    def draw(self, screen, heat):
        for threshold, overlay in self.levels:
            if heat < threshold:
                screen.blit(overlay, (0, 0))
                break
