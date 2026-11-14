"""Process entry point."""

import sys

from measure.cli import Application

if __name__ == "__main__":
    sys.exit(Application(sys.stdin, sys.stdout, sys.stderr).run())
