# AGENTS.md

## Project Overview
`deepagents-microsandbox` is a Python package that implements a sandbox backend for the [DeepAgents](https://github.com/shkarupa-alex/deepagents) framework using [Microsandbox](https://github.com/shkarupa-alex/microsandbox). It allows DeepAgents to execute code and commands in isolated microsandbox environments.

- **Repository**: [deepagents-microsandbox](https://github.com/shkarupa-alex/deepagents-microsandbox)
- **Language**: Python 3.11+
- **Dependency Manager**: `uv`

## Project Structure

```
deepagents-microsandbox/
├── deepagents_microsandbox/
│   ├── backend.py           # MicrosandboxBackend implementation
│   ├── provider.py          # MicrosandboxProvider implementation
│   ├── backend_test.py      # Backend unit and integration tests
│   └── provider_test.py     # Provider unit and integration tests
├── pyproject.toml           # Project configuration and dependencies
├── uv.lock                  # Dependency lock file
└── AGENTS.md                # Documentation for AI coding agents
```

## Architecture

This package provides two main components in the `deepagents_microsandbox` package:

### 1. `MicrosandboxProvider` (`provider.py`)
- Implements `SandboxProvider` from `deepagents`.
- Responsible for the lifecycle of sandboxes (create, get, list, delete).
- Interacts with the Microsandbox API server to provision environments.

### 2. `MicrosandboxBackend` (`backend.py`)
- Implements `SandboxBackend` from `deepagents`.
- Represents a single active sandbox instance.
- Handles file operations (`read_file`, `write_file`, `list_dir`) and command execution (`execute`).
- Connects to a specific microsandbox instance via HTTP.

## Development Standards

### Dependency Management
This project uses `uv` for all dependency management and running commands.
- **Install dependencies**: `uv sync`
- **Add dependency**: `uv add <package>`
- **Add dev dependency**: `uv add --dev <package>`

### Code Style
- **Formatter/Linter**: `ruff` is used for linting and formatting. configuration is in `pyproject.toml`.
- **Type Hints**: strict typing is enforced. usage of `mypy` is recommended.
- **Docstrings**: Google-style docstrings are required for public APIs.

### Testing
Tests are located in `*_test.py` files alongside the source code.

#### Unit Tests (Mocked)
Tests that do not require a running microsandbox server. These mock network requests.
```bash
uv run pytest
```

#### Integration Tests (Real Server)
Tests that run against a live microsandbox server.
To run these, you must have a microsandbox server running (e.g., `msb server start --dev`).
```bash
MICROSANDBOX_DEV_SERVER=http://127.0.0.1:5555 uv run pytest
```

## Key Files
- `pyproject.toml`: Project configuration, dependencies, and tool settings.
- `deepagents_microsandbox/provider.py`: Provider implementation.
- `deepagents_microsandbox/backend.py`: Backend implementation.
- `deepagents_microsandbox/backend_test.py`: Tests for the backend.
- `deepagents_microsandbox/provider_test.py`: Tests for the provider.
