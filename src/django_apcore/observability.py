"""Observability auto-setup for django-apcore.

Reads ``ApcoreSettings`` and builds Step 11 ``OutcomeObserver`` instances for
the governed APCore 0.35 executor. Middleware-based observability was retired
in 0.35:

- ``MetricsMiddleware`` -> ``MetricsObserver`` (``apcore_kit.ops``)
- ``ObsLoggingMiddleware`` -> ``LoggingObserver`` (``apcore_kit.ops``)
- ``ErrorHistoryMiddleware`` -> ``ErrorHistoryObserver``
  (``apcore_kit.core.perception``)
- ``UsageMiddleware`` -> ``UsageObserver`` (``apcore_kit.core.perception``)
- ``PlatformNotifyMiddleware`` -> ``ThresholdAlertObserver``
  (``apcore_kit.core.perception``)
- tracing middleware/exporters are retired with no replacement (use standard
  OpenTelemetry or remove).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from django_apcore.settings import ApcoreSettings

logger = logging.getLogger("django_apcore")


def setup_observability(
    settings: ApcoreSettings,
    ext_data: dict[str, Any],
    *,
    metrics_collector: Any | None = None,
) -> None:
    """Configure Step 11 observability observers from Django settings.

    Populates *ext_data* with:
    - ``outcome_observers``: list of Step 11 OutcomeObserver instances
    - ``metrics_collector``: MetricsCollector instance or None
    - ``usage_collector``: Core perception UsageCollector (when metrics on)
    - ``error_history``: Core perception ErrorHistory (when any observability on)
    """
    observers: list[Any] = []

    tracing = getattr(settings, "tracing", None)
    metrics = getattr(settings, "metrics", None)
    obs_logging = getattr(settings, "observability_logging", None)

    # Tracing middleware/exporters were retired in APCore 0.35.
    if tracing:
        logger.warning(
            "APCORE_TRACING is retired in APCore 0.35 / APCore Kit 0.3: "
            "tracing middleware and span exporters were removed. Use standard "
            "OpenTelemetry with apcore_kit.core.TraceContext."
        )

    # Metrics
    if metrics:
        from apcore_kit.ops import MetricsCollector, MetricsObserver

        if metrics_collector is None:
            if isinstance(metrics, dict) and "buckets" in metrics:
                metrics_collector = MetricsCollector(buckets=metrics["buckets"])
            else:
                metrics_collector = MetricsCollector()
        observers.append(MetricsObserver(metrics_collector))

        from apcore_kit.core.perception import UsageCollector, UsageObserver

        usage_collector = UsageCollector()
        observers.append(UsageObserver(usage_collector))
        ext_data["usage_collector"] = usage_collector

    # Structured logging
    if obs_logging:
        from apcore_kit.ops import ContextLogger, LoggingObserver

        logger_kwargs: dict[str, Any] = {"name": "django_apcore"}
        log_inputs = True
        log_outputs = True
        if isinstance(obs_logging, dict):
            if "format" in obs_logging:
                logger_kwargs["output_format"] = obs_logging["format"]
            if "level" in obs_logging:
                logger_kwargs["level"] = obs_logging["level"]
            if "redact_sensitive" in obs_logging:
                logger_kwargs["redact_sensitive"] = obs_logging["redact_sensitive"]
            log_inputs = obs_logging.get("log_inputs", True)
            log_outputs = obs_logging.get("log_outputs", True)

        obs_logger = ContextLogger(**logger_kwargs)
        observers.append(
            LoggingObserver(
                logger=obs_logger,
                log_inputs=log_inputs,
                log_outputs=log_outputs,
            )
        )

    # Error history (enabled alongside any observability feature)
    if tracing or metrics or obs_logging:
        from apcore_kit.core.perception import ErrorHistory, ErrorHistoryObserver

        error_history = ErrorHistory()
        observers.append(ErrorHistoryObserver(history=error_history))
        ext_data["error_history"] = error_history

    ext_data["outcome_observers"] = observers
    ext_data["metrics_collector"] = metrics_collector
