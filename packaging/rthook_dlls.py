"""PyInstaller runtime hook (Windows): extension modules find their DLLs only in folders
registered with AddDllDirectory. Register the bundle and every delvewheel ``*.libs`` folder,
so e.g. sentencepiece finds its vcomp140 (frozen, its own __init__ patch does not)."""
import glob
import os
import sys

if sys.platform == "win32" and hasattr(sys, "_MEIPASS"):
    _tarjim_dll_dirs = [os.add_dll_directory(d)  # handles kept: closing one unregisters it
                        for d in [sys._MEIPASS, *glob.glob(os.path.join(sys._MEIPASS, "*.libs"))]
                        if os.path.isdir(d)]
