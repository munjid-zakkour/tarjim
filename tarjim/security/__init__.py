"""Security-critical primitives for Tarjim.

These modules are the trust boundary between untrusted input (URLs, titles,
user-supplied paths) and the engine subprocesses / filesystem. They are
covered by property-based / fuzz tests at 100% and must never be bypassed.
"""

from .argguard import UnsafeURL, engine_args, guard_url, validate_clip
from .paths import OutsideRoot, is_within_root, resolve_within_root
from .sanitize import sanitize_filename

__all__ = [
    "sanitize_filename",
    "guard_url",
    "engine_args",
    "validate_clip",
    "UnsafeURL",
    "resolve_within_root",
    "is_within_root",
    "OutsideRoot",
]
