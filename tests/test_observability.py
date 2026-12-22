"""Tests for observability auto-setup (Step 11 OutcomeObservers)."""

from __future__ import annotations

import logging
from types import SimpleNamespace

from apcore_kit.core.perception import ErrorHistoryObserver, UsageObserver
from apcore_kit.ops import LoggingObserver, MetricsCollector, MetricsObserver

from django_apcore.observability import setup_observability


def _make_settings(**overrides):
    defaults = {
        "tracing": None,
        "metrics": None,
        "observability_logging": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class TestSetupObservability:
    def test_all_disabled(self):
        ext_data: dict = {}
        setup_observability(_make_settings(), ext_data)
        assert ext_data["outcome_observers"] == []
        assert ext_data["metrics_collector"] is None

    def test_tracing_is_retired(self, caplog):
        ext_data: dict = {}
        with caplog.at_level(logging.WARNING, logger="django_apcore"):
            setup_observability(_make_settings(tracing=True), ext_data)
        assert any("retired" in record.message.lower() for record in caplog.records)
        observers = ext_data["outcome_observers"]
        assert len(observers) == 1
        assert isinstance(observers[0], ErrorHistoryObserver)
        assert "error_history" in ext_data

    def test_metrics_enabled_true(self):
        ext_data: dict = {}
        setup_observability(_make_settings(metrics=True), ext_data)
        assert isinstance(ext_data["metrics_collector"], MetricsCollector)
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, MetricsObserver) for o in observers)
        assert any(isinstance(o, UsageObserver) for o in observers)
        assert any(isinstance(o, ErrorHistoryObserver) for o in observers)
        assert "usage_collector" in ext_data

    def test_metrics_enabled_dict_buckets(self):
        ext_data: dict = {}
        setup_observability(_make_settings(metrics={"buckets": [0.1, 1.0]}), ext_data)
        assert isinstance(ext_data["metrics_collector"], MetricsCollector)

    def test_logging_enabled_true(self):
        ext_data: dict = {}
        setup_observability(
            _make_settings(observability_logging=True), ext_data
        )
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, LoggingObserver) for o in observers)
        assert any(isinstance(o, ErrorHistoryObserver) for o in observers)

    def test_logging_enabled_dict(self):
        ext_data: dict = {}
        setup_observability(
            _make_settings(
                observability_logging={"level": "debug", "format": "json"}
            ),
            ext_data,
        )
        observers = ext_data["outcome_observers"]
        assert any(isinstance(o, LoggingObserver) for o in observers)
