"""Allow ``python -m svstudio`` to act as the command line driver."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
