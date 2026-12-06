"""Process entry point."""

import sys

from devstack.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host().run(sys.argv[1:]))
