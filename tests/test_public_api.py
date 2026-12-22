"""Tests for public API exports."""

from __future__ import annotations

import pytest


class TestPublicAPI:
    def test_version(self) -> None:
        import django_apcore

        assert isinstance(django_apcore.__version__, str)
        assert len(django_apcore.__version__) > 0

    def test_django_apcore_exported(self) -> None:
        from django_apcore import DjangoApcore

        assert DjangoApcore is not None

    def test_apcore_re_exports(self) -> None:
        from django_apcore import (
            ACL,
            ACLAuthorizer,
            ACLRule,
            ApprovalHandler,
            CancelToken,
            Config,
            Context,
            EventEmitter,
            Executor,
            FunctionModule,
            Identity,
            InMemoryApprovalHandler,
            ModuleAnnotations,
            ModuleError,
            ModuleExample,
            ModuleNotFoundError,  # noqa: A004
            PreflightResult,
            Registry,
            register_sys_modules,
        )

        assert all(
            [
                ACL,
                ACLAuthorizer,
                ACLRule,
                ApprovalHandler,
                CancelToken,
                Config,
                Context,
                EventEmitter,
                Executor,
                FunctionModule,
                Identity,
                InMemoryApprovalHandler,
                ModuleAnnotations,
                ModuleError,
                ModuleExample,
                ModuleNotFoundError,  # noqa: A004
                PreflightResult,
                Registry,
                register_sys_modules,
            ]
        )

    def test_re_exports_use_kit_identities(self) -> None:
        from apcore_kit import config as kit_config
        from apcore_kit import core as kit_core
        from apcore_kit import runtime as kit_runtime
        from apcore_kit.core.decorator import module as kit_module

        import django_apcore

        assert django_apcore.ACL is kit_config.ACL
        assert django_apcore.ACLAuthorizer is kit_config.ACLAuthorizer
        assert django_apcore.Config is kit_config.Config
        assert django_apcore.Executor is kit_core.Executor
        assert django_apcore.Registry is kit_core.Registry
        assert django_apcore.EventEmitter is kit_runtime.EventEmitter
        assert django_apcore.module is kit_module

    def test_removed_symbols_are_not_re_exported(self) -> None:
        import django_apcore

        for name in ("Middleware", "AutoApproveHandler", "AlwaysDenyHandler"):
            assert not hasattr(django_apcore, name)

    def test_module_decorator_exported(self) -> None:
        from django_apcore import module

        assert callable(module)

    def test_http_proxy_writer_lazy_export(self) -> None:
        from django_apcore import HTTPProxyRegistryWriter

        assert HTTPProxyRegistryWriter is not None

    def test_lazy_getattr_unknown_raises(self) -> None:
        import django_apcore

        with pytest.raises(AttributeError):
            _ = django_apcore.NoSuchThing  # type: ignore[attr-defined]
