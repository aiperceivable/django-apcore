"""YAML binding file generator for Django-scanned modules.

Subclasses APCore Kit's ``YAMLWriter`` so the files it emits stay loadable
by APCore Kit's trusted ``BindingLoader``. A binding entry carrying a key
outside the canonical direct-binding schema fails with
``BINDING_FILE_INVALID``. The toolkit writer always emits ``examples`` and,
when set, ``suggested_alias`` — keys the trusted direct-binding loader does not
accept — so those keys are dropped here. ``display`` is supported by the
loader and is preserved.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from apcore_kit.toolkit import YAMLWriter as ToolkitYAMLWriter

if TYPE_CHECKING:
    from apcore_kit.toolkit import ScannedModule

# Keys the toolkit writer emits that apcore's BindingLoader rejects.
_DROP_KEYS = ("examples", "suggested_alias")


class YAMLWriter(ToolkitYAMLWriter):
    """Generate binding files compatible with ``apcore_kit.toolkit.BindingLoader``."""

    def _build_binding(self, module: ScannedModule) -> dict[str, Any]:
        binding = super()._build_binding(module)
        for entry in binding.get("bindings", []):
            for key in _DROP_KEYS:
                entry.pop(key, None)
        return binding


__all__ = ["YAMLWriter"]
