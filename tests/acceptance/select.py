"""Computes the acceptance sets a change needs (docs/design-i4.md, "Selection").

Usage: python select.py plan|sets [--base BASE] [--changed-from FILE|-]

`plan` prints every selected set with its reasons (or `no acceptance set needed`); `sets` prints only the
names on one line, for the runners. The changed paths come from --changed-from (one path per line, `-` for
stdin; the Makefile collects them with git on the host) or, without it, from git in the current directory. The
rules: the list of project elements, tools/elements/elements.toml, read with the reader of tools/elements
(the Makefile puts it on PYTHONPATH).
"""

import sys
from pathlib import Path

from acceptance.selection import SelectionCli, SelectionPolicy

HERE = Path(__file__).resolve().parent
ELEMENT_LIST = HERE.parents[1] / "tools" / "elements" / "elements.toml"

if __name__ == "__main__":
    raise SystemExit(SelectionCli(SelectionPolicy.from_file(ELEMENT_LIST), Path.cwd()).run(sys.argv[1:]))
