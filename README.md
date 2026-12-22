# django-apcore

Django integration for [APCore Kit](https://github.com/apstack/apcore-kit) (APCore 0.35) — scan your existing Django REST APIs and serve them as MCP tools for AI agents.

## Overview

**django-apcore** bridges your existing Django REST Framework and django-ninja endpoints to the [APCore](https://github.com/apstack/apcore-kit) protocol, enabling them to be served as [MCP](https://modelcontextprotocol.io/) (Model Context Protocol) tools that AI agents can discover and invoke.

The core philosophy is **scan, don't rewrite**: instead of manually defining MCP tools alongside your API endpoints, django-apcore auto-scans your existing OpenAPI schemas (via drf-spectacular or django-ninja) and generates apcore module definitions. These modules are then served to AI agents through APCore Kit's MCP surface.

## Key Features

- **`DjangoApcore` unified entry point** — single class for all django-apcore functionality
- **Auto-scan DRF endpoints** via drf-spectacular OpenAPI generation
- **Auto-scan django-ninja endpoints** via built-in OpenAPI schema extraction
- **Auto-resolve `$ref`** — Pydantic model schemas resolved from OpenAPI `$ref` references
- **Annotation inference** — GET→readonly/cacheable, DELETE→destructive, PUT→idempotent
- **Semantic module IDs** — action verbs from function names (`list`, `get`, `create`) instead of raw HTTP methods
- **Three output formats** — YAML bindings, Python `@module` wrappers, or direct registry registration
- **Output verification** — validate generated files for syntax and structure
- **AI enhancement** — auto-enhance module metadata via local SLMs (Ollama/vLLM)
- **Serve as MCP tools** via APCore Kit (`apcore_kit.mcp`) over stdio / streamable-http / SSE transports
- **Generate a CLI** — `create_cli()` turns scanned routes into an APCore Kit CLI Click app that proxies to your running server (`[cli]` extra)
- **Output formatting** — Markdown or custom formatters for LLM-friendly results
- **Governed execution** — fixed 11-step pipeline with ACL authorization, approvals, typed execution extensions, and read-only outcome observers (metrics/logging/usage)
- **YAML-based access control (ACL)** via `apcore_kit.config.ACL` + `ACLAuthorizer` for fine-grained module permissions
- **Django context factory** — maps `request.user` to apcore `Identity` automatically
- **Embedded MCP server mode** — start MCP server alongside Django on startup
- **Include/exclude endpoint filtering** with regex patterns
- **Export to OpenAI tool format** for non-MCP integrations
- **Tool Explorer** — browser-based UI for browsing schemas and testing tools interactively
- **JWT authentication** — Bearer token auth on the MCP server

## How It Works

```
Django Endpoints (DRF / django-ninja)
        │
        ▼
   ┌─────────┐     ┌───────────────┐
   │ Scanner  │────▶│ ScannedModule │  ← annotations auto-inferred
   └─────────┘     └───────┬───────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
     YAML bindings   Python @module   Registry
              │            │            │  (direct)
              └────────────┴────────────┘
                           ▼
                    ┌──────────┐
                    │ Registry │
                    └────┬─────┘
                         ▼
                    ┌──────────────────────────┐
                    │ Governed Executor        │
                    │ ACL / approval / audit / │
                    │ outcome observers        │
                    └────────────┬─────────────┘
                                 ▼
                    ┌────────────────────────┐
                    │ apcore_kit.mcp / cli   │
                    └────────────┬───────────┘
                         ▼
                   MCP Transport
              (stdio / HTTP / SSE)
                         │
                         ▼
                    AI Agent
```

## Quick Start

### 1. Install

```bash
pip install django-apcore[all]
```

### 2. Add to Django settings

```python
INSTALLED_APPS = [
    # ...
    "django_apcore",
]

APCORE_MODULE_DIR = "apcore_modules/"
```

### 3. Scan your endpoints

```bash
# Generate YAML bindings from django-ninja routes
python manage.py apcore_scan --source ninja --output yaml

# Or register directly into the registry (no files)
python manage.py apcore_scan --source ninja --output registry

# Scan DRF endpoints
python manage.py apcore_scan --source drf --output yaml

# Preview without writing
python manage.py apcore_scan --source ninja --dry-run

# Filter with regex
python manage.py apcore_scan --source drf --include "users.*" --exclude "admin.*"
```

### 4. Serve as MCP tools

```bash
# Start MCP server (stdio, default)
python manage.py apcore_serve

# HTTP transport with explorer UI
python manage.py apcore_serve --transport streamable-http --port 9090 --explorer
```

## DjangoApcore — Unified Entry Point

`DjangoApcore` is the recommended way to use django-apcore. It provides a single class for all functionality, following the same pattern as `apcore_kit.core.APCore` and `apcore_kit.mcp.APCoreMCP`.

```python
from django_apcore import DjangoApcore

app = DjangoApcore()
```

### Register modules

```python
from apcore_kit.core import ModuleAnnotations

@app.module(
    id="analytics.task_stats",
    tags=["analytics"],
    annotations=ModuleAnnotations(readonly=True, cacheable=True),
)
def task_stats() -> dict:
    """Return summary statistics about all tasks."""
    return {"total": 42, "done": 10, "pending": 32}
```

### Call modules from Django views

```python
from django.http import JsonResponse
from django_apcore import DjangoApcore

app = DjangoApcore()

# Sync view — request auto-maps to apcore Identity
def my_view(request):
    result = app.call("analytics.task_stats", request=request)
    return JsonResponse(result)

# Async view
async def my_async_view(request):
    result = await app.call_async("analytics.task_stats", request=request)
    return JsonResponse(result)

# Streaming
async def my_stream_view(request):
    async for chunk in app.stream("ai.chat", {"prompt": "hello"}, request=request):
        yield chunk

# With cancellation timeout
result = app.cancellable_call("slow.module", timeout=30, request=request)
```

### Scan, list, and describe

```python
# Scan endpoints programmatically
modules = app.scan(source="ninja", include="users")

# List registered modules
ids = app.list_modules(tags=["analytics"])

# Get module description (for LLM use)
desc = app.describe("analytics.task_stats")
```

### Task management

```python
# Submit async task
task_id = await app.submit_task("heavy.report", {"year": 2026})

# Check status
status = app.get_task_status(task_id)

# Cancel
await app.cancel_task(task_id)
```

### MCP serving and export

```python
# Start MCP server (blocking)
app.serve(transport="streamable-http", port=9090, explorer=True)

# Export as OpenAI tools
tools = app.to_openai_tools(tags=["public"], strict=True)
```

### Generate a CLI

`create_cli()` turns your scanned Django routes into an APCore Kit CLI Click app whose commands proxy to the running Django server. Requires the `[cli]` extra (`pip install django-apcore[cli]`).

```python
# cli.py — a standalone CLI for your API
from django_apcore import DjangoApcore

app = DjangoApcore()
cli = app.create_cli(
    prog_name="myapp-cli",
    base_url="http://localhost:8000",   # your running Django server
    scan_source="ninja",                 # or "drf"
)

if __name__ == "__main__":
    cli(standalone_mode=True)
```

```bash
myapp-cli apcli list                 # list all commands (one per route)
myapp-cli apcli describe orders.list # schema + annotations for a command
myapp-cli orders list                # invoke — proxies GET /orders to base_url
```

`create_cli()` runs a proxy preflight by default (`validate_proxy=True`). It resolves inherited and referenced OpenAPI parameters through APCore Kit's effective-parameter scanner, then refuses to register any operation the HTTP proxy cannot forward losslessly — for example a query parameter on a JSON-body `POST`, a body on a query-method route, or conflicting path/query/body names. The error names every offending module. Pass `validate_proxy=False` to keep the legacy best-effort behaviour.

### Singleton access

```python
# Process-wide singleton (for use across modules)
app = DjangoApcore.get_instance()
```

### Properties

| Property | Returns | Description |
|----------|---------|-------------|
| `app.registry` | `Registry` | apcore Registry singleton |
| `app.executor` | `Executor` | Governed apcore Executor |
| `app.extensions` | `ExtensionSetup` | Explicit discoverer/validator/ACL/authorizer bundle (`extension_manager` is a deprecated alias) |
| `app.context_factory` | `ContextFactory` | Django request → apcore Context |
| `app.metrics_collector` | `MetricsCollector \| None` | Metrics (if enabled) |
| `app.task_manager` | `AsyncTaskManager` | Async task manager |
| `app.settings` | `ApcoreSettings` | Validated Django settings |

## Access Control (ACL)

django-apcore reuses apcore's built-in ACL engine — you do **not** write any
permission code yourself. You declare rules in a YAML file, point a setting at
it, and every `app.call(...)` is checked before the target runs. The integration's
only job is to translate the Django request into the identity the ACL evaluates
against.

### How it fits together

```
Django request ─▶ DjangoContextFactory ─▶ apcore Identity ─▶ ACL.check() ─▶ allow / deny
                  (username, groups,        (id, roles,
                   is_staff, ...)             attrs)
```

`DjangoContextFactory` maps the authenticated user onto an apcore `Identity`:

| apcore `Identity` field | Django source |
|-------------------------|---------------|
| `id` | `request.user.username` |
| `roles` | `request.user.groups` (group names, as a tuple) |
| `attrs` | `{"is_staff": ..., "is_superuser": ...}` |

So **a user's Django Groups become their ACL roles** — group-based authorization
works out of the box with no extra wiring.

### 1. Write the ACL YAML

Rules are evaluated first-match-wins; `default_effect` applies when nothing
matches. Use `conditions.roles` to require the caller hold a given Django group:

```yaml
version: "1.0"
default_effect: deny
rules:
  # Anyone may read.
  - callers: ["*"]
    targets: ["api.tasks.list", "api.tasks.get"]
    effect: allow

  # Only members of the "editors" group may mutate.
  - callers: ["*"]
    targets: ["api.tasks.create", "api.tasks.update", "api.tasks.delete"]
    conditions:
      roles: ["editors"]
    effect: allow
```

- `targets` match against module IDs (the same IDs `app.list_modules()` returns),
  and support `*` wildcards.
- `callers` match against `Identity.id` (the username). Use `["*"]` to match any
  caller and gate purely on `conditions.roles`.
- `conditions.roles` passes when the caller's roles intersect the listed values —
  i.e. the user belongs to at least one of those Django groups.

### 2. Point a setting at it

```python
# settings.py
APCORE_ACL_PATH = BASE_DIR / "acl.yaml"   # str or Path
```

That's all — the Executor loads the file via `apcore_kit.config.ACL.load(...)`,
wraps it in `ACLAuthorizer`, and enforces it on every call.

### 3. Call with the request attached

The check only has an identity to evaluate when you pass the request through, so
the user can be resolved:

```python
def update_task(request, task_id: int):
    # If request.user is not in the "editors" group, apcore raises a
    # permission error here *before* api.tasks.update executes.
    result = app.call("api.tasks.update", {"id": task_id, ...}, request=request)
    return JsonResponse(result)
```

### Two identity sources, one ACL

The same ACL file governs both entry points — only the identity source differs:

| Entry point | Identity comes from | `roles` populated from |
|-------------|---------------------|------------------------|
| Django view (`app.call(..., request=request)`) | the Django session/user | the user's **Django Groups** |
| MCP server (`app.serve(...)`) | the validated **JWT** (`APCORE_JWT_*`) | the JWT's role/scope claims |

### Fail-closed by default

If no request is passed (or the user is anonymous), there is no identity, so any
rule with `conditions.roles` cannot match — access falls through to
`default_effect`. Keep `default_effect: deny` so unauthenticated or
unrecognised callers are denied rather than allowed.

## Installation

Install with pip, choosing the extras you need:

```bash
# All optional dependencies
pip install django-apcore[all]

# Only django-ninja scanner
pip install django-apcore[ninja]

# Only DRF scanner (via drf-spectacular)
pip install django-apcore[drf]

# Only MCP server support
pip install django-apcore[mcp]
```

### Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `django` | `>= 6.1.4` | Core framework (Python >= 3.12) |
| `apcore-kit[toolkit]` | `>= 0.3.0` | Unified APCore 0.35 SDK + scanner/writer toolkit |
| `pyyaml` | `>= 6.0.5` | YAML binding files |

### Optional Dependencies

| Extra | Package | Version | Purpose |
|-------|---------|---------|---------|
| `ninja` | `django-ninja` | `>= 1.8.0` | django-ninja endpoint scanning |
| `drf` | `drf-spectacular`, `djangorestframework` | `>= 0.30.0`, `>= 3.18.3` | DRF endpoint scanning via OpenAPI |
| `mcp` | `apcore-kit[mcp]` | `>= 0.3.0` | MCP server, transport layer, JWT auth, Tool Explorer |
| `cli` | `apcore-kit[cli]` | `>= 0.3.0` | CLI generation via `create_cli()` |

## Configuration

All settings are prefixed with `APCORE_` and read from Django's `settings.py`.

### Core Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_MODULE_DIR` | `str` | `"apcore_modules/"` | Directory for YAML binding files and `@module` Python files |
| `APCORE_AUTO_DISCOVER` | `bool` | `True` | Auto-discover bindings and `@module` functions on Django startup |
| `APCORE_BINDING_PATTERN` | `str` | `"*.binding.yaml"` | Glob pattern for discovering YAML binding files |
| `APCORE_CONTEXT_FACTORY` | `str \| None` | `None` | Dotted path to custom ContextFactory class |
| `APCORE_EXECUTOR_CONFIG` | `dict \| None` | `None` | Additional executor configuration dict |
| `APCORE_VALIDATE_INPUTS` | `bool` | `False` | Enable input validation at the executor layer |

### MCP Server Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_SERVE_TRANSPORT` | `str` | `"stdio"` | MCP transport: `"stdio"`, `"streamable-http"`, or `"sse"` |
| `APCORE_SERVE_HOST` | `str` | `"127.0.0.1"` | Host for HTTP-based transports |
| `APCORE_SERVE_PORT` | `int` | `9090` | Port for HTTP-based transports (1–65535) |
| `APCORE_SERVER_NAME` | `str` | `"apcore-mcp"` | MCP server name (1–100 characters) |
| `APCORE_SERVER_VERSION` | `str \| None` | `None` | Server version string |
| `APCORE_OUTPUT_FORMATTER` | `str \| None` | `None` | Dotted path to output formatter (e.g., `"apcore_kit.toolkit.to_markdown"`). Honoured by both `apcore_serve` and the embedded server |
| `APCORE_SERVE_STRATEGY` | `str \| None` | `None` | Retired in APCore Kit 0.3 (fixed governed pipeline); accepted and ignored with a warning |
| `APCORE_SERVE_OUTPUT_FORMAT` | `str \| None` | `None` | Tabular tool-result output: `"json"`, `"csv"`, `"jsonl"` |
| `APCORE_SERVE_OBSERVABILITY` | `bool` | `False` | Auto-wire metrics + usage collection and expose `/api/usage` endpoints |
| `APCORE_SERVE_REDACT_OUTPUT` | `bool` | `True` | Redact sensitive fields in tool results |
| `APCORE_SERVE_TRACE` | `bool` | `False` | Emit per-step pipeline timing traces |

### Extension Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_MIDDLEWARES` | `list[str]` | `[]` | Retired in APCore 0.35: Middleware was removed; a non-empty list logs a warning and is ignored. Use typed execution extensions/observers instead |
| `APCORE_ACL_PATH` | `str \| None` | `None` | Path to YAML ACL file, wrapped in `ACLAuthorizer` |
| `APCORE_MODULE_VALIDATORS` | `list[str]` | `[]` | Dotted paths to extra module validator classes |

### Explorer Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_EXPLORER_ENABLED` | `bool` | `False` | Enable the browser-based Tool Explorer UI |
| `APCORE_EXPLORER_PREFIX` | `str` | `"/explorer"` | URL prefix for the explorer UI |
| `APCORE_EXPLORER_ALLOW_EXECUTE` | `bool` | `False` | Allow tool execution from the explorer UI |
| `APCORE_EXPLORER_TITLE` | `str \| None` | `None` | Title shown in the Tool Explorer UI |
| `APCORE_EXPLORER_PROJECT_NAME` | `str \| None` | `None` | Project name shown in the Tool Explorer UI |
| `APCORE_EXPLORER_PROJECT_URL` | `str \| None` | `None` | Project URL linked from the Tool Explorer UI |

### JWT Authentication Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_JWT_SECRET` | `str \| None` | `None` | JWT secret/key. Enables JWT auth when set |
| `APCORE_JWT_ALGORITHM` | `str` | `"HS256"` | JWT algorithm (e.g., `HS256`, `RS256`) |
| `APCORE_JWT_AUDIENCE` | `str \| None` | `None` | Expected JWT `aud` claim |
| `APCORE_JWT_ISSUER` | `str \| None` | `None` | Expected JWT `iss` claim |

### AI Enhancement Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_AI_ENHANCE` | `bool` | `False` | Enable AI enhancement in `apcore_scan` |

AI enhancement also requires the `APCORE_AI_ENABLED=true` environment variable and a running SLM (Ollama/vLLM). See [APCore Kit](https://github.com/apstack/apcore-kit) for configuration.

### Observability Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_OBSERVABILITY_LOGGING` | `bool \| dict \| None` | `None` | Attach APCore Kit `LoggingObserver`/`ContextLogger` (Step 11) |
| `APCORE_TRACING` | `bool \| dict \| None` | `None` | Retired in APCore 0.35: logs a warning; use standard OpenTelemetry with `TraceContext` |
| `APCORE_METRICS` | `bool \| dict \| None` | `None` | Attach APCore Kit `MetricsObserver` + `MetricsCollector` |

<details>
<summary>Observability dict options</summary>

```python
# Logging
APCORE_OBSERVABILITY_LOGGING = {
    "log_inputs": True,
    "log_outputs": True,
    "level": "info",          # trace, debug, info, warn, error, fatal
    "format": "json",
    "redact_sensitive": True,
}

# Tracing exporters were retired in APCore 0.35. Propagate W3C trace context
# with apcore_kit.core.TraceContext and let the host's OpenTelemetry SDK own
# spans and export.

# Metrics
APCORE_METRICS = {
    "buckets": [0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
}
```

</details>

### Embedded Server Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_EMBEDDED_SERVER` | `bool \| dict \| None` | `None` | Start an embedded MCP server on Django startup |

```python
APCORE_EMBEDDED_SERVER = {
    "transport": "streamable-http",
    "host": "127.0.0.1",
    "port": 9090,
    "name": "embedded-mcp",
}
```

The embedded server also honours the **MCP Server Settings**, **Explorer Settings**,
and **JWT Authentication Settings** above: output formatting, `observability`,
`redact_output`, `trace`, and the Tool Explorer UI/branding all apply to the
embedded server, not just `apcore_serve`. Pipeline strategies are retired.

### Task & Cancellation Settings

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `APCORE_TASK_MAX_CONCURRENT` | `int` | `10` | Max concurrent async tasks |
| `APCORE_TASK_MAX_TASKS` | `int` | `1000` | Max total tasks in queue |
| `APCORE_TASK_CLEANUP_AGE` | `int` | `3600` | Seconds before completed tasks are cleaned up |
| `APCORE_CANCEL_DEFAULT_TIMEOUT` | `int \| None` | `None` | Default cancellation timeout (seconds) |

## Management Commands

### `apcore_scan`

Scan Django API endpoints and generate apcore module definitions.

```bash
python manage.py apcore_scan --source <ninja|drf> [options]
```

| Option | Short | Description |
|--------|-------|-------------|
| `--source` | `-s` | **Required.** Scanner source: `ninja` or `drf` |
| `--output` | `-o` | Output format: `yaml` (default), `python`, or `registry` |
| `--dir` | `-d` | Output directory (default: `APCORE_MODULE_DIR`) |
| `--dry-run` | | Preview output without writing files |
| `--verify` | | Verify written output files (YAML validity, Python syntax) |
| `--include` | | Regex pattern to include endpoints |
| `--exclude` | | Regex pattern to exclude endpoints |
| `--ai-enhance` | | Enhance module metadata via local SLM |

### `apcore_serve`

Start an MCP server with registered apcore modules.

```bash
python manage.py apcore_serve [options]
```

| Option | Short | Description |
|--------|-------|-------------|
| `--transport` | `-t` | `stdio`, `streamable-http`, or `sse` |
| `--host` | | Host for HTTP transports |
| `--port` | `-p` | Port for HTTP transports |
| `--name` | | MCP server name |
| `--server-version` | | Server version string |
| `--explorer` | | Enable the browser-based Tool Explorer UI (HTTP only) |
| `--explorer-prefix` | | URL prefix for the explorer UI (default: `/explorer`) |
| `--allow-execute` | | Allow tool execution from the explorer UI |
| `--explorer-title` | | Title shown in the Tool Explorer UI |
| `--explorer-project-name` | | Project name shown in the Tool Explorer UI |
| `--explorer-project-url` | | Project URL linked from the Tool Explorer UI |
| `--validate-inputs` | | Enable input validation |
| `--metrics` | | Enable Prometheus `/metrics` endpoint |
| `--observability` | | Auto-wire metrics + usage collection and `/api/usage` endpoints |
| `--strategy` | | Retired pipeline strategy (accepted for compatibility; ignored with a warning) |
| `--output-format` | | Tabular tool-result output (`json`, `csv`, `jsonl`) |
| `--no-redact-output` | | Disable redaction of sensitive fields in tool results |
| `--trace` | | Enable per-step pipeline timing traces |
| `--log-level` | | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `--tags` | | Filter modules by tags (comma-separated) |
| `--prefix` | | Filter modules by ID prefix |
| `--output-formatter` | | Dotted path to output formatter (e.g., `apcore_kit.toolkit.to_markdown`) |
| `--jwt-secret` | | JWT secret/key for authentication |
| `--jwt-algorithm` | | JWT algorithm (default: `HS256`) |
| `--jwt-audience` | | Expected JWT `aud` claim |
| `--jwt-issuer` | | Expected JWT `iss` claim |

### `apcore_export`

Export registered modules to OpenAI tool format.

```bash
python manage.py apcore_export [options]
```

| Option | Description |
|--------|-------------|
| `--format` | Export format: `openai-tools` (default) |
| `--strict` | Enable strict mode for OpenAI Structured Outputs |
| `--embed-annotations` | Embed module annotations in output |
| `--tags` | Filter by tags (space-separated) |
| `--prefix` | Prefix for tool names |

### `apcore_tasks`

Manage async tasks.

```bash
python manage.py apcore_tasks <list|cancel|cleanup> [options]
```

## Legacy API (Shortcuts)

For projects not using `DjangoApcore`, the function-based shortcuts are still available:

```python
from django_apcore.shortcuts import (
    executor_call,          # sync call
    executor_call_async,    # async call
    executor_stream,        # streaming
    cancellable_call,       # call with CancelToken
    cancellable_call_async, # async cancellable
    submit_task,            # submit async task
    get_task_status,        # query task status
    cancel_task,            # cancel task
    report_progress,        # MCP progress
    elicit,                 # MCP user input
)

# Example
def my_view(request):
    result = executor_call("users.list", {"page": 1}, request=request)
    return JsonResponse(result)
```

## Comparison with Other MCP Solutions

| Feature | django-apcore | django-mcp-server | django-mcp | django-ninja-mcp | FastMCP | fastapi-mcp |
|---------|:---:|:---:|:---:|:---:|:---:|:---:|
| **Approach** | Scan existing endpoints | Define new tools | Define new tools | Scan ninja endpoints | Define new tools | Scan FastAPI endpoints |
| **DRF support** | Yes (via drf-spectacular) | Yes (opt-in decorators) | No | No | No (not Django) | No (FastAPI only) |
| **django-ninja support** | Yes | No | No | Yes | No (not Django) | No (FastAPI only) |
| **Unified client class** | `DjangoApcore` | No | No | No | No | No |
| **Schema source** | Auto from OpenAPI | Model/serializer introspection | Manual | Auto from OpenAPI | Manual | Auto from OpenAPI |
| **Transport: stdio** | Yes | Yes | No | No | Yes | No |
| **Transport: streamable-http** | Yes | Yes | No | No | Yes | Yes |
| **Transport: SSE** | Yes | No | Yes | Yes | Yes | Yes |
| **Annotation inference** | Yes | No | No | No | No | No |
| **Output verification** | Yes | No | No | No | No | No |
| **AI enhancement** | Yes | No | No | No | No | No |
| **TraceContext propagation** | Yes | No | No | No | Yes | No |
| **Metrics collection** | Yes | No | No | No | No | No |
| **Typed execution extensions** | Yes | No | No | No | Yes | No |
| **YAML-based ACL** | Yes | No | No | No | No | No |
| **Identity mapping** | Yes (Django User) | DRF auth classes | No | No | Per-component auth | FastAPI Depends() |
| **Export to OpenAI tools** | Yes | No | No | No | No | No |
| **JWT authentication** | Yes | No | No | No | No | No |

## Demo Project

The [`examples/task_manager/`](examples/task_manager/) directory contains a Task Manager API demo showcasing all major features. See also [`examples/acl_demo/`](examples/acl_demo/) for a focused ACL-enforcement example.

```bash
cd examples/task_manager
docker compose up --build
```

| Service | URL | Description |
|---------|-----|-------------|
| `web` | http://localhost:8000 | Django API server (django-ninja) |
| `mcp` | http://localhost:9090 | MCP server with Tool Explorer |

See [`examples/task_manager/README.md`](examples/task_manager/README.md) for full setup instructions and `DjangoApcore` usage examples.

## Requirements

- Python 3.12+ (required by Django 6.1)
- Django 6.1.4+
- apcore-kit[toolkit] >= 0.3.0 (APCore 0.35)

## License

MIT
