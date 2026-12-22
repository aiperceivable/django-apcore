# tests/test_registry.py

from unittest.mock import MagicMock


class TestGetRegistry:
    """Test the singleton registry wrapper."""

    def setup_method(self):
        """Reset registry between tests."""
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def teardown_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def test_returns_registry_instance(self):
        """get_registry() returns an apcore_kit.core.Registry instance."""
        from apcore_kit.core import Registry

        from django_apcore.registry import get_registry

        registry = get_registry()
        assert isinstance(registry, Registry)
        assert hasattr(registry, "register")

    def test_singleton_returns_same_instance(self):
        """Calling get_registry() twice returns the exact same object."""
        from django_apcore.registry import get_registry

        registry1 = get_registry()
        registry2 = get_registry()
        assert registry1 is registry2

    def test_reset_creates_new_instance(self):
        """_reset_registry() causes the next call to create a new instance."""
        from django_apcore.registry import _reset_registry, get_registry

        registry1 = get_registry()
        _reset_registry()
        registry2 = get_registry()
        assert registry1 is not registry2

    def test_registry_can_register_module(self):
        """Modules can be registered in the registry."""
        from django_apcore.registry import get_registry

        registry = get_registry()
        assert callable(getattr(registry, "register", None))

    def test_get_registry_is_importable_from_package(self):
        """get_registry should be accessible from django_apcore.registry."""
        from django_apcore.registry import get_registry  # noqa: F401


class TestGetExecutorWithExtensions:
    """Test executor creation through the governed Kit assembly."""

    def setup_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def teardown_method(self):
        from django_apcore.registry import _reset_registry

        _reset_registry()

    def test_get_executor_returns_executor(self):
        """get_executor() returns an Executor instance."""
        from django_apcore.registry import get_executor

        executor = get_executor()
        assert executor is not None
        assert hasattr(executor, "call")

    def test_get_executor_singleton(self):
        """get_executor() returns the same instance on repeated calls."""
        from django_apcore.registry import get_executor

        e1 = get_executor()
        e2 = get_executor()
        assert e1 is e2

    def test_extension_manager_returns_explicit_setup(self):
        """Legacy accessor returns a plain ExtensionSetup, not ExtensionManager."""
        from django_apcore.extensions import ExtensionSetup
        from django_apcore.registry import get_extension_manager

        setup = get_extension_manager()
        assert isinstance(setup, ExtensionSetup)
        assert setup.get("discoverer") is setup.discoverer
        assert setup.get("authorizer") is setup.authorizer

    def test_get_extensions_singleton(self):
        from django_apcore.registry import get_extensions

        e1 = get_extensions()
        e2 = get_extensions()
        assert e1 is e2

    def test_reset_registry_also_resets_executor(self):
        """_reset_registry() resets the executor singleton."""
        import django_apcore.registry as reg
        from django_apcore.registry import _reset_registry

        reg._executor = MagicMock()
        _reset_registry()
        assert reg._executor is None
