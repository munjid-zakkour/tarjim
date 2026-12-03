"""Engine adapters (hardened subprocess / direct HTTP)."""

from .base import Engine, EngineResult, ProgressEvent
from .gallerydl import GalleryDlEngine
from .http import HttpEngine
from .torrent import TorrentEngine
from .ytdlp import YtDlpEngine

__all__ = ["Engine", "EngineResult", "ProgressEvent", "YtDlpEngine", "HttpEngine",
           "GalleryDlEngine", "TorrentEngine"]
