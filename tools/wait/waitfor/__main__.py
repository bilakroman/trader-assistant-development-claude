"""Process entry point."""

import sys

from waitfor.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host(sys.stdout).run(sys.argv[1:]))
