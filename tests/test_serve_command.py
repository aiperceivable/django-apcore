"""Tests for the apcore_serve management command."""

from __future__ import annotations

from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

_CMD = "django_apcore.management.commands.apcore_serve"


def _mock_settings(**overrides):
    defaults = {
        "serve_transport": "stdio",
        "serve_host": "127.0.0.1",
        "serve_port": 9090,
        "server_name": "apcore-mcp",
        "server_version": None,
        "middlewares": [],
        "acl_path": None,
        "executor_config": None,
        "observability_logging": None,
        "validate_inputs": False,
        "tracing": None,
        "metrics": None,
        "embedded_server": None,
        "serve_validate_inputs": False,
        "serve_metrics": False,
        "serve_log_level": None,
        "serve_tags": None,
        "serve_prefix": None,
        "explorer_enabled": False,
        "explorer_prefix": "/explorer",
        "explorer_allow_execute": False,
        "explorer_title": None,
        "explorer_project_name": None,
        "explorer_project_url": None,
        "jwt_secret": None,
        "jwt_algorithm": "HS256",
        "jwt_audience": None,
        "jwt_issuer": None,
        "output_formatter": None,
        "serve_output_format": None,
        "serve_strategy": None,
        "serve_observability": False,
        "serve_redact_output": True,
        "serve_trace": False,
    }
    defaults.update(overrides)
    return MagicMock(**defaults)


def _mock_registry(count=5):
    mock = MagicMock()
    mock.count = count
    return mock


class TestApcoreServeCommand:
    """Test the apcore_serve management command."""

    def test_command_exists(self):
        """apcore_serve command is discoverable by Django."""
        from django.core.management import get_commands

        commands = get_commands()
        assert "apcore_serve" in commands

    def test_default_transport_from_settings(self):
        """Default transport comes from APCORE_SERVE_TRANSPORT setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve")
            mock_serve.assert_called_once()

    def test_transport_override(self):
        """--transport overrides the setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            with patch("django_apcore.registry.compile_network_entry") as mock_entry:
                mock_entry.return_value = MagicMock(name="bound-entry")
                call_command(
                    "apcore_serve",
                    "--transport",
                    "streamable-http",
                    "--jwt-secret",
                    "secret",
                )
                mock_serve.assert_called_once()
                assert mock_serve.call_args.args[0] is mock_entry.return_value

    def test_invalid_transport_rejected(self):
        """Invalid --transport values are rejected."""
        with pytest.raises((CommandError, SystemExit)):
            call_command("apcore_serve", "--transport", "websocket")

    def test_empty_registry_raises_error(self):
        """CommandError when no modules are registered."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry(count=0)

            with pytest.raises(CommandError, match="No apcore modules registered"):
                call_command("apcore_serve")

    def test_missing_apcore_mcp_raises_error(self):
        """CommandError when apcore-mcp is not installed."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve", side_effect=ImportError),
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()

            with pytest.raises(CommandError, match="apcore-kit\\[mcp\\]"):
                call_command("apcore_serve")

    def test_host_override(self):
        """--host overrides the setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(
                serve_transport="streamable-http",
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            with patch("django_apcore.registry.compile_network_entry") as mock_entry:
                mock_entry.return_value = MagicMock(name="bound-entry")
                call_command(
                    "apcore_serve",
                    "--transport",
                    "streamable-http",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "9090",
                    "--jwt-secret",
                    "secret",
                )

    def test_port_must_be_in_range(self):
        """Port outside 1-65535 is rejected."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry"),
        ):
            mock_settings.return_value = _mock_settings()
            with pytest.raises((CommandError, SystemExit)):
                call_command("apcore_serve", "--port", "99999")

    def test_name_override(self):
        """--name overrides server name."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve", "--name", "my-server")

    def test_output_prefix(self):
        """Command diagnostics use the [django-apcore] prefix (on stderr — stdout
        is reserved for the MCP JSON-RPC stream under the stdio transport)."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            err = StringIO()
            call_command("apcore_serve", stderr=err)
            assert "[django-apcore]" in err.getvalue()


class TestApcoreServeV02:
    """Test v0.2.0 serve command features."""

    def test_version_from_settings(self):
        """Version is passed from APCORE_SERVER_VERSION setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(
                server_version="1.0.0",
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve")
            call_kwargs = mock_serve.call_args
            assert call_kwargs.kwargs.get("version") == "1.0.0"

    def test_version_override(self):
        """--server-version CLI arg overrides setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(
                server_version="1.0.0",
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve", "--server-version", "2.0.0")
            call_kwargs = mock_serve.call_args
            assert call_kwargs.kwargs.get("version") == "2.0.0"

    def test_executor_used_when_configured(self):
        """Executor is used when middleware settings are configured."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("django_apcore.registry.get_executor") as mock_get_exec,
        ):
            mock_settings.return_value = _mock_settings(
                middlewares=["some.Middleware"],
            )
            mock_reg.return_value = _mock_registry()
            mock_executor = MagicMock()
            mock_get_exec.return_value = mock_executor
            mock_serve.return_value = None

            call_command("apcore_serve")
            mock_get_exec.assert_called_once()
            # First positional arg should be executor
            assert mock_serve.call_args.args[0] is mock_executor

    def test_registry_used_by_default(self):
        """Registry is used when no executor settings are configured."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_registry = _mock_registry()
            mock_reg.return_value = mock_registry
            mock_serve.return_value = None

            call_command("apcore_serve")
            # First positional arg should be registry
            assert mock_serve.call_args.args[0] is mock_registry

    def test_on_startup_callback_passed(self):
        """on_startup callback is passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve")
            call_kwargs = mock_serve.call_args.kwargs
            assert "on_startup" in call_kwargs
            assert callable(call_kwargs["on_startup"])

    def test_executor_used_when_tracing_configured(self):
        """Executor is used when tracing is configured."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("django_apcore.registry.get_executor") as mock_get_exec,
        ):
            mock_settings.return_value = _mock_settings(tracing=True)
            mock_reg.return_value = _mock_registry()
            mock_executor = MagicMock()
            mock_get_exec.return_value = mock_executor
            mock_serve.return_value = None

            call_command("apcore_serve")
            mock_get_exec.assert_called_once()
            assert mock_serve.call_args.args[0] is mock_executor

    def test_executor_used_when_metrics_configured(self):
        """Executor is used when metrics is configured."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("django_apcore.registry.get_executor") as mock_get_exec,
        ):
            mock_settings.return_value = _mock_settings(metrics=True)
            mock_reg.return_value = _mock_registry()
            mock_executor = MagicMock()
            mock_get_exec.return_value = mock_executor
            mock_serve.return_value = None

            call_command("apcore_serve")
            mock_get_exec.assert_called_once()
            assert mock_serve.call_args.args[0] is mock_executor

    def test_validate_inputs_passed(self):
        """validate_inputs setting is passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(
                validate_inputs=True,
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("validate_inputs") is True


class TestApcoreServeV010:
    """Test v0.1.0 serve command features."""

    def test_validate_inputs_flag(self):
        """--validate-inputs flag is passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve", "--validate-inputs")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("validate_inputs") is True

    def test_tags_passed(self):
        """--tags is split and passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve", "--tags", "api,public")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("tags") == ["api", "public"]

    def test_prefix_passed(self):
        """--prefix is passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve", "--prefix", "my.app")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("prefix") == "my.app"

    def test_log_level_passed(self):
        """--log-level is passed to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve", "--log-level", "DEBUG")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("log_level") == "DEBUG"

    def test_metrics_flag(self):
        """--metrics flag triggers metrics_collector creation."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("django_apcore.registry.get_metrics_collector") as mock_mc,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            mock_mc.return_value = MagicMock()
            call_command("apcore_serve", "--metrics")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("metrics_collector") is not None

    def test_settings_fallback_for_tags(self):
        """Tags fall back to APCORE_SERVE_TAGS setting."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(serve_tags=["internal"])
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("tags") == ["internal"]


class TestApcoreServePipelineFeatures:
    """apcore-mcp 0.13.0+ pipeline / observability options."""

    def _run(self, *args, **settings_overrides):
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings(**settings_overrides)
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            call_command("apcore_serve", *args)
            return mock_serve.call_args.kwargs

    def test_output_format_flag(self):
        assert self._run("--output-format", "csv").get("output_format") == "csv"

    def test_output_format_settings_fallback(self):
        kwargs = self._run(serve_output_format="jsonl")
        assert kwargs.get("output_format") == "jsonl"

    def test_strategy_flag(self):
        assert self._run("--strategy", "performance").get("strategy") == "performance"

    def test_observability_flag(self):
        assert self._run("--observability").get("observability") is True

    def test_observability_default_false(self):
        assert self._run().get("observability") is False

    def test_trace_flag(self):
        assert self._run("--trace").get("trace") is True

    def test_redact_output_default_true(self):
        assert self._run().get("redact_output") is True

    def test_no_redact_output_flag(self):
        assert self._run("--no-redact-output").get("redact_output") is False

    def test_explorer_branding_passed(self):
        with patch("django_apcore.registry.compile_network_entry") as mock_entry:
            mock_entry.return_value = MagicMock(name="bound-entry")
            kwargs = self._run(
                "--explorer",
                "--transport",
                "streamable-http",
                "--explorer-title",
                "My API",
                "--explorer-project-name",
                "proj",
                "--explorer-project-url",
                "https://example.com",
                "--jwt-secret",
                "secret",
            )
        assert kwargs.get("explorer_title") == "My API"
        assert kwargs.get("explorer_project_name") == "proj"
        assert kwargs.get("explorer_project_url") == "https://example.com"


class TestApcoreServeJWT:
    """Test JWT authentication in apcore_serve command."""

    def test_jwt_secret_flag_creates_authenticator(self):
        """--jwt-secret creates a JWTAuthenticator and passes to serve()."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("apcore_kit.mcp.JWTAuthenticator") as mock_jwt_cls,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            mock_jwt = MagicMock()
            mock_jwt_cls.return_value = mock_jwt

            call_command("apcore_serve", "--jwt-secret", "test-secret")
            mock_jwt_cls.assert_called_once_with(
                "test-secret",
                algorithms=["HS256"],
                audience=None,
                issuer=None,
            )
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("authenticator") is mock_jwt

    def test_jwt_settings_fallback(self):
        """JWT settings from Django config are used when no CLI flags."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("apcore_kit.mcp.JWTAuthenticator") as mock_jwt_cls,
        ):
            mock_settings.return_value = _mock_settings(
                jwt_secret="settings-secret",
                jwt_algorithm="RS256",
                jwt_audience="my-api",
                jwt_issuer="my-issuer",
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            mock_jwt = MagicMock()
            mock_jwt_cls.return_value = mock_jwt

            call_command("apcore_serve")
            mock_jwt_cls.assert_called_once_with(
                "settings-secret",
                algorithms=["RS256"],
                audience="my-api",
                issuer="my-issuer",
            )
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("authenticator") is mock_jwt

    def test_no_authenticator_when_no_secret(self):
        """No authenticator created when jwt_secret is not configured."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            call_command("apcore_serve")
            call_kwargs = mock_serve.call_args.kwargs
            assert call_kwargs.get("authenticator") is None

    def test_jwt_cli_overrides_settings(self):
        """CLI --jwt-* flags override Django settings."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch("apcore_kit.mcp.JWTAuthenticator") as mock_jwt_cls,
        ):
            mock_settings.return_value = _mock_settings(
                jwt_secret="settings-secret",
                jwt_algorithm="HS256",
            )
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None
            mock_jwt_cls.return_value = MagicMock()

            call_command(
                "apcore_serve",
                "--jwt-secret",
                "cli-secret",
                "--jwt-algorithm",
                "RS256",
                "--jwt-audience",
                "cli-audience",
                "--jwt-issuer",
                "cli-issuer",
            )
            mock_jwt_cls.assert_called_once_with(
                "cli-secret",
                algorithms=["RS256"],
                audience="cli-audience",
                issuer="cli-issuer",
            )

    def test_jwt_import_error_raises_command_error(self):
        """CommandError when apcore-mcp < 0.7.0 and jwt_secret is set."""
        with (
            patch(f"{_CMD}.get_apcore_settings") as mock_settings,
            patch(f"{_CMD}.get_registry") as mock_reg,
            patch(f"{_CMD}.serve") as mock_serve,
            patch.dict("sys.modules", {"apcore_kit.mcp": None}),
        ):
            mock_settings.return_value = _mock_settings()
            mock_reg.return_value = _mock_registry()
            mock_serve.return_value = None

            with pytest.raises(CommandError, match="apcore-kit\\[mcp\\]"):
                call_command("apcore_serve", "--jwt-secret", "test-secret")


class TestNetworkEntryCompilation:
    """HTTP/SSE MCP serving compiles a remote-governance-ready BoundEntry."""

    def test_compile_network_entry_is_remote_governance_ready(self, tmp_path):
        from django.test import override_settings

        acl_path = tmp_path / "acl.yaml"
        acl_path.write_text(
            "default_effect: allow\n"
            "rules:\n"
            "  - description: Allow all\n"
            '    callers: ["*"]\n'
            '    targets: ["*"]\n'
            "    effect: allow\n"
        )
        from django_apcore import registry as reg
        from django_apcore.settings import get_apcore_settings

        reg._reset_registry()
        try:
            with override_settings(
                APCORE_ACL_PATH=str(acl_path),
                APCORE_JWT_SECRET="test-secret",
            ):
                settings = get_apcore_settings()
                authenticator = reg.build_jwt_authenticator(settings)
                assert authenticator is not None
                entry = reg.compile_network_entry(
                    reg.get_registry(), authenticator=authenticator
                )
                assert entry.remote_governance_ready
                assert entry.scope.remote is True
                assert entry.scope.mode == "authorized"
        finally:
            reg._reset_registry()

    def test_compile_network_entry_requires_jwt_and_acl(self, tmp_path):
        from django.test import override_settings

        from django_apcore import registry as reg
        from django_apcore.settings import get_apcore_settings

        reg._reset_registry()
        try:
            with override_settings(APCORE_ACL_PATH=None, APCORE_JWT_SECRET=None):
                settings = get_apcore_settings()
                with pytest.raises(ValueError, match="JWT authentication"):
                    reg.compile_network_entry(
                        reg.get_registry(), authenticator=None
                    )
                authenticator = reg.build_jwt_authenticator(settings)
                assert authenticator is None
            with override_settings(
                APCORE_JWT_SECRET="test-secret", APCORE_ACL_PATH=None
            ):
                from apcore_kit.mcp import JWTAuthenticator

                auth = JWTAuthenticator("test-secret")
                with pytest.raises(ValueError, match="ACL policy"):
                    reg.compile_network_entry(reg.get_registry(), authenticator=auth)
        finally:
            reg._reset_registry()
