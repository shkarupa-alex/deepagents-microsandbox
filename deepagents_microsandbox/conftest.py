"""Shared test fixtures and markers for microsandbox tests."""

from __future__ import annotations
import os
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

# Environment variable for real server testing
DEV_SERVER_ENV = "MICROSANDBOX_DEV_SERVER"


def dev_server_available() -> bool:
    """Check if a Microsandbox dev server is available for integration tests."""
    return os.environ.get(DEV_SERVER_ENV) is not None


@pytest.fixture
def server_url() -> str:
    """Get the Microsandbox server URL from environment."""
    return os.environ.get(DEV_SERVER_ENV, "http://127.0.0.1:5555")


@pytest.fixture
def api_key() -> str | None:
    """Get the optional API key from environment."""
    return os.environ.get("MSB_API_KEY")


@pytest.fixture
def mock_command_result() -> MagicMock:
    """Create a mock command execution result."""
    result = MagicMock()
    result.exit_code = 0
    result.output = AsyncMock(return_value="mocked output\n")
    result.error = AsyncMock(return_value="")
    return result


@pytest.fixture
def mock_sandbox(mock_command_result: MagicMock) -> MagicMock:
    """Create a mock PythonSandbox instance."""
    sandbox = MagicMock()
    sandbox._name = "mock-sandbox"  # noqa: SLF001
    sandbox._namespace = "test"  # noqa: SLF001
    sandbox._session = MagicMock()  # noqa: SLF001
    sandbox.start = AsyncMock()
    sandbox.stop = AsyncMock()

    # Mock command execution
    sandbox.command = MagicMock()
    sandbox.command.run = AsyncMock(return_value=mock_command_result)

    return sandbox


@pytest.fixture
def mock_backend(mock_sandbox: MagicMock) -> Generator:
    """Create a MicrosandboxBackend with a mocked sandbox."""
    from deepagents_microsandbox import MicrosandboxBackend

    backend = MicrosandboxBackend(mock_sandbox, "test/mock-sandbox")
    return backend


@pytest.fixture
def mock_provider() -> Generator:
    """Create a MicrosandboxProvider with mocked internals."""
    from deepagents_microsandbox import MicrosandboxProvider

    with patch("deepagents_microsandbox.provider.aiohttp.ClientSession") as mock_session_cls:
        mock_session = MagicMock()
        mock_session.close = AsyncMock()
        mock_session_cls.return_value = mock_session

        with patch("deepagents_microsandbox.provider.PythonSandbox") as mock_sandbox_cls:
            mock_sandbox = MagicMock()
            mock_sandbox._name = "mock-sandbox"  # noqa: SLF001
            mock_sandbox._session = mock_session  # noqa: SLF001
            mock_sandbox.start = AsyncMock()
            mock_sandbox.stop = AsyncMock()
            mock_sandbox_cls.return_value = mock_sandbox

            provider = MicrosandboxProvider(
                server_url="http://mock:5555",
                namespace="test",
            )
            yield provider
