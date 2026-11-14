"""Process entry point."""

import sys

from boundaries.cli import Application

if __name__ == "__main__":
    sys.exit(Application(sys.stdout, sys.stderr).run(sys.argv[1:]))
