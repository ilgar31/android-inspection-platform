"""UI-independent diagnostics controller. UI never owns the USB socket."""

from .controller import SessionController

__all__ = ["SessionController"]
