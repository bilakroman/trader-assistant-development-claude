"""Process entry point."""

import sys

from load_monitor.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host(sys.stdout, sys.stderr).run(sys.argv[1:]))
