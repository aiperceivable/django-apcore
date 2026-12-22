"""DjangoApcore: Unified entry point for django-apcore.

Consolidates Registry, Executor, ContextFactory, TaskManager, and MCP
serving into a single class with a Django-aware API. Follows the same
pattern as ``apcore_kit.core.APCore`` and ``apcore_kit.mcp.APCoreMCP``.

Usage::

    from django_apcore import DjangoApcore

    app = DjangoApcore()

    # Call a module from a Django view
    result = app.call("users.list", {"page": 1}, request=request)

    # Async call
    result = await app.call_async("users.list", {"page": 1}, request=request)

    # Stream
    async for chunk in app.stream("ai.chat", {"prompt": "hello"}, request=request):
        ...

    # Register a module
    @app.module(id="math.add")
    def add(a: int, b: int) -> int:
        return a + b

    # Scan endpoints
    modules = app.scan(source="ninja")

    # Start MCP server
    app.serve(transport="streamable-http", port=9090, explorer=True)

    # Export OpenAI tools
    tools = app.to_openai_tools()
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

logger = logging.getLogger("django_apcore")

_instance: DjangoApcore | None = None
_instance_lock = threading.Lock()


class DjangoApcore:
    """Unified entry point for django-apcore.

    Provides a single object to access all django-apcore functionality:
    Registry, Executor, context mapping, task management, scanning,
    MCP serving, and OpenAI export.

    All singletons from ``django_apcore.registry`` are lazily accessed
    via properties, so this class integrates seamlessly with Django's
    app lifecycle.
    """

    def __init__(self) -> None:
        """Create a DjangoApcore instance.

        Configuration is read from Django's ``APCORE_*`` settings.
        No arguments needed — everything is resolved from settings.
        """

    # ------------------------------------------------------------------
    # Properties — lazy access to singletons
    # ------------------------------------------------------------------

    @property
    def registry(self) -> Any:
        """The apcore Registry singleton."""
        from django_apcore.registry import get_registry

        return get_registry()

    @property
    def executor(self) -> Any:
        """The apcore Executor singleton (with extensions applied)."""
        from django_apcore.registry import get_executor

        return get_executor()

    @property
    def extensions(self) -> Any:
        """The explicit extension assembly (discoverer, validator, ACL, authorizer)."""
        from django_apcore.registry import get_extensions

        return get_extensions()

    @property
    def extension_manager(self) -> Any:
        """Deprecated alias for :attr:`extensions`.

        ``ExtensionManager`` was removed in APCore 0.35; this returns the plain
        :class:`~django_apcore.extensions.ExtensionSetup` bundle.
        """
        return self.extensions

    @property
    def context_factory(self) -> Any:
        """The ContextFactory singleton for Django request → apcore Context."""
        from django_apcore.registry import get_context_factory

        return get_context_factory()

    @property
    def metrics_collector(self) -> Any | None:
        """The MetricsCollector singleton, or None if metrics are disabled."""
        from django_apcore.registry import get_metrics_collector

        return get_metrics_collector()

    @property
    def task_manager(self) -> Any:
        """The AsyncTaskManager singleton."""
        from django_apcore.tasks import get_task_manager

        return get_task_manager()

    @property
    def settings(self) -> Any:
        """The validated ApcoreSettings dataclass."""
        from django_apcore.settings import get_apcore_settings

        return get_apcore_settings()

    # ------------------------------------------------------------------
    # Context helpers
    # ------------------------------------------------------------------

    def _resolve_context(
        self,
        request: Any = None,
        context: Any = None,
    ) -> Any:
        """Build an apcore Context from a Django request or explicit context.

        Args:
            request: Optional Django HttpRequest.
            context: Explicit apcore Context (takes precedence).

        Returns:
            An apcore Context, or None if neither is provided.
        """
        if context is not None:
            return context
        if request is not None:
            return self.context_factory.create_context(request)
        return None

    # ------------------------------------------------------------------
    # Module execution
    # ------------------------------------------------------------------

    def call(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> dict[str, Any]:
        """Execute a module synchronously.

        Args:
            module_id: The module identifier to call.
            inputs: Input dict for the module.
            request: Optional Django HttpRequest (auto-builds context).
            context: Explicit apcore Context (takes precedence over request).

        Returns:
            The module result dict.
        """
        ctx = self._resolve_context(request, context)
        return self.executor.call(module_id, inputs or {}, context=ctx)

    async def call_async(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> dict[str, Any]:
        """Execute a module asynchronously.

        Args:
            module_id: The module identifier to call.
            inputs: Input dict for the module.
            request: Optional Django HttpRequest (auto-builds context).
            context: Explicit apcore Context (takes precedence over request).

        Returns:
            The module result dict.
        """
        ctx = self._resolve_context(request, context)
        return await self.executor.call_async(module_id, inputs or {}, context=ctx)

    async def stream(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream a module's output asynchronously.

        Args:
            module_id: The module identifier to stream.
            inputs: Input dict for the module.
            request: Optional Django HttpRequest (auto-builds context).
            context: Explicit apcore Context (takes precedence over request).

        Yields:
            Chunk dicts from the streaming module.
        """
        ctx = self._resolve_context(request, context)
        async for chunk in self.executor.stream(module_id, inputs or {}, context=ctx):
            yield chunk

    def cancellable_call(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Execute a module with cooperative cancellation.

        Creates a CancelToken and optionally auto-cancels after timeout.

        Args:
            module_id: The module identifier to call.
            inputs: Input dict for the module.
            request: Optional Django HttpRequest.
            context: Explicit apcore Context.
            timeout: Timeout in seconds. Falls back to
                     APCORE_CANCEL_DEFAULT_TIMEOUT setting.

        Returns:
            The module result dict.
        """
        from django_apcore.shortcuts import cancellable_call

        return cancellable_call(
            module_id,
            inputs,
            request=request,
            context=context,
            timeout=timeout,
        )

    async def cancellable_call_async(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        request: Any = None,
        context: Any = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Execute a module asynchronously with cooperative cancellation.

        Args:
            module_id: The module identifier to call.
            inputs: Input dict for the module.
            request: Optional Django HttpRequest.
            context: Explicit apcore Context.
            timeout: Timeout in seconds.

        Returns:
            The module result dict.
        """
        from django_apcore.shortcuts import cancellable_call_async

        return await cancellable_call_async(
            module_id,
            inputs,
            request=request,
            context=context,
            timeout=timeout,
        )

    # ------------------------------------------------------------------
    # Module registration
    # ------------------------------------------------------------------

    def module(
        self,
        id: str | None = None,  # noqa: A002
        description: str | None = None,
        tags: list[str] | None = None,
        version: str = "1.0.0",
        **kwargs: Any,
    ) -> Callable:
        """Decorator to register a function as an apcore module.

        Usage::

            @app.module(id="math.add", tags=["math"])
            def add(a: int, b: int) -> int:
                return a + b

        Args:
            id: Module identifier. Defaults to function's qualified name.
            description: Human-readable description.
            tags: Categorization tags.
            version: Module version string.
            **kwargs: Additional arguments passed to
                ``apcore_kit.core.decorator.module()``.

        Returns:
            Decorator function.
        """
        from apcore_kit.core.decorator import module as apcore_module

        def decorator(func: Callable) -> Callable:
            inner = apcore_module(
                id=id,
                description=description,
                tags=tags,
                version=version,
                registry=self.registry,
                **kwargs,
            )
            return inner(func)

        return decorator

    def register(self, module_id: str, module_obj: Any) -> None:
        """Register a module object directly.

        Args:
            module_id: The ID to register the module under.
            module_obj: The module instance.
        """
        self.registry.register(module_id, module_obj)

    def list_modules(
        self,
        tags: list[str] | None = None,
        prefix: str | None = None,
    ) -> list[str]:
        """List registered module IDs, optionally filtered.

        Args:
            tags: Only include modules with all specified tags.
            prefix: Only include modules whose ID starts with this prefix.

        Returns:
            Sorted list of module ID strings.
        """
        return self.registry.list(tags=tags, prefix=prefix)

    def describe(self, module_id: str) -> str:
        """Get a module's description (for AI/LLM use).

        Args:
            module_id: The module to describe.

        Returns:
            Human-readable description.
        """
        return self.registry.describe(module_id)

    # ------------------------------------------------------------------
    # Task management
    # ------------------------------------------------------------------

    async def submit_task(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
        *,
        context: Any = None,
    ) -> str:
        """Submit an async task.

        Args:
            module_id: The module identifier to submit.
            inputs: Input dict for the module.
            context: Explicit apcore Context.

        Returns:
            A task_id string.
        """
        return await self.task_manager.submit(
            module_id,
            inputs or {},
            context=context,
        )

    def get_task_status(self, task_id: str) -> Any:
        """Query task status.

        Args:
            task_id: The task identifier.

        Returns:
            TaskInfo or None.
        """
        return self.task_manager.get_status(task_id)

    async def cancel_task(self, task_id: str) -> bool:
        """Cancel a running task.

        Args:
            task_id: The task identifier.

        Returns:
            True if cancelled, False otherwise.
        """
        return await self.task_manager.cancel(task_id)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------

    def scan(
        self,
        source: str = "ninja",
        *,
        include: str | None = None,
        exclude: str | None = None,
        for_proxy: bool = False,
    ) -> list[Any]:
        """Scan Django API endpoints and return ScannedModule instances.

        Args:
            source: Scanner source ('ninja' or 'drf').
            include: Regex pattern to include.
            exclude: Regex pattern to exclude.
            for_proxy: When ``True``, attach effective OpenAPI parameter
                metadata used by :meth:`create_cli` to validate HTTP forwarding.

        Returns:
            List of ScannedModule instances.
        """
        from django_apcore.scanners import get_scanner

        scanner = get_scanner(source)
        return scanner.scan(include=include, exclude=exclude, for_proxy=for_proxy)

    # ------------------------------------------------------------------
    # MCP serving
    # ------------------------------------------------------------------

    def serve(
        self,
        *,
        transport: str | None = None,
        host: str | None = None,
        port: int | None = None,
        name: str | None = None,
        explorer: bool | None = None,
        explorer_prefix: str | None = None,
        allow_execute: bool | None = None,
        **kwargs: Any,
    ) -> None:
        """Start an MCP server with registered modules.

        All arguments are optional — defaults come from Django settings.

        Args:
            transport: 'stdio', 'streamable-http', or 'sse'.
            host: Host address for HTTP transports.
            port: Port number for HTTP transports.
            name: MCP server name.
            explorer: Enable Tool Explorer UI.
            explorer_prefix: URL prefix for explorer.
            allow_execute: Allow execution from explorer.
            **kwargs: Additional arguments passed to apcore_kit.mcp.serve().
        """
        from django_apcore.management.commands.apcore_serve import serve

        s = self.settings
        # Settings-derived defaults for the pipeline / observability features
        # (apcore-mcp 0.13.0+). Explicit ``**kwargs`` always win.
        defaults: dict[str, Any] = {
            "output_format": s.serve_output_format,
            "strategy": s.serve_strategy,
            "observability": s.serve_observability,
            "redact_output": s.serve_redact_output,
            "trace": s.serve_trace,
            "explorer_title": s.explorer_title,
            "explorer_project_name": s.explorer_project_name,
            "explorer_project_url": s.explorer_project_url,
        }
        for key, value in defaults.items():
            kwargs.setdefault(key, value)

        serve(
            self.executor,
            transport=transport or s.serve_transport,
            host=host or s.serve_host,
            port=port if port is not None else s.serve_port,
            name=name or s.server_name,
            explorer=explorer if explorer is not None else s.explorer_enabled,
            explorer_prefix=(
                explorer_prefix if explorer_prefix is not None else s.explorer_prefix
            ),
            allow_execute=(
                allow_execute if allow_execute is not None else s.explorer_allow_execute
            ),
            **kwargs,
        )

    # ------------------------------------------------------------------
    # CLI generation
    # ------------------------------------------------------------------

    def create_cli(
        self,
        *,
        prog_name: str = "apcore-cli",
        title: str = "Django API",
        version: str = "0.0.0",
        base_url: str = "http://localhost:8000",
        auth_header_factory: Callable[[], dict[str, str]] | None = None,
        timeout: float = 60.0,
        scan_source: str = "ninja",
        include: str | None = None,
        exclude: str | None = None,
        binding_path: str | None = None,
        help_text_max_length: int = 1000,
        max_content_width: int | None = None,
        docs_url: str | None = None,
        verbose_help: bool = False,
        validate_proxy: bool = True,
    ) -> Any:
        """Create an apcore-cli Click group with all Django API routes as commands.

        Scans Django routes (via the ``ninja`` / ``drf`` scanners), registers them
        as HTTP proxy modules, and returns a Click group ready to be invoked. Each
        CLI command forwards requests to the running Django API at ``base_url``.

        Requires ``django-apcore[cli]`` (adds the APCore Kit CLI extra and ``click``).

        Args:
            prog_name: CLI program name shown in help text.
            title: Human-readable API title used in the CLI description.
            version: Version string for ``--version`` / man pages.
            base_url: Base URL of the running Django server the commands proxy to.
            auth_header_factory: Optional callable returning auth headers
                (e.g. ``{"Authorization": "Bearer xxx"}``).
            timeout: HTTP request timeout in seconds.
            scan_source: Scanner backend (``'ninja'`` or ``'drf'``).
            include: Regex pattern — only include matching module IDs.
            exclude: Regex pattern — skip matching module IDs.
            binding_path: Path to a ``.binding.yaml`` file or directory. When set,
                ``DisplayResolver`` applies the ``display`` overlay (alias,
                description, guidance) to scanned modules before commands are
                built (§5.13).
            help_text_max_length: Max characters for CLI help text per command.
            max_content_width: Max width for CLI help output; overrides Click's
                default when command names are long and truncate descriptions.
            docs_url: Base URL for online docs, embedded in ``--help`` and man pages.
            verbose_help: When ``True``, show built-in apcore options in ``--help``.
            validate_proxy: When ``True`` (default), resolve inherited OpenAPI
                parameters through APCore Kit's effective-parameter scanner
                and refuse to register operations that cannot be forwarded
                losslessly (for example a query parameter on a JSON-body
                method). Set ``False`` to keep the legacy best-effort proxy.

        Returns:
            A Click Group that can be invoked with ``cli(standalone_mode=True)``.

        Example::

            from django_apcore import DjangoApcore

            app = DjangoApcore()
            cli = app.create_cli(prog_name="myapp-cli", base_url="http://localhost:8000")
            cli(standalone_mode=True)
        """
        import sys

        try:
            from apcore_kit.cli import create_cli as _kit_create_cli
            from apcore_kit.cli import (
                set_docs_url,
                set_verbose_help,
            )
            from apcore_kit.cli.discovery import register_discovery_commands
        except ImportError:
            raise ImportError(
                "APCore Kit's CLI extra is required for create_cli(). "
                "Install with: pip install django-apcore[cli]"
            ) from None

        from apcore_kit.core import Executor, Registry
        from apcore_kit.toolkit import HTTPProxyRegistryWriter

        # apcore-cli module-level settings. Pre-parse sys.argv so --verbose /
        # --all-options also takes effect alongside --help (Click processes
        # --help before the group callback fires). The last create_cli() call wins.
        effective_verbose = (
            verbose_help
            or "--verbose" in sys.argv[1:]
            or "--all-options" in sys.argv[1:]
        )
        set_verbose_help(effective_verbose)
        set_docs_url(docs_url)

        # 1. Scan Django routes.
        modules = self.scan(
            source=scan_source,
            include=include,
            exclude=exclude,
            for_proxy=validate_proxy,
        )
        logger.info("Scanned %d API routes", len(modules))

        # 1b. Apply display overlay from binding.yaml (§5.13).
        if binding_path is not None:
            from apcore_kit.toolkit import DisplayResolver

            modules = DisplayResolver().resolve(modules, binding_path=binding_path)

        # 1c. Reject operations the HTTP proxy cannot forward losslessly.
        if validate_proxy and modules:
            from apcore_kit.toolkit import validate_effective_proxy_modules

            try:
                validate_effective_proxy_modules(modules)
            except ValueError as exc:
                raise ValueError(f"create_cli() proxy preflight failed: {exc}") from exc

        # 2. Register as HTTP proxy modules that forward to the running API.
        registry = Registry()
        writer = HTTPProxyRegistryWriter(
            base_url=base_url,
            auth_header_factory=auth_header_factory,
            timeout=timeout,
        )
        results = writer.write(modules, registry)
        registered = sum(1 for r in results if r.verified)
        skipped = sum(1 for r in results if not r.verified)
        if skipped:
            logger.info("Registered %d modules (%d skipped)", registered, skipped)
        else:
            logger.info("Registered %d modules", registered)

        # The CLI owns dispatch over proxy modules registered above. Local
        # zero-config mode + disabled audit matches the pre-0.35 embedded CLI
        # behaviour; configure ACL/audit on a custom executor if needed.
        executor = Executor(registry, local_zero_config=True, audit_disabled=True)

        _cli_description = (
            f"{prog_name} — CLI for {title}.\n\n"
            "Tips:\n"
            f"  {prog_name} --help --all-options  Show built-in apcore options\n"
            f"  {prog_name} --help --man      Generate a man page\n"
            f"  {prog_name} apcli list        List all commands\n"
            f"  {prog_name} apcli describe ID Show a command's schema"
        )

        cli = _kit_create_cli(
            registry=registry,
            executor=executor,
            prog_name=prog_name,
            version=version,
            description=_cli_description,
            host_config=False,
        )

        # Preserve the pre-0.3 root-level list/describe commands alongside the
        # canonical apcli group commands (legacy shim from apcore_kit.cli).
        register_discovery_commands(cli, registry)

        # Preserve host-supplied presentation options on the Click group.
        cli._help_text_max_length = help_text_max_length  # type: ignore[attr-defined]
        if max_content_width is not None:
            cli.context_settings = {
                **getattr(cli, "context_settings", {}),
                "max_content_width": max_content_width,
            }

        return cli

    def to_openai_tools(
        self,
        *,
        tags: list[str] | None = None,
        prefix: str | None = None,
        embed_annotations: bool = False,
        strict: bool = False,
    ) -> list[dict[str, Any]]:
        """Export modules as OpenAI-compatible tool definitions.

        Args:
            tags: Filter modules by tags.
            prefix: Filter modules by ID prefix.
            embed_annotations: Include annotation metadata in descriptions.
            strict: Add strict: true for Structured Outputs.

        Returns:
            List of OpenAI tool definition dicts.
        """
        try:
            from apcore_kit.mcp import to_openai_tools
        except ImportError:
            raise ImportError(
                "apcore-kit[mcp] is required for to_openai_tools(). "
                "Install with: pip install django-apcore[mcp]"
            ) from None

        return to_openai_tools(
            self.registry,
            tags=tags,
            prefix=prefix,
            embed_annotations=embed_annotations,
            strict=strict,
        )

    # ------------------------------------------------------------------
    # MCP helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def report_progress(
        context: Any,
        progress: float,
        total: float | None = None,
        message: str | None = None,
    ) -> None:
        """Report execution progress to an MCP client.

        No-ops silently when the APCore Kit MCP extra is not installed.
        """
        from django_apcore.shortcuts import report_progress

        await report_progress(context, progress, total=total, message=message)

    @staticmethod
    async def elicit(
        context: Any,
        message: str,
        requested_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Ask the MCP client for user input via elicitation.

        Returns None when the APCore Kit MCP extra is not installed.
        """
        from django_apcore.shortcuts import elicit

        return await elicit(
            context,
            message,
            requested_schema=requested_schema,
        )

    # ------------------------------------------------------------------
    # Singleton access
    # ------------------------------------------------------------------

    @classmethod
    def get_instance(cls) -> DjangoApcore:
        """Return the process-wide singleton DjangoApcore instance.

        Creates the instance on first call. Thread-safe.

        Returns:
            The shared DjangoApcore instance.
        """
        global _instance
        if _instance is None:
            with _instance_lock:
                if _instance is None:
                    _instance = cls()
        return _instance

    @classmethod
    def _reset_instance(cls) -> None:
        """Reset the singleton. For testing only."""
        global _instance
        with _instance_lock:
            _instance = None
