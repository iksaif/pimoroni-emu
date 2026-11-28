"""Mock implementation of MicroPython's micropython module."""

import builtins
import functools
import inspect
from typing import Callable, Optional


# Viper pointer types. In viper code `buf: ptr32` makes `buf[i]` a 32-bit
# word access into the buffer; MicroPython exposes these names as builtins
# inside viper functions, so they must exist when the annotations are
# evaluated at def time.
class _ViperPtr:
    def __init__(self, name, fmt):
        self.__name__ = name
        self.fmt = fmt

    def __repr__(self):
        return self.__name__


ptr8 = _ViperPtr("ptr8", "B")
ptr16 = _ViperPtr("ptr16", "H")
ptr32 = _ViperPtr("ptr32", "I")
_VIPER_NAMES = {"ptr8": ptr8, "ptr16": ptr16, "ptr32": ptr32, "uint": int}
for _n, _v in _VIPER_NAMES.items():
    if not hasattr(builtins, _n):
        setattr(builtins, _n, _v)


def _as_ptr(value, fmt):
    """View a buffer-protocol object as an array of `fmt` elements."""
    try:
        mv = memoryview(value)
    except TypeError:
        return value  # an int address or similar: leave it alone
    if mv.format == fmt and mv.ndim == 1:
        return mv
    mv = mv.cast("B")
    size = {"B": 1, "H": 2, "I": 4}[fmt]
    usable = len(mv) - len(mv) % size
    return mv[:usable].cast(fmt)


def const(value):
    """Declare a constant (no-op in CPython, optimization hint in MicroPython)."""
    return value


def native(fn):
    """@micropython.native — compile to native code (no-op in CPython)."""
    return fn


def viper(fn):
    """@micropython.viper — type-specialised native code.

    Runs as plain Python, except that arguments annotated `ptr8`/`ptr16`/
    `ptr32` are re-viewed as byte/halfword/word arrays over the passed
    buffer, so `buf[i] = 0` on a `ptr32` writes a whole 32-bit pixel just
    as it does on the device.
    """
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn
    ptr_args = {name: p.annotation.fmt for name, p in sig.parameters.items()
                if isinstance(p.annotation, _ViperPtr)}
    if not ptr_args:
        return fn

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        bound = sig.bind(*args, **kwargs)
        for name, fmt in ptr_args.items():
            if name in bound.arguments:
                bound.arguments[name] = _as_ptr(bound.arguments[name], fmt)
        return fn(*bound.args, **bound.kwargs)

    return wrapper


def asm_thumb(fn):
    """@micropython.asm_thumb — inline assembly (no-op in CPython)."""
    return fn


def opt_level(level: Optional[int] = None) -> int:
    """Get or set optimization level."""
    return 0


def mem_info(verbose: bool = False):
    """Print memory information."""
    from emulator import get_state
    tracker = get_state().get("memory_tracker")
    if tracker:
        used = tracker.mem_alloc()
        free = tracker.mem_free()
        total = used + free
    else:
        total, used, free = 8388608, 524288, 7864320
    print("Memory info:")
    print("  stack: 4096 bytes")
    print(f"  GC: total={total}, used={used}, free={free}")
    if verbose:
        print("  No detailed GC blocks in emulator")


def qstr_info(verbose: bool = False):
    """Print qstr (interned string) information."""
    print("qstr info: n_pool=1, n_qstr=100, n_str_data_bytes=2048")


def stack_use() -> int:
    """Return current stack usage in bytes."""
    return 1024


def heap_lock():
    """Lock the heap (prevent allocation)."""
    pass


def heap_unlock():
    """Unlock the heap."""
    pass


def kbd_intr(chr: int):
    """Set character for keyboard interrupt."""
    pass


def schedule(func: Callable, arg):
    """Schedule a function to run soon."""
    # In the emulator, just call immediately
    func(arg)


class RingIO:
    """Ring buffer for inter-thread communication."""

    def __init__(self, size: int):
        self._buffer = bytearray(size)
        self._read_pos = 0
        self._write_pos = 0
        self._size = size

    def any(self) -> int:
        return (self._write_pos - self._read_pos) % self._size

    def read(self, n: int = -1) -> bytes:
        available = self.any()
        if n < 0 or n > available:
            n = available
        result = bytearray(n)
        for i in range(n):
            result[i] = self._buffer[self._read_pos]
            self._read_pos = (self._read_pos + 1) % self._size
        return bytes(result)

    def readline(self) -> bytes:
        result = bytearray()
        while self.any() > 0:
            c = self._buffer[self._read_pos]
            self._read_pos = (self._read_pos + 1) % self._size
            result.append(c)
            if c == ord('\n'):
                break
        return bytes(result)

    def write(self, data: bytes) -> int:
        written = 0
        for byte in data:
            next_pos = (self._write_pos + 1) % self._size
            if next_pos != self._read_pos:
                self._buffer[self._write_pos] = byte
                self._write_pos = next_pos
                written += 1
        return written
