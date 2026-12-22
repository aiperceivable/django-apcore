"""Singleton apcore Registry and Executor wrappers for Django.

Provides process-level singletons for Registry, Extensions, Executor, and
ContextFactory, all lazily created on first access. Thread-safe via module-level
locks protecting singleton creation.

APCore 0.35 removed ``ExtensionManager`` and made governance explicit: the
Executor receives its ``Authorizer`` (Kit ``ACLAuthorizer``), execution settings,
and Step 11 ``OutcomeObserver`` instances in its constructor.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
import threading
from typing import Any

from apcore_kit.core import Registry

logger = logging.getLogger("django_apcore")

_RETIRED_CONFIG_KEYS = ("pipeline", "mcp.pipeline", "middleware", "mcp.middleware")

_registry: Registry | None = None
_lock = threading.Lock()

_extensions: Any = None
_extensions_lock = threading.Lock()

_executor: Any = None
_executor_lock = threading.Lock()

_context_factory: Any = None
_context_factory_lock = threading.Lock()

_metrics_collector: Any = None
_metrics_collector_lock = threading.Lock()
_metrics_detach: Any = None

_observability_data: dict[str, Any] | None = None
_observability_lock = threading.Lock()

_embedded_server: Any = None
_embedded_server_lock = threading.Lock()


def get_registry() -> Registry:
    """Return the singleton apcore Registry for this Django process.

    The registry is lazily created on first call. It is populated by
    ApcoreAppConfig.ready() auto-discovery if APCORE_AUTO_DISCOVER is True.

    Returns:
        The shared apcore Registry instance.
    """
    global _registry
    if _registry is None:
        with _lock:
            if _registry is None:
                logger.debug("Creating new apcore Registry instance")
                _registry = Registry()
    return _registry


def get_extensions() -> Any:
    """Return the singleton explicit extension assembly for this process."""
    global _extensions
    if _extensions is None:
        with _extensions_lock:
            if _extensions is None:
                from django_apcore.extensions import setup_extensions
                from django_apcore.settings import get_apcore_settings

                settings = get_apcore_settings()
                _extensions = setup_extensions(settings)
                logger.debug("Created extension setup via setup_extensions()")
    return _extensions


def get_extension_manager() -> Any:
    """Return the extension assembly singleton.

    Deprecated name kept for backwards compatibility: ``ExtensionManager`` was
    removed in APCore 0.35; the returned object is a plain
    :class:`~django_apcore.extensions.ExtensionSetup`.
    """
    return get_extensions()


def _get_observability_data() -> dict[str, Any]:
    """Return the cached observability assembly (observers + collectors)."""
    global _observability_data
    if _observability_data is None:
        with _observability_lock:
            if _observability_data is None:
                from django_apcore.observability import setup_observability
                from django_apcore.settings import get_apcore_settings

                settings = get_apcore_settings()
                collector = get_metrics_collector() if settings.metrics else None
                data: dict[str, Any] = {}
                setup_observability(settings, data, metrics_collector=collector)
                _observability_data = data
    return _observability_data


def _contains_key(data: dict[str, Any], dotted: str) -> bool:
    """Return True if *dotted* is declared either nested or as a literal key."""
    if dotted in data:
        return True
    current: Any = data
    for segment in dotted.split("."):
        if not isinstance(current, dict) or segment not in current:
            return False
        current = current[segment]
    return True


def _resolve_executor_settings(data: dict[str, Any] | None) -> Any:
    """Compile ``APCORE_EXECUTOR_CONFIG`` into Core ``ExecutorSettings``.

    Retired pipeline/middleware config keys fail closed with ``CONFIG_INVALID``.
    """
    if data is None:
        return None
    for retired in _RETIRED_CONFIG_KEYS:
        if _contains_key(data, retired):
            from apcore_kit.core import InvalidInputError

            raise InvalidInputError(
                code="CONFIG_INVALID",
                message=(
                    f"Retired configuration key '{retired}' is not supported in "
                    "APCore Kit 0.3. Use typed execution extensions instead."
                ),
            )
    from apcore_kit.config import Config

    config = Config(data=data)
    # Compile only real Config instances; a mocked Config (e.g. in tests)
    # still records construction without feeding mock values into validation.
    from apcore_kit.config.config import Config as _ConfigClass
    from apcore_kit.config.executor_settings import compile_executor_settings

    if isinstance(config, _ConfigClass):
        return compile_executor_settings(config)
    return None


def get_executor() -> Any:
    """Return the singleton governed apcore Executor for this Django process.

    The executor is lazily created on first call with explicit constructor
    governance: ``ACLAuthorizer(ACL.load(...))`` from ``APCORE_ACL_PATH``,
    metrics/logging/error-history/usage observers as Step 11
    ``outcome_observers``, and compiled ``APCORE_EXECUTOR_CONFIG`` settings. A
    pure local executor (no ACL) opts into ``local_zero_config=True``; audit is
    disabled explicitly because Django settings expose no audit sink.

    Returns:
        The shared apcore Executor instance.
    """
    global _executor, _metrics_detach
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                from apcore_kit.core import Executor

                from django_apcore.settings import get_apcore_settings

                settings = get_apcore_settings()
                registry = get_registry()
                extensions = get_extensions()
                if getattr(extensions, "module_validator", None) is not None:
                    registry.set_validator(extensions.module_validator)

                observability = _get_observability_data()
                authorizer = getattr(extensions, "authorizer", None)
                executor_settings = _resolve_executor_settings(settings.executor_config)

                _executor = Executor(
                    registry,
                    authorizer=authorizer,
                    settings=executor_settings,
                    outcome_observers=list(observability.get("outcome_observers", [])),
                    # ApcoreSettings has no audit sink configuration, so audit is
                    # disabled explicitly. A pure local executor (no ACL) also
                    # opts into zero-config local assembly.
                    audit_disabled=True,
                    local_zero_config=authorizer is None,
                )

                metrics_collector = observability.get("metrics_collector")
                if metrics_collector is not None and hasattr(
                    metrics_collector, "attach_registry"
                ):
                    with contextlib.suppress(Exception):
                        _metrics_detach = metrics_collector.attach_registry(registry)

                logger.debug(
                    "Created governed apcore.Executor (authorizer=%s, observers=%d)",
                    type(authorizer).__name__ if authorizer is not None else None,
                    len(observability.get("outcome_observers", [])),
                )
    return _executor


def _resolve_dotted_callable(dotted_path: str | None) -> Any | None:
    """Resolve a dotted path (e.g. ``apcore_kit.toolkit.to_markdown``) to an object.

    Returns None if the path is empty or cannot be imported/resolved. Mirrors
    the resolver used by the ``apcore_serve`` command so the embedded server
    interprets ``APCORE_OUTPUT_FORMATTER`` identically.
    """
    if not dotted_path:
        return None
    try:
        from apcore_kit.toolkit import resolve_formatter_target

        return resolve_formatter_target(dotted_path)
    except (ImportError, AttributeError, ValueError):
        return None


def build_jwt_authenticator(settings: Any) -> Any | None:
    """Build a JWT authenticator from settings, or None when no secret is set."""
    if getattr(settings, "jwt_secret", None) is None:
        return None
    try:
        from apcore_kit.mcp import JWTAuthenticator
    except ImportError:
        logger.warning(
            "APCore Kit MCP extra is required for JWT authentication; "
            "APCORE_JWT_SECRET will be ignored"
        )
        return None
    return JWTAuthenticator(
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )


def compile_network_entry(
    registry: Any | None = None,
    *,
    authenticator: Any,
    approval_handler: Any | None = None,
) -> Any:
    """Compile a remote-governance-ready Core BoundEntry for HTTP/SSE MCP.

    APCore Kit 0.3 rejects network MCP serving with a plain Registry/Executor;
    it requires a live Authorized remote BoundEntry, an authenticator, and a
    real fail-closed AuditSink.
    """
    if authenticator is None or not callable(
        getattr(authenticator, "authenticate", None)
    ):
        raise ValueError(
            "Network MCP transports require JWT authentication "
            "(set APCORE_JWT_SECRET or pass --jwt-secret)."
        )
    extensions = get_extensions()
    if (
        getattr(extensions, "acl", None) is None
        or getattr(extensions, "authorizer", None) is None
    ):
        raise ValueError(
            "Network MCP transports require an ACL policy "
            "(set APCORE_ACL_PATH to a valid ACL YAML file)."
        )

    from apcore_kit.core import EntrySpec, InMemoryAuditSink
    from apcore_kit.core.entry import compile_bound_entry

    from django_apcore.settings import get_apcore_settings

    settings = get_apcore_settings()
    observability = _get_observability_data()
    executor_settings = _resolve_executor_settings(settings.executor_config)
    spec = EntrySpec(
        mode="authorized",
        remote=True,
        audit="required",
    )
    kwargs: dict[str, Any] = {
        "authorizer": extensions.authorizer,
        "audit_sink": InMemoryAuditSink(),
        "identity_source": authenticator,
        "approval_handler": approval_handler,
        "outcome_observers": list(observability.get("outcome_observers", [])),
    }
    if executor_settings is not None:
        kwargs["settings_provider"] = lambda: executor_settings
    return compile_bound_entry(
        registry if registry is not None else get_registry(),
        spec,
        **kwargs,
    )


def get_metrics_collector() -> Any | None:
    """Return the singleton MetricsCollector, or None if metrics disabled.

    Returns:
        MetricsCollector instance or None.
    """
    global _metrics_collector
    if _metrics_collector is None:
        with _metrics_collector_lock:
            if _metrics_collector is None:
                from django_apcore.settings import get_apcore_settings

                settings = get_apcore_settings()
                if not settings.metrics:
                    return None
                _metrics_collector = _create_metrics_collector(settings.metrics)
    return _metrics_collector


def _create_metrics_collector(config: bool | dict[str, Any]) -> Any:
    """Create a MetricsCollector from settings.

    Args:
        config: True for defaults, or a dict with buckets.

    Returns:
        A MetricsCollector instance.
    """
    from apcore_kit.ops import MetricsCollector

    if config is True:
        return MetricsCollector()

    assert isinstance(config, dict)
    kwargs: dict[str, Any] = {}
    if "buckets" in config:
        kwargs["buckets"] = config["buckets"]
    return MetricsCollector(**kwargs)


def _reset_metrics_collector() -> None:
    """Reset the singleton metrics collector. For testing only."""
    global _metrics_collector, _metrics_detach, _observability_data
    with _metrics_collector_lock:
        if callable(_metrics_detach):
            with contextlib.suppress(Exception):
                _metrics_detach()
        _metrics_detach = None
        _metrics_collector = None
    with _observability_lock:
        _observability_data = None


def _reset_observability() -> None:
    """Reset cached observability observers/collectors. For testing only."""
    global _observability_data
    with _observability_lock:
        _observability_data = None


def start_embedded_server() -> Any | None:
    """Start the embedded MCP server if configured.

    Creates an MCPServer, calls ``.start()``, and returns the instance.
    Returns None if ``APCORE_EMBEDDED_SERVER`` is not configured or the
    APCore Kit MCP extra is not installed.
    """
    global _embedded_server
    if _embedded_server is not None:
        return _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            return _embedded_server

        from django_apcore.settings import get_apcore_settings

        settings = get_apcore_settings()
        if not settings.embedded_server:
            return None

        try:
            from apcore_kit.mcp import MCPServer
        except ImportError:
            logger.warning(
                "APCore Kit MCP extra is not installed; "
                "cannot start embedded MCP server. "
                "Install with: pip install django-apcore[mcp]"
            )
            return None

        # Resolve config
        config = (
            settings.embedded_server
            if isinstance(settings.embedded_server, dict)
            else {}
        )
        transport = config.get("transport", settings.serve_transport)
        host = config.get("host", settings.serve_host)
        port = config.get("port", settings.serve_port)
        name = config.get("name", settings.server_name)
        version = config.get("version", settings.server_version)

        # Auto-detect executor vs registry
        use_executor = (
            settings.middlewares
            or settings.acl_path
            or settings.executor_config
            or settings.observability_logging
            or settings.tracing
            or settings.metrics
        )

        registry_or_executor = get_executor() if use_executor else get_registry()

        kwargs: dict[str, Any] = {
            "transport": transport,
            "host": host,
            "port": port,
            "name": name,
        }
        if version is not None:
            kwargs["version"] = version

        metrics_collector = get_metrics_collector()
        if metrics_collector is not None:
            kwargs["metrics_collector"] = metrics_collector
        if settings.serve_validate_inputs or settings.validate_inputs:
            kwargs["validate_inputs"] = True
        if settings.serve_tags:
            kwargs["tags"] = settings.serve_tags
        if settings.serve_prefix:
            kwargs["prefix"] = settings.serve_prefix

        # Async task bridge: size the in-process task manager from the same
        # APCORE_TASK_* settings used by AsyncTaskManager.
        kwargs["async_max_concurrent"] = settings.task_max_concurrent
        kwargs["async_max_tasks"] = settings.task_max_tasks

        # JWT authentication. MCPServer defaults ``require_auth=True``, so we
        # must opt out explicitly when no authenticator is configured —
        # otherwise the embedded server would reject every request.
        authenticator = build_jwt_authenticator(settings)
        if authenticator is not None:
            kwargs["authenticator"] = authenticator
            kwargs["require_auth"] = True
        else:
            kwargs["require_auth"] = False

        # Network transports require a remote-governance-ready BoundEntry.
        if transport in ("streamable-http", "sse"):
            if authenticator is None:
                raise ValueError(
                    "Embedded MCP over HTTP/SSE requires JWT authentication "
                    "(set APCORE_JWT_SECRET)."
                )
            registry_or_executor = compile_network_entry(
                get_registry(),
                authenticator=authenticator,
                approval_handler=kwargs.get("approval_handler"),
            )

        # Pipeline / output features.
        output_formatter = _resolve_dotted_callable(settings.output_formatter)
        if settings.output_formatter and output_formatter is None:
            logger.warning(
                "Could not resolve APCORE_OUTPUT_FORMATTER '%s'; the embedded "
                "MCP server will emit raw JSON.",
                settings.output_formatter,
            )
        if output_formatter is not None:
            kwargs["output_formatter"] = output_formatter
        if settings.serve_output_format is not None:
            kwargs["output_format"] = settings.serve_output_format
        if settings.serve_strategy is not None:
            logger.warning(
                "APCORE_SERVE_STRATEGY is retired in APCore 0.35 / APCore Kit "
                "0.3: the governed 11-step pipeline is fixed. Ignoring %r.",
                settings.serve_strategy,
            )
        if settings.serve_observability:
            kwargs["observability"] = True
        # ``redact_output`` defaults to True in MCPServer; only override to
        # disable it (APCORE_SERVE_REDACT_OUTPUT = False).
        if settings.serve_redact_output is False:
            kwargs["redact_output"] = False
        if settings.serve_trace:
            kwargs["trace"] = True

        # Explorer UI. Only meaningful for HTTP transports; MCPServer ignores it
        # for stdio.
        if settings.explorer_enabled:
            kwargs["explorer"] = True
            kwargs["explorer_prefix"] = settings.explorer_prefix
            if settings.explorer_allow_execute:
                kwargs["allow_execute"] = True
            if settings.explorer_title is not None:
                kwargs["explorer_title"] = settings.explorer_title
            if settings.explorer_project_name is not None:
                kwargs["explorer_project_name"] = settings.explorer_project_name
            if settings.explorer_project_url is not None:
                kwargs["explorer_project_url"] = settings.explorer_project_url

        server = MCPServer(registry_or_executor, **kwargs)
        server.start()
        _embedded_server = server
        logger.info(
            "Embedded MCP server started (%s on %s:%d)",
            transport,
            host,
            port,
        )
        return _embedded_server


def stop_embedded_server() -> None:
    """Stop the embedded MCP server if running."""
    global _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            try:
                _embedded_server.stop()
            except Exception:
                logger.warning(
                    "Error stopping embedded MCP server",
                    exc_info=True,
                )
            _embedded_server = None


def _reset_embedded_server() -> None:
    """Reset the embedded server singleton. For testing only."""
    global _embedded_server
    with _embedded_server_lock:
        if _embedded_server is not None:
            with contextlib.suppress(Exception):
                _embedded_server.stop()
        _embedded_server = None


def get_context_factory() -> Any:
    """Return the singleton ContextFactory for this Django process.

    Resolves the factory from ``APCORE_CONTEXT_FACTORY`` setting.  When the
    setting is *not* configured, the built-in ``DjangoContextFactory`` is
    returned so that Django views calling ``Executor.call()`` directly always
    get a properly populated ``Context`` with the current user's identity.

    Usage from a Django view::

        from django_apcore.registry import get_context_factory, get_executor

        factory = get_context_factory()
        ctx = factory.create_context(request)
        result = get_executor().call("my.module", inputs, context=ctx)

    Returns:
        An object implementing the ``ContextFactory`` protocol
        (``create_context(request) -> Context``).
    """
    global _context_factory
    if _context_factory is None:
        with _context_factory_lock:
            if _context_factory is None:
                from django_apcore.settings import get_apcore_settings

                settings = get_apcore_settings()
                if settings.context_factory is not None:
                    module_path, class_name = settings.context_factory.rsplit(".", 1)
                    mod = importlib.import_module(module_path)
                    cls = getattr(mod, class_name)
                    _context_factory = cls()
                else:
                    from django_apcore.context import (
                        DjangoContextFactory,
                    )

                    _context_factory = DjangoContextFactory()
                logger.debug(
                    "Created ContextFactory: %s",
                    type(_context_factory).__name__,
                )
    return _context_factory


def _reset_context_factory() -> None:
    """Reset the singleton context factory. For testing only."""
    global _context_factory
    with _context_factory_lock:
        _context_factory = None


def _reset_executor() -> None:
    """Reset the singleton executor. For testing only."""
    global _executor
    with _executor_lock:
        _executor = None


def _reset_extensions() -> None:
    """Reset the singleton extension setup. For testing only."""
    global _extensions
    with _extensions_lock:
        _extensions = None


def _reset_extension_manager() -> None:
    """Reset the singleton extension setup. For testing only."""
    _reset_extensions()


def _reset_registry() -> None:
    """Reset the singleton registry. For testing only.

    This causes the next call to get_registry() to create a fresh
    Registry instance. Also resets extensions, executor, context factory,
    metrics collector, observability, and embedded server since they depend on
    the registry.
    """
    global _registry
    with _lock:
        _registry = None
    _reset_extensions()
    _reset_executor()
    _reset_context_factory()
    _reset_metrics_collector()
    _reset_observability()
    _reset_embedded_server()
