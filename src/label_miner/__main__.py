"""Entry point: ``python -m label_miner [photos, a folder or a zip] [--debug]``.

Photos given on the command line (for example dropped onto the desktop icon)
are read as soon as the OCR models have loaded.
"""

from .web.app import main

if __name__ == "__main__":
    main()
