"""Process entry point."""

import sys

from ci_cache.cli import Application, SystemClock

if __name__ == "__main__":
    sys.exit(Application(sys.stdout, sys.stderr, SystemClock()).run(sys.argv[1:]))
