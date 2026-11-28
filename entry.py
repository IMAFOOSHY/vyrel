"""PyInstaller entry point for Vyrel.

The packaging workflow freezes this file into a standalone executable.
It exists so that `python -m vyrel` and the bundled executable both
dispatch to the same `main()` function in `vyrel.main`.

Run directly with:  python3 entry.py path/to/file.vyr
"""

from __future__ import annotations

import sys

from vyrel.main import main


if __name__ == "__main__":
    sys.exit(main())
