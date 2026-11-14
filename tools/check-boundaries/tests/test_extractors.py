"""Edge cases of the import extractors."""

from __future__ import annotations

from pathlib import Path

from boundaries.extractors import (
    GoImportExtractor,
    PythonImportExtractor,
    ServiceContext,
    TypeScriptImportExtractor,
)
from boundaries.model import ImportKind, SourceFile

SERVICE = ServiceContext(Path("/nonexistent-service"))


def _source(*segments: str) -> SourceFile:
    return SourceFile(Path("x"), segments)


def test_go_single_line_import_and_comment_are_distinguished() -> None:
    text = '// import "ignored"\nimport "os"\nimport alias "github.com/x/y"\n'

    refs = GoImportExtractor().extract(_source("domain"), text, SERVICE)

    assert [(r.line, r.raw, r.kind) for r in refs] == [
        (2, "os", ImportKind.STANDARD),
        (3, "github.com/x/y", ImportKind.EXTERNAL),
    ]


def test_python_relative_import_is_resolved_against_the_file_package() -> None:
    refs = PythonImportExtractor().extract(_source("pkg", "domain"), "from .. import adapters\n", SERVICE)

    assert refs[0].segments == ("pkg", "adapters")


def test_typescript_multiline_import_and_block_comment() -> None:
    text = "/* import x from 'hidden'; */\nimport {\n  a,\n  b,\n} from 'lodash';\n"

    refs = TypeScriptImportExtractor().extract(_source("domain"), text, SERVICE)

    assert [(r.line, r.raw, r.kind) for r in refs] == [(5, "lodash", ImportKind.EXTERNAL)]


def test_typescript_relative_import_leaving_the_service_is_external() -> None:
    refs = TypeScriptImportExtractor().extract(_source("domain"), "import x from '../../other/x';\n", SERVICE)

    assert refs[0].kind is ImportKind.EXTERNAL
