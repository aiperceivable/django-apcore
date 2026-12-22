"""django-apcore: Django integration for APCore.

Scan existing REST APIs and serve them as MCP tools for AI agents.

Usage::

    from django_apcore import DjangoApcore

    app = DjangoApcore()
    result = app.call("users.list", {"page": 1}, request=request)
"""

from importlib.metadata import version as _get_version

from apcore_kit.config import ACL, ACLAuthorizer, ACLRule, Config
from apcore_kit.core import (
    ACLDeniedError,
    ApprovalHandler,
    ApprovalRequest,
    ApprovalResult,
    CancelToken,
    Context,
    ExecutionCancelledError,
    Executor,
    FunctionModule,
    Identity,
    InMemoryApprovalHandler,
    InvalidInputError,
    ModuleAnnotations,
    ModuleDescriptor,
    ModuleDisabledError,
    ModuleError,
    ModuleExample,
    ModuleNotFoundError,  # noqa: A004
    PreflightResult,
    Registry,
    SchemaValidationError,
)
from apcore_kit.core.decorator import module
from apcore_kit.ops import register_sys_modules
from apcore_kit.runtime import ApCoreEvent, EventEmitter, EventSubscriber

from django_apcore.client import DjangoApcore


def __getattr__(name: str) -> object:
    """Lazy imports for optional-dependency types."""
    if name == "HTTPProxyRegistryWriter":
        from apcore_kit.toolkit import HTTPProxyRegistryWriter

        return HTTPProxyRegistryWriter
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


try:
    __version__ = _get_version("django-apcore")
except Exception:
    __version__ = "unknown"

__all__ = [
    "DjangoApcore",
    "__version__",
    "module",
    "ACL",
    "ACLRule",
    "ACLAuthorizer",
    "Config",
    "Context",
    "Executor",
    "Identity",
    "ModuleAnnotations",
    "ModuleDescriptor",
    "Registry",
    # Approval system
    "ApprovalHandler",
    "InMemoryApprovalHandler",
    "ApprovalRequest",
    "ApprovalResult",
    # Cancellation
    "CancelToken",
    # Events
    "EventEmitter",
    "EventSubscriber",
    "ApCoreEvent",
    # Preflight
    "PreflightResult",
    # Module types
    "FunctionModule",
    "ModuleExample",
    # Errors
    "ModuleError",
    "ModuleNotFoundError",
    "ModuleDisabledError",
    "ACLDeniedError",
    "SchemaValidationError",
    "InvalidInputError",
    "ExecutionCancelledError",
    # System modules
    "register_sys_modules",
    # Output writers (lazy)
    "HTTPProxyRegistryWriter",
]
