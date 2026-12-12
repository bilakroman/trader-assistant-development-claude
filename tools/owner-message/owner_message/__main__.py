"""Process entry point."""

import sys

from owner_message.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host(sys.stdout, sys.stderr).run())
