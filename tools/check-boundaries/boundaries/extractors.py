"""Import extraction for Go, Python and TypeScript sources."""

from __future__ import annotations

import ast
import posixpath
import re
import sys
from abc import ABC, abstractmethod
from pathlib import Path

from boundaries.model import ImportKind, ImportRef, SourceFile, strip_source_root

COMMENT_PATTERN = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def blank_comments(text: str) -> str:
    """Replace comments by spaces, keeping line breaks so line numbers stay valid."""
    return COMMENT_PATTERN.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def line_of(text: str, offset: int) -> int:
    """Return the 1-based line number of a character offset."""
    return text.count("\n", 0, offset) + 1


class ServiceContext:
    """Facts about one service root that the extractors need to classify imports."""

    def __init__(self, root: Path) -> None:
        """Remember the service root directory."""
        self._root = root

    @property
    def root(self) -> Path:
        """Return the service root directory."""
        return self._root

    def go_module_path(self) -> str | None:
        """Return the module path declared in go.mod, `None` if there is none."""
        go_mod = self._root / "go.mod"
        if not go_mod.is_file():
            return None
        match = re.search(r"^module\s+(\S+)", go_mod.read_text(encoding="utf-8"), re.MULTILINE)
        return match.group(1).strip('"') if match else None

    def python_top_level_names(self) -> frozenset[str]:
        """Return the names importable from the service's own source roots."""
        names: set[str] = set()
        for base in (self._root, self._root / "src"):
            if not base.is_dir():
                continue
            for entry in base.iterdir():
                if entry.name.startswith("."):
                    continue
                names.add(entry.stem if entry.is_file() and entry.suffix == ".py" else entry.name)
        return frozenset(names)


class ImportExtractor(ABC):
    """Reads the imports of source files of one language."""

    @property
    @abstractmethod
    def suffixes(self) -> tuple[str, ...]:
        """File suffixes handled by this extractor."""

    @abstractmethod
    def extract(self, source: SourceFile, text: str, context: ServiceContext) -> list[ImportRef]:
        """Return the imports found in `text`."""


class GoImportExtractor(ImportExtractor):
    """Go: single-line and grouped `import` declarations."""

    _BLOCK = re.compile(r"\bimport\s*\((.*?)\)", re.DOTALL)
    _SINGLE = re.compile(r'^[ \t]*import[ \t]+(?:[\w.]+[ \t]+)?"([^"\n]+)"', re.MULTILINE)
    _BLOCK_ENTRY = re.compile(r'^[ \t]*(?:[\w.]+[ \t]+)?"([^"\n]+)"', re.MULTILINE)

    @property
    def suffixes(self) -> tuple[str, ...]:
        """Go source files."""
        return (".go",)

    def extract(self, source: SourceFile, text: str, context: ServiceContext) -> list[ImportRef]:
        """Return every import path of the file."""
        clean = blank_comments(text)
        module = context.go_module_path()
        found: list[tuple[int, str]] = []
        for match in self._SINGLE.finditer(clean):
            found.append((match.start(1), match.group(1)))
        for block in self._BLOCK.finditer(clean):
            for entry in self._BLOCK_ENTRY.finditer(block.group(1)):
                found.append((block.start(1) + entry.start(1), entry.group(1)))
        return [self._classify(clean, offset, path, module) for offset, path in sorted(found)]

    @staticmethod
    def _classify(text: str, offset: int, path: str, module: str | None) -> ImportRef:
        line = line_of(text, offset)
        if module is not None and (path == module or path.startswith(module + "/")):
            rest = path[len(module) :].strip("/")
            return ImportRef(line, path, ImportKind.INTERNAL, tuple(rest.split("/")) if rest else ())
        # The module path is tested first: a module path without a dot looks like the stdlib.
        if "." not in path.split("/")[0]:
            return ImportRef(line, path, ImportKind.STANDARD)
        return ImportRef(line, path, ImportKind.EXTERNAL)


class PythonImportExtractor(ImportExtractor):
    """Python: `import` and `from ... import` statements, relative imports resolved."""

    @property
    def suffixes(self) -> tuple[str, ...]:
        """Python source files."""
        return (".py",)

    def extract(self, source: SourceFile, text: str, context: ServiceContext) -> list[ImportRef]:
        """Return every import of the file; unparsable files raise `SyntaxError`."""
        tree = ast.parse(text, filename=str(source.path))
        internal = context.python_top_level_names()
        refs: list[ImportRef] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                refs.extend(self._classify(node.lineno, a.name, (), internal) for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                refs.extend(self._from_import(node, source, internal))
        return sorted(refs, key=lambda ref: ref.line)

    def _from_import(
        self, node: ast.ImportFrom, source: SourceFile, internal: frozenset[str]
    ) -> list[ImportRef]:
        names = tuple(alias.name for alias in node.names)
        if node.level == 0:
            return [self._classify(node.lineno, node.module or "", names, internal)]
        package = source.segments
        base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
        module = tuple(node.module.split(".")) if node.module else ()
        dots = "." * node.level + (node.module or "")
        return [
            ImportRef(node.lineno, f"{dots}.{name}", ImportKind.INTERNAL, (*base, *module, name))
            for name in names
        ]

    @staticmethod
    def _classify(line: int, dotted: str, names: tuple[str, ...], internal: frozenset[str]) -> ImportRef:
        top = dotted.split(".")[0]
        if top in sys.stdlib_module_names:
            return ImportRef(line, dotted, ImportKind.STANDARD)
        if top in internal:
            segments = tuple(dotted.split("."))
            # `from pkg import name` may import a submodule, so the name takes part in layer lookup.
            return ImportRef(line, dotted, ImportKind.INTERNAL, (*segments, *names[:1]))
        return ImportRef(line, dotted, ImportKind.EXTERNAL)


class TypeScriptImportExtractor(ImportExtractor):
    """TypeScript: `import ... from`, `export ... from`, side-effect imports, `require`, `import()`."""

    _SPECIFIER = re.compile(
        r"""(?:\b(?:import|export)\s[^'"`;]*?\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)['"]([^'"]+)['"]"""
    )
    _NODE_BUILTINS = frozenset(
        [
            "assert",
            "async_hooks",
            "buffer",
            "child_process",
            "cluster",
            "console",
            "constants",
            "crypto",
            "dgram",
            "diagnostics_channel",
            "dns",
            "domain",
            "events",
            "fs",
            "http",
            "http2",
            "https",
            "inspector",
            "module",
            "net",
            "os",
            "path",
            "perf_hooks",
            "process",
            "punycode",
            "querystring",
            "readline",
            "repl",
            "stream",
            "string_decoder",
            "sys",
            "timers",
            "tls",
            "trace_events",
            "tty",
            "url",
            "util",
            "v8",
            "vm",
            "wasi",
            "worker_threads",
            "zlib",
        ]
    )
    _ALIAS_PREFIXES = ("@/", "~/")

    @property
    def suffixes(self) -> tuple[str, ...]:
        """TypeScript and TSX source files."""
        return (".ts", ".tsx", ".mts", ".cts")

    def extract(self, source: SourceFile, text: str, context: ServiceContext) -> list[ImportRef]:
        """Return every module specifier of the file."""
        clean = blank_comments(text)
        return [
            self._classify(line_of(clean, match.start(1)), match.group(1), source)
            for match in self._SPECIFIER.finditer(clean)
        ]

    def _classify(self, line: int, spec: str, source: SourceFile) -> ImportRef:
        if spec.startswith("."):
            resolved = posixpath.normpath(posixpath.join(*source.segments, spec))
            if resolved.startswith(".."):
                return ImportRef(line, spec, ImportKind.EXTERNAL)
            return ImportRef(line, spec, ImportKind.INTERNAL, strip_source_root(tuple(resolved.split("/"))))
        for prefix in self._ALIAS_PREFIXES:
            if spec.startswith(prefix):
                return ImportRef(line, spec, ImportKind.INTERNAL, tuple(spec[len(prefix) :].split("/")))
        bare = spec.removeprefix("node:")
        if spec.startswith("node:") or bare.split("/")[0] in self._NODE_BUILTINS:
            return ImportRef(line, spec, ImportKind.STANDARD)
        return ImportRef(line, spec, ImportKind.EXTERNAL)
