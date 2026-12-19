"""Entry point of the 8094 page: ``python3 src/web/app.py`` (see scripts/start_web.sh).

The server lives in the ``fr5web`` package next to this file.
"""
from fr5web.server import main

if __name__ == "__main__":
    main()
