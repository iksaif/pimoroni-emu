"""Mock of micropython-lib's ``urllib.urequest`` (``from urllib import urequest``).

``urlopen()`` returns a file-like object, like MicroPython's socket stream.
HTTP goes through the host's ``requests`` library, like ``urequests``.
"""

import io

from emulator import get_state


def urlopen(url: str, data=None, method: str = "GET", headers=None):
    """Open a URL and return a readable stream of the response body."""
    if get_state().get("trace"):
        print(f"[urequest] {method} {url}")
    try:
        import requests
    except ImportError as e:
        raise OSError("requests library not installed") from e
    if data is not None and method == "GET":
        method = "POST"
    resp = requests.request(method, url, data=data, headers=headers or {}, timeout=30)
    return io.BytesIO(resp.content)
