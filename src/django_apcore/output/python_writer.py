"""Python ``@module`` code generator.

Thin subclass of ``apcore_kit.toolkit.PythonWriter`` that rewrites the emitted
import to the unified SDK namespace (``apcore_kit.core``) and imports
``ModuleAnnotations`` when the generated function declares annotations.
"""

from __future__ import annotations

import re
from typing import Any

from apcore_kit.toolkit import PythonWriter as ToolkitPythonWriter

_IMPORT_RE = re.compile(
    r"^from apcore(?:\.decorator)? import module$",
    re.MULTILINE,
)


class PythonWriter(ToolkitPythonWriter):
    """Generate Python files with ``@module``-decorated functions."""

    def _generate_code(self, module: Any, timestamp: str) -> str:
        code = super()._generate_code(module, timestamp)
        replacement = (
            "from apcore_kit.core import ModuleAnnotations\n"
            "from apcore_kit.core.decorator import module"
        )
        return _IMPORT_RE.sub(replacement, code, count=1)


__all__ = ["PythonWriter"]
