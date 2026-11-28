"""Process entry point."""

import sys

from usage_limit.cli import Application

if __name__ == "__main__":
    sys.exit(Application.for_host(sys.stdin, sys.stdout, sys.stderr).run(sys.argv[1:]))
