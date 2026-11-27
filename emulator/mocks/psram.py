"""Mock implementation of PSRAM (Pseudo-Static RAM) module."""

from emulator import get_device, get_state

# Default PSRAM size (8MB as per RP2350 devices)
PSRAM_SIZE = 8 * 1024 * 1024

_psram_used = 0


def available():
    """Check if PSRAM is available."""
    device = get_device()
    if device:
        return getattr(device, 'has_psram', False)
    return True


def size():
    """Get PSRAM size in bytes."""
    if not available():
        return 0
    return PSRAM_SIZE


def allocate(nbytes):
    """Allocate memory from PSRAM."""
    global _psram_used
    if get_state().get("trace"):
        print(f"[PSRAM] Allocated {nbytes} bytes")
    _psram_used += nbytes
    return bytearray(nbytes)


def free(buf):
    """Free PSRAM allocation."""
    global _psram_used
    if get_state().get("trace"):
        print(f"[PSRAM] Freed buffer ({len(buf)} bytes)")
    _psram_used = max(0, _psram_used - len(buf))


def used():
    """Get used PSRAM size."""
    return _psram_used


def free_size():
    """Get free PSRAM size."""
    if not available():
        return 0
    return max(0, PSRAM_SIZE - _psram_used)


class _RamFS:
    """Host temp directory standing in for Presto's PSRAM-backed LittleFS."""

    def __init__(self, size: int):
        import tempfile
        self.size = size
        self._path = tempfile.mkdtemp(prefix="pimoroni-emu-ramfs-")


_ramfs_mounts = {}


def mkramfs(size=1024 * 64, mount_point="/ramfs", debug=False):
    """Create and mount a RAM filesystem (Presto ``psram.mkramfs``).

    Contents are kept in a host temp directory for the emulator session, so
    like the real RAM disk they survive soft resets but not a new run.
    """
    from emulator.mocks import uos
    fs = _ramfs_mounts.get(mount_point)
    if fs is None:
        fs = _ramfs_mounts[mount_point] = _RamFS(size)
    uos.mount(fs, mount_point)
    if debug or get_state().get("trace"):
        print(f"[PSRAM] mkramfs {size} bytes at {mount_point} -> {fs._path}")
