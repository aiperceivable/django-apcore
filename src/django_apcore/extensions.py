"""Django discovery and validation helpers for APCore.

APCore 0.35 / APCore Kit 0.3 removed the Core ``ExtensionManager`` and the
``Discoverer`` / ``ModuleValidator`` extension points. Framework adapters now
perform discovery explicitly through ``apcore_kit.toolkit`` and register the
resulting modules into the Core ``Registry``.

This module keeps the Django-specific pieces of that flow:

* :class:`DjangoDiscoverer` loads YAML binding files from ``APCORE_MODULE_DIR``
  and ``@module``-decorated functions from ``INSTALLED_APPS``'s
  ``apcore_modules`` packages, adapting Django view functions (leading
  ``request`` parameter) for APCore invocation.
* :class:`DjangoModuleValidator` is the module-id validator that can be attached
  to a Core ``Registry`` via ``Registry.set_validator(...)``.
* :class:`ExtensionSetup` and :func:`setup_extensions` replace the retired
  ``ExtensionManager`` with an explicit, immutable governance/discovery bundle.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from apcore_kit.core.registry import MAX_MODULE_ID_LENGTH, RESERVED_WORDS

if TYPE_CHECKING:
    from apcore_kit.core import Registry

    from django_apcore.settings import ApcoreSettings

logger = logging.getLogger("django_apcore")


class DjangoDiscoverer:
    """Discovers apcore modules from Django project structure.

    Discovery sources (in order):
    1. YAML binding files from ``APCORE_MODULE_DIR`` matching
       ``APCORE_BINDING_PATTERN``
    2. ``@module``-decorated functions from ``INSTALLED_APPS``
       ``apcore_modules`` submodules
    """

    def __init__(self, settings: ApcoreSettings) -> None:
        self._settings = settings

    def discover(self, roots: list[str] | None = None) -> list[dict[str, Any]]:
        """Discover modules from Django project structure.

        Args:
            roots: Root directories to search. Django-specific sources are added
                on top of the configured module directory; currently ``roots``
                is accepted for backwards compatibility with the retired
                Core discoverer protocol.

        Returns:
            List of dicts with ``module_id`` and ``module`` keys.
        """
        del roots
        discovered: list[dict[str, Any]] = []
        module_dir = Path(self._settings.module_dir)
        if module_dir.exists() and module_dir.is_dir():
            discovered.extend(self._load_bindings(module_dir))
        discovered.extend(self._scan_installed_apps())
        return discovered

    def register_into(
        self,
        registry: Registry,
        *,
        validator: DjangoModuleValidator | None = None,
    ) -> int:
        """Discover modules and register them into *registry*.

        Returns:
            The number of modules registered.
        """
        count = 0
        for entry in self.discover():
            module_id = entry["module_id"]
            module = entry["module"]
            if validator is not None:
                errors = validator.validate(module)
                if errors:
                    logger.warning(
                        "Skipping module %s: %s",
                        module_id,
                        "; ".join(errors),
                    )
                    continue
            # Re-discovery is idempotent: replace an existing module instead of
            # failing with DUPLICATE_MODULE_ID.
            if registry.has(module_id):
                with contextlib.suppress(Exception):
                    registry.unregister(module_id)
            try:
                registry.register(module_id, module)
                count += 1
            except Exception:
                logger.warning(
                    "Failed to register discovered module %s",
                    module_id,
                    exc_info=True,
                )
        return count

    def _load_bindings(self, module_dir: Path) -> list[dict[str, Any]]:
        """Load YAML binding files from the module directory."""
        results: list[dict[str, Any]] = []
        try:
            from apcore_kit.core import FunctionModule, Registry
            from apcore_kit.toolkit import BindingLoader

            temp_registry = Registry()
            loader = BindingLoader()
            modules = loader.load_binding_dir(
                str(module_dir),
                temp_registry,
                pattern=self._settings.binding_pattern,
            )
            if modules:
                for fm in modules:
                    fm = self._adapt_view_module(fm, FunctionModule)
                    results.append({"module_id": fm.module_id, "module": fm})
            logger.info(
                "Discovered %d binding modules from %s",
                len(results),
                module_dir,
            )
        except ImportError:
            logger.warning(
                "APCore Kit BindingLoader not available; skipping binding files"
            )
        except Exception:
            logger.exception("Error loading binding files from %s", module_dir)
        return results

    @staticmethod
    def _adapt_view_module(fm: Any, function_module_cls: type) -> Any:
        """Wrap a Django view function so it can be called via APCore.

        Uses APCore Kit's ``flatten_pydantic_params`` to handle Pydantic
        body parameters, and adds a thin wrapper that:

        1. Supplies a dummy ``HttpRequest`` for the ``request`` parameter.
        2. Flattens Pydantic model kwargs via ``flatten_pydantic_params``.
        3. Unwraps ``(status_code, data)`` tuple returns used by django-ninja.
        """
        import inspect

        func = fm._func  # noqa: SLF001
        sig = inspect.signature(func)
        params = list(sig.parameters.keys())

        # Only adapt functions whose first parameter is 'request'
        if not params or params[0] != "request":
            # Still apply Pydantic flattening for non-view functions
            try:
                from apcore_kit.toolkit import flatten_pydantic_params

                flattened = flatten_pydantic_params(func)
                if flattened is not func:
                    return function_module_cls(
                        func=flattened,
                        module_id=fm.module_id,
                        description=fm.description,
                        documentation=getattr(fm, "documentation", None),
                        tags=fm.tags,
                        version=fm.version,
                        annotations=getattr(fm, "annotations", None),
                        metadata=getattr(fm, "metadata", None),
                        display=getattr(fm, "display", None),
                        examples=getattr(fm, "examples", None),
                        input_schema=fm.input_schema,
                        output_schema=fm.output_schema,
                        # apcore 0.33.0 added resources (e.g. a per-module
                        # timeout); rebuilding the module must not drop it.
                        resources=getattr(fm, "resources", None),
                    )
            except ImportError:
                pass
            return fm

        # For view functions: strip 'request' param and flatten Pydantic models
        from django_apcore.output.registry_writer import _adapt_view_func

        adapted = _adapt_view_func(func)

        # Apply Pydantic flattening to the adapted function
        try:
            from apcore_kit.toolkit import flatten_pydantic_params

            adapted = flatten_pydantic_params(adapted)
        except ImportError:
            pass

        return function_module_cls(
            func=adapted,
            module_id=fm.module_id,
            description=fm.description,
            documentation=getattr(fm, "documentation", None),
            tags=fm.tags,
            version=fm.version,
            annotations=getattr(fm, "annotations", None),
            metadata=getattr(fm, "metadata", None),
            display=getattr(fm, "display", None),
            examples=getattr(fm, "examples", None),
            input_schema=fm.input_schema,
            output_schema=fm.output_schema,
            # apcore 0.33.0 added resources (e.g. a per-module timeout);
            # rebuilding the module must not drop it.
            resources=getattr(fm, "resources", None),
        )

    def _scan_installed_apps(self) -> list[dict[str, Any]]:
        """Scan INSTALLED_APPS for apcore_modules submodules."""
        results: list[dict[str, Any]] = []
        try:
            from django.apps import apps

            for app_config in apps.get_app_configs():
                module_name = f"{app_config.name}.apcore_modules"
                try:
                    module = importlib.import_module(module_name)
                    for attr_name in dir(module):
                        obj = getattr(module, attr_name)
                        if callable(obj) and hasattr(obj, "apcore_module"):
                            fm = obj.apcore_module
                            results.append({"module_id": fm.module_id, "module": fm})
                except ImportError:
                    continue
                except Exception:
                    logger.warning("Error scanning %s", module_name, exc_info=True)
        except Exception:
            logger.warning("Error scanning installed apps", exc_info=True)
        return results


class DjangoModuleValidator:
    """Validates modules against Django-specific rules.

    Implements Core's ``ModuleValidator`` protocol and can be installed with
    ``Registry.set_validator(DjangoModuleValidator(...))``.

    Checks:
    - module_id attribute exists
    - module_id does not contain reserved words
    - module_id does not exceed MAX_MODULE_ID_LENGTH
    - Delegates to any extra validators
    """

    def __init__(self, extra_validators: list[Any] | None = None) -> None:
        self._extra = extra_validators or []

    def validate(self, module: Any) -> list[str]:
        """Validate a module against Django-specific rules.

        Args:
            module: The module object to validate. Expected to have a
                ``module_id`` attribute.

        Returns:
            List of error strings. Empty list means valid.
        """
        errors: list[str] = []
        module_id = getattr(module, "module_id", None)
        if module_id is None:
            errors.append("Module has no module_id attribute")
            return errors

        # Check reserved words
        parts = module_id.split(".")
        for part in parts:
            if part in RESERVED_WORDS:
                errors.append(
                    f"Module ID '{module_id}' contains reserved word '{part}'"
                )

        # Check length
        if len(module_id) > MAX_MODULE_ID_LENGTH:
            errors.append(
                f"Module ID '{module_id}' exceeds max length "
                f"({len(module_id)} > {MAX_MODULE_ID_LENGTH})"
            )

        # Delegate to extra validators
        for validator in self._extra:
            try:
                extra_errors = validator.validate(module)
                errors.extend(extra_errors)
            except Exception:
                logger.warning(
                    "Extra validator %s raised an error",
                    type(validator).__name__,
                    exc_info=True,
                )

        return errors


@dataclass
class ExtensionSetup:
    """Explicit discovery and governance assembly for the Django adapter.

    Replaces the removed ``ExtensionManager``. ``get_executor()`` consumes the
    discoverer/validator and wires ``authorizer`` (built from the Kit ``ACL``)
    into the governed Core ``Executor`` constructor.
    """

    discoverer: DjangoDiscoverer
    module_validator: DjangoModuleValidator
    acl: Any | None = None
    authorizer: Any | None = None

    def get(self, name: str) -> Any | None:
        """Compatibility accessor for the previous manager's named lookups."""
        return {
            "discoverer": self.discoverer,
            "module_validator": self.module_validator,
            "acl": self.acl,
            "authorizer": self.authorizer,
        }.get(name)


def setup_extensions(settings: ApcoreSettings) -> ExtensionSetup:
    """Build the explicit extension/governance assembly from Django settings.

    Retired middleware and tracing exporters are ignored with a warning; ACL
    rules are loaded via ``apcore_kit.config.ACL`` and wrapped in the official
    ``ACLAuthorizer``.
    """
    discoverer = DjangoDiscoverer(settings)
    extra_validators = _resolve_extra_validators(settings.module_validators)
    module_validator = DjangoModuleValidator(extra_validators)

    if getattr(settings, "middlewares", None):
        logger.warning(
            "APCORE_MIDDLEWARES=%s is retired in APCore 0.35; Middleware classes "
            "were removed. Use typed extensions (admission_guards / "
            "outcome_observers) instead; ignoring.",
            settings.middlewares,
        )
    if getattr(settings, "tracing", None):
        logger.warning(
            "APCORE_TRACING is retired in APCore 0.35; tracing middleware and "
            "span exporters were removed. Configure OpenTelemetry in your "
            "application instead; ignoring."
        )

    acl = None
    authorizer = None
    acl_path = getattr(settings, "acl_path", None)
    if acl_path:
        try:
            from apcore_kit.config import ACL, ACLAuthorizer

            acl = ACL.load(acl_path)
            authorizer = ACLAuthorizer(acl)
        except Exception:
            logger.exception("Failed to load ACL from %s", acl_path)

    return ExtensionSetup(
        discoverer=discoverer,
        module_validator=module_validator,
        acl=acl,
        authorizer=authorizer,
    )


def _resolve_extra_validators(paths: list[str]) -> list[Any]:
    """Import and instantiate extra module validator classes."""
    validators = []
    for path in paths:
        v = _import_and_instantiate(path)
        if v is not None:
            validators.append(v)
    return validators


def _import_and_instantiate(dotted_path: str) -> Any | None:
    """Import a class by dotted path and instantiate it with no arguments."""
    try:
        module_path, class_name = dotted_path.rsplit(".", 1)
        mod = importlib.import_module(module_path)
        cls = getattr(mod, class_name)
        return cls()
    except Exception:
        logger.warning("Failed to import %s", dotted_path, exc_info=True)
        return None
