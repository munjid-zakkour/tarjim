"""PyInstaller entry for the desktop app (see tarjim/desktop.py)."""
import multiprocessing

from tarjim.desktop import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
