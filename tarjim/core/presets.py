"""Built-in presets (ported from vidsub). A saved preset of the same name in the
store overrides the built-in; explicit CLI flags always win over both.

Modes map to Tarjim options: soft = mux subtitles as a selectable track
(``embed_subs``), hard = burn them in (``burn``), both = do both.
"""
from __future__ import annotations

BUILTIN: dict[str, dict] = {
    # name        note                              mode     tuning
    "archive":  {"embed_subs": True, "crf": 16},                                          # max quality, no cap
    "share":    {"embed_subs": True, "crf": 18, "max_height": 1080},                      # general 1080p
    "social":   {"burn": True, "crf": 21, "max_height": 1080},                            # burned-in
    "whatsapp": {"burn": True, "crf": 26, "max_height": 720, "max_size": 64},             # small file
    "study":    {"embed_subs": True, "burn": True, "crf": 20, "max_height": 1080,         # soft + burned:
                 "keep_original": True},                                                  # two videos
    "coursera": {"embed_subs": True, "burn": True, "hwaccel": "auto", "dual": "ar+en"},  # lectures
}

NOTES: dict[str, str] = {
    "archive": "maximum quality for archival",
    "share": "general sharing at 1080p",
    "social": "social platforms, burned-in subtitles",
    "whatsapp": "small file (≤64MB), burned-in",
    "study": "two videos: one with a selectable track, one burned",
    "coursera": "lectures: ar+en tracks + burned copy, hardware encode (add --number)",
}


def resolve(name: str, store) -> dict | None:
    """A saved preset wins over the built-in of the same name."""
    return store.get_preset(name) or BUILTIN.get(name)
