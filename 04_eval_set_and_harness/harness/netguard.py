"""Network guard. The only harness module allowed to import `socket`.

block() replaces the socket entry points with functions that raise, so any
accidental network access during an offline run fails loudly.
"""
import socket


class NetworkBlocked(RuntimeError):
    pass


def _blocked(*args, **kwargs):
    raise NetworkBlocked("network access is blocked by the harness guard")


def block():
    socket.socket = _blocked
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked
    socket.gethostbyname = _blocked


def probe():
    """True if an attempted connection is refused by the guard."""
    try:
        socket.create_connection(("example.invalid", 80), timeout=1)
    except NetworkBlocked:
        return True
    except Exception:
        return False
    return False
