"""Mock for the 4-colour (black/white/yellow/red) Inky pHAT/wHAT drivers.

Covers SSD2683 (Red/Yellow wHAT, new in inky 2.5.0) and the JD79661 /
JD79668 boards, which share the same colour indices upstream:
  BLACK=0, WHITE=1, YELLOW=2, RED=3
"""

from typing import Any, List, Tuple

from emulator.mocks.inky.inky import Inky

BLACK = 0
WHITE = 1
YELLOW = 2
RED = 3


class InkyFourColour(Inky):
    """Base for the red/yellow 4-colour Inky boards."""

    BLACK = BLACK
    WHITE = WHITE
    YELLOW = YELLOW
    RED = RED

    WIDTH = 400
    HEIGHT = 300

    def __init__(
        self,
        resolution: Tuple[int, int] = None,
        colour: str = "red/yellow",
        cs_pin: int = 8,
        dc_pin: int = 22,
        reset_pin: int = 27,
        busy_pin: int = 17,
        h_flip: bool = False,
        v_flip: bool = False,
        spi_bus: Any = None,
        i2c_bus: Any = None,
        gpio: Any = None,
    ):
        if colour != "red/yellow":
            raise ValueError(f"Colour {colour} is not supported!")
        if resolution:
            self.WIDTH, self.HEIGHT = resolution
        super().__init__(
            resolution=(self.WIDTH, self.HEIGHT),
            colour=colour,
            cs_pin=cs_pin,
            dc_pin=dc_pin,
            reset_pin=reset_pin,
            busy_pin=busy_pin,
            h_flip=h_flip,
            v_flip=v_flip,
            spi_bus=spi_bus,
            i2c_bus=i2c_bus,
            gpio=gpio,
        )
        self._buffer = [[WHITE] * self.WIDTH for _ in range(self.HEIGHT)]
        self._border = WHITE
        self.border_colour = WHITE

    def set_pixel(self, x: int, y: int, v: int):
        if v in (WHITE, BLACK, RED, YELLOW):
            super().set_pixel(x, y, v)

    def set_border(self, colour: int):
        if colour in (BLACK, WHITE, RED, YELLOW):
            super().set_border(colour)

    def _get_palette(self) -> List[Tuple[int, int, int]]:
        return [
            (0, 0, 0),        # 0 = Black
            (255, 255, 255),  # 1 = White
            (255, 255, 0),    # 2 = Yellow
            (255, 0, 0),      # 3 = Red
        ]


class InkySSD2683(InkyFourColour):
    """Inky wHAT SSD2683 (400x300, red/yellow)."""

    WIDTH = 400
    HEIGHT = 300
