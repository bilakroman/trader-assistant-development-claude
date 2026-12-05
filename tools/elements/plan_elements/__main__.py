"""Process entry point."""

import subprocess
import sys

from plan_elements.cli import Application
from plan_elements.git import SubprocessRunner

if __name__ == "__main__":
    sys.exit(
        Application(sys.stdin, sys.stdout, sys.stderr, SubprocessRunner(subprocess.run)).run(sys.argv[1:])
    )
