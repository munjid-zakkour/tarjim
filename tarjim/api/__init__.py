"""Local Web API (FastAPI) — 127.0.0.1 only by default, token + Origin/Host
checks + strict CSP (audit finding M1)."""

from .server import create_app

__all__ = ["create_app"]
