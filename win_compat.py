"""Windows-safe fallbacks for termios/tty (Unix-only modules).

On Windows, `import termios` raises ModuleNotFoundError. This shim provides
no-op equivalents so Uta's interactive menus can degrade gracefully instead
of crashing at startup.
"""
import sys

try:
    import termios  # noqa: F401  (real module on Unix)
    import tty      # noqa: F401
    HAS_TERMIOS = True
except ImportError:
    HAS_TERMIOS = False

    class _TermiosShim:
        """No-op stand-in for the termios module on Windows."""
        TCSADRAIN = 0

        @staticmethod
        def tcgetattr(fd):
            return None

        @staticmethod
        def tcsetattr(fd, when, attrs):
            pass

    class _TtyShim:
        """No-op stand-in for the tty module on Windows."""

        @staticmethod
        def setraw(fd):
            pass

        @staticmethod
        def setcbreak(fd):
            pass

    termios = _TermiosShim()  # type: ignore[assignment]
    tty = _TtyShim()  # type: ignore[assignment]


def is_windows() -> bool:
    return sys.platform == 'win32'