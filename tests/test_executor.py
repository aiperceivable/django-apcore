# tests/test_executor.py
import logging
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings


class TestGetExecutor:
    """Test the get_executor() singleton and governance assembly."""

    def setup_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def teardown_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def test_returns_executor_instance(self):
        """get_executor() returns a governed APCore Executor."""
        from apcore_kit.core import Executor

        from django_apcore.registry import get_executor

        executor = get_executor()
        assert isinstance(executor, Executor)
        assert executor.is_governed is True

    def test_singleton_returns_same_instance(self):
        """get_executor() returns the same instance on repeated calls."""
        from django_apcore.registry import get_executor

        e1 = get_executor()
        e2 = get_executor()
        assert e1 is e2

    def test_reset_creates_new_instance(self):
        """After _reset_executor(), a new Executor is created."""
        from django_apcore.registry import _reset_executor, get_executor

        e1 = get_executor()
        _reset_executor()
        e2 = get_executor()
        assert e1 is not e2

    @patch("apcore_kit.core.Executor")
    def test_local_zero_config_without_acl(self, mock_executor_cls):
        """Without ACL, the executor is assembled in local zero-config mode."""
        mock_executor = MagicMock()
        mock_executor_cls.return_value = mock_executor

        from django_apcore.registry import get_executor

        executor = get_executor()
        assert executor is mock_executor
        call_kwargs = mock_executor_cls.call_args.kwargs
        assert call_kwargs["authorizer"] is None
        assert call_kwargs["audit_disabled"] is True
        assert call_kwargs["local_zero_config"] is True
        assert call_kwargs["settings"] is None

    @override_settings(APCORE_ACL_PATH="/tmp/test_acl.yaml")
    @patch("apcore_kit.core.Executor")
    @patch("apcore_kit.config.ACL")
    def test_acl_loaded_from_path(self, mock_acl_cls, mock_executor_cls):
        """ACL is loaded and wrapped in ACLAuthorizer when APCORE_ACL_PATH is set."""
        from apcore_kit.config import ACLAuthorizer

        mock_acl = MagicMock()
        mock_acl_cls.load.return_value = mock_acl
        mock_executor_cls.return_value = MagicMock()

        from django_apcore.registry import get_executor

        get_executor()
        mock_acl_cls.load.assert_called_once_with("/tmp/test_acl.yaml")
        call_kwargs = mock_executor_cls.call_args.kwargs
        authorizer = call_kwargs["authorizer"]
        assert isinstance(authorizer, ACLAuthorizer)
        assert authorizer.acl is mock_acl
        assert call_kwargs["local_zero_config"] is False

    @override_settings(
        APCORE_EXECUTOR_CONFIG={"executor.default_timeout": 30000}
    )
    @patch("apcore_kit.core.Executor")
    def test_executor_config_compiled(self, mock_executor_cls):
        """APCORE_EXECUTOR_CONFIG is compiled into Core ExecutorSettings."""
        from apcore_kit.core import ExecutorSettings

        mock_executor_cls.return_value = MagicMock()

        from django_apcore.registry import get_executor

        get_executor()
        executor_settings = mock_executor_cls.call_args.kwargs["settings"]
        assert isinstance(executor_settings, ExecutorSettings)
        assert executor_settings.default_timeout_ms == 30000

    @override_settings(APCORE_EXECUTOR_CONFIG={"middleware": []})
    def test_retired_config_key_fails_startup(self):
        """Retired pipeline/middleware config keys fail with CONFIG_INVALID."""
        from apcore_kit.core import InvalidInputError

        from django_apcore.registry import get_executor

        with pytest.raises(InvalidInputError) as exc_info:
            get_executor()
        assert exc_info.value.code == "CONFIG_INVALID"

    @patch("apcore_kit.core.Executor")
    def test_no_config_when_not_configured(self, mock_executor_cls):
        """Executor settings are None when APCORE_EXECUTOR_CONFIG is not set."""
        mock_executor_cls.return_value = MagicMock()

        from django_apcore.registry import get_executor

        get_executor()
        assert mock_executor_cls.call_args.kwargs["settings"] is None

    def test_reset_registry_also_resets_executor(self):
        """_reset_registry() also resets the executor singleton."""
        import django_apcore.registry as reg
        from django_apcore.registry import _reset_registry

        reg._executor = MagicMock()
        _reset_registry()
        assert reg._executor is None

    @override_settings(APCORE_MIDDLEWARES=["tests.test_executor.FakeMiddleware"])
    def test_middleware_setting_warns_and_is_ignored(self, caplog):
        """Retired APCORE_MIDDLEWARES logs a warning and is not installed."""
        from django_apcore.registry import get_executor

        with caplog.at_level(logging.WARNING, logger="django_apcore"):
            executor = get_executor()
        assert executor is not None
        assert any(
            "APCORE_MIDDLEWARES" in record.message for record in caplog.records
        )

    @override_settings(APCORE_OBSERVABILITY_LOGGING=True, APCORE_METRICS=True)
    @patch("apcore_kit.core.Executor")
    def test_observers_attached(self, mock_executor_cls):
        """Metrics and logging settings become Step 11 outcome observers."""
        from apcore_kit.core.perception import (
            ErrorHistoryObserver,
            UsageObserver,
        )
        from apcore_kit.ops import LoggingObserver, MetricsObserver

        mock_executor_cls.return_value = MagicMock()

        from django_apcore.registry import get_executor

        get_executor()
        observers = mock_executor_cls.call_args.kwargs["outcome_observers"]
        assert any(isinstance(o, MetricsObserver) for o in observers)
        assert any(isinstance(o, LoggingObserver) for o in observers)
        assert any(isinstance(o, UsageObserver) for o in observers)
        assert any(isinstance(o, ErrorHistoryObserver) for o in observers)

    @override_settings(
        APCORE_OBSERVABILITY_LOGGING={
            "log_inputs": False,
            "log_outputs": True,
            "level": "debug",
            "format": "json",
            "redact_sensitive": False,
        }
    )
    def test_logging_observer_from_dict(self):
        """Observability logging dict maps onto LoggingObserver/ContextLogger."""
        from types import SimpleNamespace

        from apcore_kit.ops import ContextLogger, LoggingObserver

        from django_apcore.observability import setup_observability

        data: dict = {}
        setup_observability(
            SimpleNamespace(
                tracing=None,
                metrics=None,
                observability_logging={
                    "log_inputs": False,
                    "log_outputs": True,
                    "level": "debug",
                    "format": "json",
                    "redact_sensitive": False,
                },
            ),
            data,
        )
        observer = next(
            o for o in data["outcome_observers"] if isinstance(o, LoggingObserver)
        )
        assert isinstance(observer._logger, ContextLogger)
        assert observer._log_inputs is False
        assert observer._log_outputs is True

    @override_settings(APCORE_TRACING=True)
    @patch("apcore_kit.core.Executor")
    def test_tracing_retired_warns(self, mock_executor_cls, caplog):
        """APCORE_TRACING logs a retirement warning instead of wiring exporters."""
        mock_executor_cls.return_value = MagicMock()

        from django_apcore.registry import get_executor

        with caplog.at_level(logging.WARNING, logger="django_apcore"):
            get_executor()
        assert any("APCORE_TRACING" in record.message for record in caplog.records)


class TestMetricsCollectorIntegration:
    """Test MetricsCollector singleton from APCORE_METRICS."""

    def setup_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def teardown_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def test_get_metrics_collector_returns_none_when_disabled(self):
        """get_metrics_collector() returns None when metrics disabled."""
        from django_apcore.registry import get_metrics_collector

        result = get_metrics_collector()
        assert result is None

    @override_settings(APCORE_METRICS=True)
    @patch("apcore_kit.ops.MetricsCollector")
    def test_get_metrics_collector_singleton(self, mock_collector_cls):
        """get_metrics_collector() returns singleton MetricsCollector."""
        mock_instance = MagicMock()
        mock_collector_cls.return_value = mock_instance

        from django_apcore.registry import get_metrics_collector

        c1 = get_metrics_collector()
        c2 = get_metrics_collector()
        assert c1 is c2
        assert c1 is mock_instance
        mock_collector_cls.assert_called_once()

    @override_settings(APCORE_METRICS=True)
    @patch("apcore_kit.ops.MetricsCollector")
    def test_reset_clears_metrics_collector(self, mock_collector_cls):
        """_reset_metrics_collector() clears the singleton."""
        mock_collector_cls.return_value = MagicMock()

        from django_apcore.registry import (
            _reset_metrics_collector,
            get_metrics_collector,
        )

        c1 = get_metrics_collector()
        _reset_metrics_collector()
        mock_collector_cls.return_value = MagicMock()
        c2 = get_metrics_collector()
        assert c1 is not c2

    def test_reset_registry_clears_metrics_collector(self):
        """_reset_registry() also resets metrics collector."""
        import django_apcore.registry as reg
        from django_apcore.registry import _reset_registry

        reg._metrics_collector = MagicMock()
        _reset_registry()
        assert reg._metrics_collector is None

    @override_settings(APCORE_METRICS={"buckets": [0.01, 0.05, 0.1]})
    @patch("apcore_kit.ops.MetricsCollector")
    def test_custom_buckets_passed_to_collector(self, mock_collector_cls):
        """Custom buckets dict is passed to MetricsCollector."""
        mock_collector_cls.return_value = MagicMock()

        from django_apcore.registry import get_metrics_collector

        get_metrics_collector()
        mock_collector_cls.assert_called_once_with(buckets=[0.01, 0.05, 0.1])


class TestGetContextFactory:
    """Test the get_context_factory() singleton."""

    def setup_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def teardown_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def test_returns_django_context_factory_by_default(self):
        """Default factory is DjangoContextFactory."""
        from django_apcore.context import DjangoContextFactory
        from django_apcore.registry import get_context_factory

        factory = get_context_factory()
        assert isinstance(factory, DjangoContextFactory)

    def test_singleton_returns_same_instance(self):
        """get_context_factory() returns the same instance."""
        from django_apcore.registry import get_context_factory

        f1 = get_context_factory()
        f2 = get_context_factory()
        assert f1 is f2

    @override_settings(
        APCORE_CONTEXT_FACTORY=("tests.test_executor.FakeContextFactory")
    )
    def test_custom_factory_from_settings(self):
        """APCORE_CONTEXT_FACTORY resolves custom class."""
        from django_apcore.registry import get_context_factory

        factory = get_context_factory()
        assert isinstance(factory, FakeContextFactory)

    def test_reset_registry_also_resets_context_factory(self):
        """_reset_registry() clears context factory."""
        import django_apcore.registry as reg
        from django_apcore.registry import _reset_registry

        reg._context_factory = MagicMock()
        _reset_registry()
        assert reg._context_factory is None

    def test_factory_has_create_context(self):
        """Factory satisfies the ContextFactory protocol."""
        from django_apcore.registry import get_context_factory

        factory = get_context_factory()
        assert hasattr(factory, "create_context")
        assert callable(factory.create_context)


class FakeMiddleware:
    """Name placeholder for testing retired APCORE_MIDDLEWARES rejection."""


class FakeContextFactory:
    """Fake context factory for testing."""

    def create_context(self, request):  # noqa: ARG002
        return MagicMock()
