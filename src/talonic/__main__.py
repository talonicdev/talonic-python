"""`python -m talonic` — runs the CLI without relying on PATH order."""

from talonic.cli import app

if __name__ == "__main__":
    app()
