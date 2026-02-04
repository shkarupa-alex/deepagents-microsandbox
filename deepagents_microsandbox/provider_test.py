"""Tests for MicrosandboxProvider."""

from __future__ import annotations
import asyncio
import uuid
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from deepagents.backends.sandbox import SandboxProvider

from deepagents_microsandbox import MicrosandboxProvider
from deepagents_microsandbox import MicrosandboxProvider as Provider
from deepagents_microsandbox.conftest import dev_server_available
import pytest_asyncio

if TYPE_CHECKING:
    from deepagents_microsandbox import MicrosandboxProvider
    from pytest_mock import MockerFixture


@pytest.fixture
def provider(server_url: str, api_key: str | None, mocker: MockerFixture) -> MicrosandboxProvider:
    """Create a MicrosandboxProvider - real or mocked based on env."""
    if not dev_server_available():
        mock_session_cls = mocker.patch("deepagents_microsandbox.provider.aiohttp.ClientSession")
        mock_session = MagicMock()
        mock_session.close = AsyncMock()
        mock_session_cls.return_value = mock_session

        mock_sandbox_cls = mocker.patch("deepagents_microsandbox.provider.PythonSandbox")
        mock_sandbox = MagicMock()
        mock_sandbox._name = "mock-sandbox"  # noqa: SLF001
        mock_sandbox._session = mock_session  # noqa: SLF001
        mock_sandbox.start = AsyncMock()
        mock_sandbox.stop = AsyncMock()

        # Mock command execution
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.output = AsyncMock(return_value="mocked output\n")
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command = MagicMock()
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

        mock_sandbox_cls.return_value = mock_sandbox

        return Provider(server_url="http://mock:5555", namespace="test")

    return Provider(server_url=server_url, api_key=api_key, namespace="test")


@pytest.fixture
def unique_name() -> str:
    """Generate a unique sandbox name for each test."""
    return f"provider-test-{uuid.uuid4().hex[:8]}"


def test_provider_imports() -> None:
    """Test that MicrosandboxProvider can be imported."""
    assert Provider is not None


def test_provider_inherits_sandbox_provider() -> None:
    """Test that MicrosandboxProvider inherits from SandboxProvider."""
    assert issubclass(Provider, SandboxProvider)


def test_provider_interface() -> None:
    """Test that MicrosandboxProvider has all required methods."""
    # Check required methods
    assert hasattr(Provider, "list")
    assert hasattr(Provider, "get_or_create")
    assert hasattr(Provider, "delete")

    # Check async variants
    assert hasattr(Provider, "alist")
    assert hasattr(Provider, "aget_or_create")
    assert hasattr(Provider, "adelete")


def test_list_delegates_to_alist(mocker: MockerFixture) -> None:
    """Test that list() delegates to alist()."""
    provider = Provider(server_url="http://localhost:5555")

    mock_alist = mocker.patch.object(provider, "alist", new_callable=AsyncMock)
    expected_result = MagicMock()
    mock_alist.return_value = expected_result

    result = provider.list(cursor="abc", namespace="test")

    assert result == expected_result
    mock_alist.assert_called_once_with(cursor="abc", namespace="test")


def test_provider_default_values() -> None:
    """Test that provider uses sensible defaults."""
    provider = Provider()

    assert provider._server_url == "http://127.0.0.1:5555"  # noqa: SLF001
    assert provider._namespace == "default"  # noqa: SLF001
    assert provider._active_sandboxes == {}  # noqa: SLF001


def test_get_or_create_with_mock(mock_provider: MicrosandboxProvider) -> None:
    """Test get_or_create() with mocked sandbox."""
    sandbox = mock_provider.get_or_create(sandbox_id="test-sandbox")

    assert sandbox is not None
    assert sandbox.id == "test/mock-sandbox"


def test_delete_with_mock(mock_provider: MicrosandboxProvider) -> None:
    """Test delete() with mocked sandbox."""
    sandbox = mock_provider.get_or_create(sandbox_id="test-sandbox")
    mock_provider.delete(sandbox_id=sandbox.id)


def test_delete_nonexistent_idempotent(mock_provider: MicrosandboxProvider) -> None:
    """Test that deleting nonexistent sandbox doesn't raise."""
    mock_provider.delete(sandbox_id="nonexistent-sandbox")


@pytest.mark.asyncio
async def test_get_or_create_new_sandbox(provider: MicrosandboxProvider, unique_name: str, mocker: MockerFixture) -> None:
    """Test creating a new sandbox."""
    if not dev_server_available():
        # Mock mode - use existing mock_provider behavior
        mock_session_cls = mocker.patch("deepagents_microsandbox.provider.aiohttp.ClientSession")
        mock_session = MagicMock()
        mock_session.close = AsyncMock()
        mock_session_cls.return_value = mock_session

        mock_sandbox_cls = mocker.patch("deepagents_microsandbox.provider.PythonSandbox")
        mock_sandbox = MagicMock()
        mock_sandbox._name = unique_name  # noqa: SLF001
        mock_sandbox.start = AsyncMock()
        mock_sandbox.stop = AsyncMock()

        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.output = AsyncMock(return_value="test\n")
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command = MagicMock()
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

        mock_sandbox_cls.return_value = mock_sandbox

        test_provider = Provider(server_url="http://mock:5555", namespace="test")
        sandbox = await test_provider.aget_or_create(sandbox_id=unique_name, timeout=180, memory=512)

        assert sandbox is not None
        assert sandbox.id == f"test/{unique_name}"

        result = await sandbox.aexecute("echo 'test'")
        assert result.exit_code == 0

        await test_provider.adelete(sandbox_id=sandbox.id)
        return

    try:
        sandbox = await provider.aget_or_create(sandbox_id=unique_name, timeout=180, memory=512)

        assert sandbox is not None
        assert sandbox.id == f"test/{unique_name}"

        result = await sandbox.aexecute("echo 'test'")
        assert result.exit_code == 0
        assert "test" in result.output
    finally:
        await provider.adelete(sandbox_id=f"test/{unique_name}")


@pytest.mark.asyncio
async def test_delete_idempotent(provider: MicrosandboxProvider, unique_name: str, mocker: MockerFixture) -> None:
    """Test that delete is idempotent."""
    if not dev_server_available():
        mock_session_cls = mocker.patch("deepagents_microsandbox.provider.aiohttp.ClientSession")
        mock_session = MagicMock()
        mock_session.close = AsyncMock()
        mock_session_cls.return_value = mock_session

        mock_sandbox_cls = mocker.patch("deepagents_microsandbox.provider.PythonSandbox")
        mock_sandbox = MagicMock()
        mock_sandbox._name = unique_name  # noqa: SLF001
        mock_sandbox.start = AsyncMock()
        mock_sandbox.stop = AsyncMock()
        mock_sandbox_cls.return_value = mock_sandbox

        test_provider = Provider(server_url="http://mock:5555", namespace="test")
        sandbox = await test_provider.aget_or_create(sandbox_id=unique_name)
        sandbox_id = sandbox.id

        await test_provider.adelete(sandbox_id=sandbox_id)
        await test_provider.adelete(sandbox_id=sandbox_id)  # Should not raise
        return

    sandbox = await provider.aget_or_create(sandbox_id=unique_name)
    sandbox_id = sandbox.id

    await provider.adelete(sandbox_id=sandbox_id)
    await provider.adelete(sandbox_id=sandbox_id)  # Should not raise


@pytest.mark.asyncio
async def test_alist_returns_sandboxes(provider: MicrosandboxProvider, mocker: MockerFixture) -> None:
    """Test listing sandboxes."""
    if not dev_server_available():
        # Mock mode
        mock_response = {
            "jsonrpc": "2.0",
            "result": {
                "sandboxes": [
                    {
                        "namespace": "default",
                        "name": "mock-sandbox-1",
                        "running": True,
                        "cpu_usage": 10.0,
                        "memory_usage": 128,
                        "disk_usage": 1024,
                    },
                    {
                        "namespace": "test",
                        "name": "mock-sandbox-2",
                        "running": False,
                    },
                ]
            },
            "id": "mock-id",
        }

        mock_session_cls = mocker.patch("deepagents_microsandbox.provider.aiohttp.ClientSession")
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session_cls.return_value.__aenter__.return_value = mock_session

        # Mock the post request response
        mock_post_context = MagicMock()
        mock_response_obj = MagicMock()
        mock_response_obj.status = 200
        mock_response_obj.raise_for_status = MagicMock()
        mock_response_obj.json = AsyncMock(return_value=mock_response)

        mock_post_context.__aenter__.return_value = mock_response_obj
        mock_session.post.return_value = mock_post_context

        # Test verify
        result = await provider.alist()

        assert len(result["items"]) == 2
        assert result["items"][0]["sandbox_id"] == "default/mock-sandbox-1"
        assert result["items"][0]["metadata"]["running"] is True
        assert result["items"][1]["sandbox_id"] == "test/mock-sandbox-2"
        return

    # Real server mode
    # Create a sandbox first to ensure list isn't empty
    sandbox = await provider.aget_or_create(memory=256)
    try:
        result = await provider.alist()
        assert len(result["items"]) >= 1

        # Verify we can find our sandbox in the list
        found = False
        for item in result["items"]:
            if item["sandbox_id"] == sandbox.id:
                found = True
                break
        assert found, (
            f"Created sandbox {sandbox.id} not found in alist results: {[i['sandbox_id'] for i in result['items']]}"
        )

    finally:
        await provider.adelete(sandbox_id=sandbox.id)


def test_delete_nonexistent(provider: MicrosandboxProvider) -> None:
    """Test that deleting a nonexistent sandbox doesn't raise."""
    provider.delete(sandbox_id="nonexistent-sandbox-12345")
