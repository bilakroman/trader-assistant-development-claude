"""Process entry point."""

import sys

from agent_status.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host(sys.stdout, sys.stderr).run(sys.argv[1:]))
