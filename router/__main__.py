"""Entry point for `python -m router`."""

import sys
from .server import run

if __name__ == "__main__":
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.yaml"
    run(config_path)
