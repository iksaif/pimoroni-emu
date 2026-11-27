"""Mock for Spectra 6-color displays (E673, E640, EL133UF1).

Spectra 6 panels have 6 colors with a different index mapping from AC073TC1A/UC8159:
  BLACK=0, WHITE=1, YELLOW=2, RED=3, BLUE=5, GREEN=6
Note: index 4 is unused (skipped in the hardware remap).
"""

import operator
from typing import Any, List, Tuple

from emulator.mocks.inky.inky import Inky

try:
    from PIL import Image
except ImportError:
    Image = None


# Color constants for Spectra 6 displays (matches upstream E673/E640/EL133UF1)
BLACK = 0
WHITE = 1
YELLOW = 2
RED = 3
BLUE = 5
GREEN = 6
CLEAN = 7


class InkySpectra6(Inky):
    """6-color Spectra display (E673 / E640 / EL133UF1).

    Supports 6 colors: black, white, yellow, red, blue, green (no orange).
    Color indices differ from AC073TC1A/UC8159.
    """

    # Color constants
    BLACK = BLACK
    WHITE = WHITE
    YELLOW = YELLOW
    RED = RED
    BLUE = BLUE
    GREEN = GREEN
    CLEAN = CLEAN

    # Refresh speeds (inky >= 2.6.0), set via the PLL frame rate upstream.
    # The emulator renders every speed identically.
    NORMAL = 0x08  # dynamic frame rate
    MEDIUM = 0x04  # fixed 75Hz
    FAST = 0x07    # fixed 120Hz

    # Default to 7.3" E673 resolution
    WIDTH = 800
    HEIGHT = 480

    def __init__(
        self,
        resolution: Tuple[int, int] = None,
        cs_pin: int = 8,
        dc_pin: int = 22,
        reset_pin: int = 27,
        busy_pin: int = 17,
        h_flip: bool = False,
        v_flip: bool = False,
        spi_bus: Any = None,
        i2c_bus: Any = None,
        gpio: Any = None,
        speed: int = NORMAL,
    ):
        """Initialize Spectra 6-color display.

        Args:
            resolution: Display resolution, default (800, 480)
            cs_pin: SPI chip select pin
            dc_pin: Data/command pin
            reset_pin: Reset pin
            busy_pin: Busy pin
            h_flip: Horizontal flip
            v_flip: Vertical flip
            speed: Refresh speed, one of NORMAL, MEDIUM or FAST
        """
        if speed not in (self.NORMAL, self.MEDIUM, self.FAST):
            raise ValueError(f"Speed {speed} is not supported!")
        self.speed = speed
        # Partial refresh window (inky >= 2.7.0), None = full refresh
        self.region = None
        self._shown = None

        if resolution:
            self.WIDTH, self.HEIGHT = resolution

        super().__init__(
            resolution=(self.WIDTH, self.HEIGHT),
            colour="multi",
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

    def set_border(self, colour: int):
        """Set the border colour (one of the six Spectra colours)."""
        if colour in (BLACK, WHITE, GREEN, BLUE, RED, YELLOW):
            self._border = colour
            self.border_colour = colour

    def set_region(self, x: int, y: int, w: int, h: int):
        """Limit the next show() calls to a partial refresh of this region."""
        x, y, w, h = (operator.index(v) for v in (x, y, w, h))
        if w < 1 or h < 1 or x < 0 or y < 0 or x + w > self.width or y + h > self.height:
            raise ValueError(
                f"Region {x},{y} {w}x{h} must be inside the {self.width}x{self.height} display!"
            )
        self.region = (x, y, w, h)

    def reset_region(self):
        """Clear the partial refresh region."""
        self.region = None

    def show(self, busy_wait: bool = True):
        """Show the buffer, or only the set_region() window on a partial refresh."""
        if self.region is None or self._shown is None:
            self._shown = [row[:] for row in self._buffer]
            super().show(busy_wait)
            return

        x, y, w, h = self.region
        for py in range(y, y + h):
            self._shown[py][x:x + w] = self._buffer[py][x:x + w]
        full = self._buffer
        self._buffer = self._shown
        try:
            super().show(busy_wait)
        finally:
            self._buffer = full

    def _get_palette(self) -> List[Tuple[int, int, int]]:
        """Get the 6-color Spectra palette.

        Note: index 4 is unused in Spectra 6 hardware but included as a
        gray fallback so palette indexing works for any value 0-6.
        """
        return [
            (0, 0, 0),        # 0 = Black
            (255, 255, 255),  # 1 = White
            (255, 255, 0),    # 2 = Yellow
            (255, 0, 0),      # 3 = Red
            (128, 128, 128),  # 4 = (unused, gray fallback)
            (0, 0, 255),      # 5 = Blue
            (0, 128, 0),      # 6 = Green
        ]

    def set_image(self, image, saturation: float = 0.5):
        """Copy an image to the buffer with 6-color quantization.

        Args:
            image: PIL Image
            saturation: Color saturation (0.0 - 1.0)
        """
        if Image is None:
            raise ImportError("PIL/Pillow is required for set_image()")

        # Convert to PIL Image if needed
        if not isinstance(image, Image.Image):
            image = Image.fromarray(image)

        # Resize to display dimensions
        image = image.resize((self.WIDTH, self.HEIGHT))

        # Convert to RGB
        if image.mode != "RGB":
            image = image.convert("RGB")

        # Apply saturation
        if saturation != 1.0:
            from PIL import ImageEnhance
            enhancer = ImageEnhance.Color(image)
            image = enhancer.enhance(saturation)

        # Quantize to 6-color palette
        image = self._convert_to_palette(image, saturation)

        # Copy to buffer
        pixels = image.load()
        for y in range(self.HEIGHT):
            for x in range(self.WIDTH):
                self._buffer[y][x] = pixels[x, y]
