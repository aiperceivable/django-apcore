"""Django AppConfig for django-apcore."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.apps import AppConfig

if TYPE_CHECKING:
    from apcore_kit.core import Registry

logger = logging.getLogger("django_apcore")


class ApcoreAppConfig(AppConfig):
    """Django AppConfig for django-apcore."""

    name = "django_apcore"
    verbose_name = "Django apcore"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Initialize apcore on Django startup.

        1. Validate APCORE_* settings
        2. Create Registry + governed Executor
        3. Discover binding/``@module`` modules via DjangoDiscoverer
        4. Optionally start embedded MCP server

        Hot-reload file watching was retired in APCore 0.35; enabling
        ``APCORE_HOT_RELOAD`` logs a warning directing hosts to
        ``apcore_kit.runtime.ManagedReloader`` with an explicit candidate loader.
        """
        from django_apcore.registry import get_executor, get_extensions, get_registry
        from django_apcore.settings import get_apcore_settings

        settings = get_apcore_settings()

        if not settings.auto_discover:
            logger.debug("Auto-discovery disabled (APCORE_AUTO_DISCOVER=False)")
            return

        registry = get_registry()
        self._register_event_listeners(registry)

        # Trigger governed Executor assembly (ACL, observers, executor config).
        get_executor()

        # Discover bindings and @module functions via the extension setup.
        extensions = get_extensions()
        count = extensions.discoverer.register_into(
            registry,
            validator=extensions.module_validator,
        )
        logger.info("Auto-discovery complete: %d modules registered", count)

        # OS file-watch hot reload was retired in APCore 0.35.
        if settings.hot_reload:
            logger.warning(
                "APCORE_HOT_RELOAD is not supported in APCore 0.35 / APCore Kit "
                "0.3: automatic file watching was retired. Use "
                "apcore_kit.runtime.ManagedReloader with an explicit candidate "
                "loader for tested reloads."
            )

        # Embedded MCP server
        if settings.embedded_server:
            from django_apcore.registry import start_embedded_server

            try:
                start_embedded_server()
            except Exception:
                logger.warning(
                    "Failed to start embedded MCP server",
                    exc_info=True,
                )

    def _register_event_listeners(self, registry: Registry) -> None:
        """Register event listeners on the registry for debug logging."""
        try:
            registry.on(
                "register",
                lambda module_id, module: logger.debug(
                    "Registry event: registered module '%s'",
                    module_id,
                ),
            )
            logger.debug("Registered event listeners on registry")
        except (AttributeError, TypeError):
            logger.debug(
                "Registry does not support events; "
                "skipping event listener registration"
            )
