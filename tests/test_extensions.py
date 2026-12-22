"""Tests for the Django discovery and validation helpers."""

from __future__ import annotations

from unittest.mock import MagicMock

from apcore_kit.core import FunctionModule, ModuleExample


class TestDjangoDiscoverer:
    """Tests for DjangoDiscoverer."""

    def test_discover_returns_list(self):
        from django_apcore.extensions import DjangoDiscoverer

        settings = MagicMock()
        settings.module_dir = "/nonexistent"
        settings.binding_pattern = "*.binding.yaml"
        d = DjangoDiscoverer(settings)
        result = d.discover([])
        assert isinstance(result, list)

    def test_register_into_loads_binding_file(self, tmp_path):
        from apcore_kit.core import Registry

        from django_apcore.extensions import DjangoDiscoverer

        binding = tmp_path / "demo.echo.binding.yaml"
        binding.write_text(
            "spec_version: '1.0'\n"
            "bindings:\n"
            "  - module_id: demo.echo\n"
            f"    target: {__name__}:_binding_target\n"
            "    description: Echo a value\n"
            "    tags: [demo]\n"
            "    version: 1.0.0\n"
            "    input_schema:\n"
            "      type: object\n"
            "      properties:\n"
            "        value:\n"
            "          type: string\n"
            "      required: [value]\n"
            "    output_schema:\n"
            "      type: object\n"
            "      properties:\n"
            "        value:\n"
            "          type: string\n",
            encoding="utf-8",
        )

        settings = MagicMock()
        settings.module_dir = str(tmp_path)
        settings.binding_pattern = "*.binding.yaml"

        registry = Registry()
        count = DjangoDiscoverer(settings).register_into(registry)
        assert count == 1
        assert registry.has("demo.echo")

    def test_discover_adapts_view_bindings(self, tmp_path):
        from django_apcore.extensions import DjangoDiscoverer

        binding = tmp_path / "demo.view.binding.yaml"
        binding.write_text(
            "spec_version: '1.0'\n"
            "bindings:\n"
            "  - module_id: demo.view\n"
            f"    target: {__name__}:_binding_view\n"
            "    description: A view\n"
            "    input_schema:\n"
            "      type: object\n"
            "      properties:\n"
            "        value:\n"
            "          type: string\n"
            "      required: [value]\n"
            "    output_schema:\n"
            "      type: object\n"
            "      properties:\n"
            "        value:\n"
            "          type: string\n",
            encoding="utf-8",
        )

        settings = MagicMock()
        settings.module_dir = str(tmp_path)
        settings.binding_pattern = "*.binding.yaml"

        [entry] = DjangoDiscoverer(settings).discover([])
        result = entry["module"].execute({"value": "hello"}, None)
        assert result == {"value": "hello"}


class TestDjangoModuleValidator:
    """Tests for DjangoModuleValidator."""

    def test_validate_valid_module_returns_empty(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock()
        module.module_id = "valid.module"
        errors = v.validate(module)
        assert errors == []

    def test_validate_reserved_word_returns_error(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock()
        module.module_id = "system.test"
        errors = v.validate(module)
        assert len(errors) > 0
        assert "reserved" in errors[0].lower()

    def test_validate_long_module_id_returns_error(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock()
        module.module_id = "a" * 200
        errors = v.validate(module)
        assert len(errors) > 0
        assert "max length" in errors[0].lower() or "exceeds" in errors[0].lower()

    def test_validate_no_module_id_returns_error(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock(spec=[])  # No attributes
        errors = v.validate(module)
        assert len(errors) > 0

    def test_extra_validators_called(self):
        from django_apcore.extensions import DjangoModuleValidator

        extra = MagicMock()
        extra.validate.return_value = ["extra error"]
        v = DjangoModuleValidator(extra_validators=[extra])
        module = MagicMock()
        module.module_id = "valid.module"
        errors = v.validate(module)
        assert "extra error" in errors
        extra.validate.assert_called_once_with(module)

    def test_extra_validator_exception_is_swallowed(self):
        from django_apcore.extensions import DjangoModuleValidator

        extra = MagicMock()
        extra.validate.side_effect = RuntimeError("boom")
        v = DjangoModuleValidator(extra_validators=[extra])
        module = MagicMock()
        module.module_id = "valid.module"
        # Should not raise
        errors = v.validate(module)
        assert errors == []

    def test_validate_multiple_reserved_words(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock()
        module.module_id = "system.internal.test"
        errors = v.validate(module)
        assert len(errors) == 2

    def test_validate_reserved_word_and_long_id(self):
        from django_apcore.extensions import DjangoModuleValidator

        v = DjangoModuleValidator()
        module = MagicMock()
        module.module_id = "system." + "a" * 200
        errors = v.validate(module)
        # Should have both reserved word error and length error
        assert len(errors) == 2


class TestImportAndInstantiate:
    """Tests for _import_and_instantiate helper."""

    def test_valid_import(self):
        from django_apcore.extensions import _import_and_instantiate

        result = _import_and_instantiate("unittest.mock.MagicMock")
        assert result is not None

    def test_invalid_import_returns_none(self):
        from django_apcore.extensions import _import_and_instantiate

        result = _import_and_instantiate("nonexistent.module.Class")
        assert result is None

    def test_bad_dotted_path_returns_none(self):
        from django_apcore.extensions import _import_and_instantiate

        result = _import_and_instantiate("nodots")
        assert result is None


# ---------------------------------------------------------------------------
# DjangoDiscoverer._adapt_view_module — rebuild fidelity
# ---------------------------------------------------------------------------


class TestAdaptViewModuleResources:
    """Rebuilding a flattened module must keep its metadata and resources."""

    def test_resources_survive_pydantic_flattening(self):
        from pydantic import BaseModel

        from django_apcore.extensions import DjangoDiscoverer

        class Body(BaseModel):
            title: str

        def create_item(body) -> dict:
            return {"title": body.title}

        # Set the annotation to the class object so ``typing.get_type_hints``
        # can resolve it despite the nested definition.
        create_item.__annotations__["body"] = Body

        fm = FunctionModule(
            func=create_item,
            module_id="test.create_item",
            description="Create an item",
            documentation="Create docs",
            tags=["items"],
            annotations={"requires_approval": True},
            metadata={"source": "binding"},
            display={"alias": "create-item"},
            examples=[ModuleExample(title="demo", inputs={"title": "x"})],
            resources={"timeout": 1500},
        )
        adapted = DjangoDiscoverer._adapt_view_module(fm, FunctionModule)

        assert adapted is not fm
        assert adapted.resources == {"timeout": 1500}
        assert adapted.documentation == "Create docs"
        assert adapted.annotations is not None
        assert adapted.annotations.requires_approval is True
        assert adapted.metadata == {"source": "binding"}
        assert adapted.display == {"alias": "create-item"}
        assert adapted.examples == [ModuleExample(title="demo", inputs={"title": "x"})]

    def test_resources_survive_view_adaptation(self):
        from pydantic import BaseModel

        from django_apcore.extensions import DjangoDiscoverer

        class Body(BaseModel):
            title: str

        def create_item(request: object, body) -> dict:
            return {"title": body.title}

        # Set the annotation to the class object so ``typing.get_type_hints``
        # can resolve it despite the nested definition.
        create_item.__annotations__["body"] = Body

        fm = FunctionModule(
            func=create_item,
            module_id="test.create_item",
            description="Create an item",
            documentation="Create docs",
            tags=["items"],
            annotations={"requires_approval": True},
            metadata={"source": "binding"},
            display={"alias": "create-item"},
            examples=[ModuleExample(title="demo", inputs={"title": "x"})],
            resources={"timeout": 1500},
        )
        adapted = DjangoDiscoverer._adapt_view_module(fm, FunctionModule)

        assert adapted is not fm
        assert adapted.resources == {"timeout": 1500}
        assert adapted.documentation == "Create docs"
        assert adapted.annotations is not None
        assert adapted.annotations.requires_approval is True
        assert adapted.metadata == {"source": "binding"}
        assert adapted.display == {"alias": "create-item"}
        assert adapted.examples == [ModuleExample(title="demo", inputs={"title": "x"})]


def _binding_target(value: str) -> dict:
    return {"value": value}


def _binding_view(request: object, value: str = "default") -> dict:
    del request
    return {"value": value}


class TestSetupExtensions:
    """Tests for the explicit extension/governance assembly."""

    @staticmethod
    def _settings(**overrides):
        from types import SimpleNamespace

        defaults = {
            "module_dir": "/nonexistent",
            "binding_pattern": "*.binding.yaml",
            "module_validators": [],
            "middlewares": [],
            "tracing": None,
            "acl_path": None,
        }
        defaults.update(overrides)
        return SimpleNamespace(**defaults)

    def test_returns_extension_setup(self):
        from django_apcore.extensions import (
            DjangoDiscoverer,
            DjangoModuleValidator,
            ExtensionSetup,
            setup_extensions,
        )

        setup = setup_extensions(self._settings())
        assert isinstance(setup, ExtensionSetup)
        assert isinstance(setup.discoverer, DjangoDiscoverer)
        assert isinstance(setup.module_validator, DjangoModuleValidator)
        assert setup.acl is None
        assert setup.authorizer is None
        assert setup.get("discoverer") is setup.discoverer
        assert setup.get("module_validator") is setup.module_validator

    def test_wires_acl_authorizer(self, tmp_path):
        from apcore_kit.config import ACLAuthorizer

        from django_apcore.extensions import setup_extensions

        acl_file = tmp_path / "acl.yaml"
        acl_file.write_text("default_effect: deny\nrules: []\n", encoding="utf-8")
        setup = setup_extensions(self._settings(acl_path=str(acl_file)))
        assert setup.acl is not None
        assert isinstance(setup.authorizer, ACLAuthorizer)

    def test_retired_middlewares_warn(self, caplog):
        import logging

        from django_apcore.extensions import setup_extensions

        with caplog.at_level(logging.WARNING, logger="django_apcore"):
            setup_extensions(self._settings(middlewares=["some.Middleware"]))
        assert any(
            "APCORE_MIDDLEWARES" in record.message for record in caplog.records
        )

    def test_retired_tracing_warns(self, caplog):
        import logging

        from django_apcore.extensions import setup_extensions

        with caplog.at_level(logging.WARNING, logger="django_apcore"):
            setup_extensions(self._settings(tracing=True))
        assert any("APCORE_TRACING" in record.message for record in caplog.records)
