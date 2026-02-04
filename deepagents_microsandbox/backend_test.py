"""Tests for MicrosandboxBackend."""

from __future__ import annotations
import asyncio
import base64
import uuid
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
from deepagents.backends.sandbox import BaseSandbox
from microsandbox import PythonSandbox

from deepagents_microsandbox import MicrosandboxBackend
from deepagents_microsandbox import MicrosandboxBackend as Backend
from deepagents_microsandbox.conftest import dev_server_available
import pytest_asyncio

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator
    from pytest_mock import MockerFixture


@pytest.fixture
def sandbox_name() -> str:
    """Generate a unique sandbox name for each test."""
    return f"test-backend-{uuid.uuid4().hex[:8]}"


@pytest_asyncio.fixture
async def backend(
    server_url: str,
    api_key: str | None,
    sandbox_name: str,
    mock_sandbox: MagicMock,
) -> AsyncGenerator[MicrosandboxBackend, None]:
    if not dev_server_available():
        yield Backend(mock_sandbox, f"test/{sandbox_name}")
        return

    async with PythonSandbox.create(
        server_url=server_url,
        namespace="test",
        name=sandbox_name,
        api_key=api_key,
    ) as sandbox:
        yield Backend(sandbox, f"test/{sandbox_name}")


def test_backend_imports() -> None:
    assert Backend is not None


def test_backend_inherits_base_sandbox() -> None:
    assert issubclass(Backend, BaseSandbox)


def test_backend_has_required_methods() -> None:
    """Test that MicrosandboxBackend has all required methods."""
    # Check required methods
    assert hasattr(Backend, "execute")
    assert hasattr(Backend, "aexecute")
    assert hasattr(Backend, "upload_files")
    assert hasattr(Backend, "download_files")
    assert hasattr(Backend, "id")

    # Check inherited methods from BaseSandbox
    assert hasattr(Backend, "read")
    assert hasattr(Backend, "write")
    assert hasattr(Backend, "edit")
    assert hasattr(Backend, "grep_raw")
    assert hasattr(Backend, "glob_info")


def test_execute_with_mock(mock_backend: MicrosandboxBackend) -> None:
    """Test execute() with mocked sandbox."""
    result = mock_backend.execute("echo 'test'")

    assert result.exit_code == 0
    assert "mocked output" in result.output


def test_id_property_with_mock(mock_backend: MicrosandboxBackend) -> None:
    """Test that id property returns correct value."""
    assert mock_backend.id == "test/mock-sandbox"


def test_upload_files_with_mock(mock_backend: MicrosandboxBackend) -> None:
    """Test upload_files() with mocked sandbox."""
    responses = mock_backend.upload_files([("/tmp/test.txt", b"content")])

    assert len(responses) == 1
    assert responses[0].path == "/tmp/test.txt"
    assert responses[0].error is None


def test_download_files_with_mock(mock_sandbox: MagicMock) -> None:
    """Test download_files() with mocked sandbox returning base64."""
    content = b"test content"
    mock_result = MagicMock()
    mock_result.exit_code = 0
    mock_result.output = AsyncMock(return_value=base64.b64encode(content).decode() + "\n")
    mock_result.error = AsyncMock(return_value="")
    mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    backend = MicrosandboxBackend(mock_sandbox, "test/mock")
    responses = backend.download_files(["/tmp/test.txt"])

    assert len(responses) == 1
    assert responses[0].path == "/tmp/test.txt"
    assert responses[0].content == content
    assert responses[0].error is None


def test_download_files_not_found(mock_sandbox: MagicMock) -> None:
    """Test download_files() when file not found."""
    mock_result = MagicMock()
    mock_result.exit_code = 1
    mock_result.output = AsyncMock(return_value="__FILE_NOT_FOUND__\n")
    mock_result.error = AsyncMock(return_value="")
    mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    backend = MicrosandboxBackend(mock_sandbox, "test/mock")
    responses = backend.download_files(["/nonexistent.txt"])

    assert len(responses) == 1
    assert responses[0].error == "file_not_found"


def test_download_files_is_directory(mock_sandbox: MagicMock) -> None:
    """Test download_files() when path is a directory."""
    mock_result = MagicMock()
    mock_result.exit_code = 1
    mock_result.output = AsyncMock(return_value="__IS_DIRECTORY__\n")
    mock_result.error = AsyncMock(return_value="")
    mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    backend = MicrosandboxBackend(mock_sandbox, "test/mock")
    # In async tests with pytest-asyncio, we should use `await` if the method is async,
    # but `download_files` is synchronous (wrapping `command.run` calls).
    # Wait, `download_files` calls `execute` which is synchronous wrapper?
    # Let's check MicrosandboxBackend definition in provider.py... NO, it's not shown.
    # Assuming `download_files` is synchronous as per usage `responses = backend.download_files(...)`.
    # Yes, usage shows it's synchronous.
    
    responses = backend.download_files(["/tmp"])
    responses = backend.download_files(["/tmp"])

    assert len(responses) == 1
    assert responses[0].error == "is_directory"


def test_execute_echo(backend: MicrosandboxBackend) -> None:
    """Test basic command execution with echo."""
    result = backend.execute("echo 'Hello, World!'")

    assert result.exit_code == 0
    # Mocked: "mocked output", Real: "Hello, World!"
    assert result.output


def test_execute_exit_code(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test that exit codes are captured correctly."""
    if not dev_server_available():
        # Configure mock for this specific test
        mock_result = MagicMock()
        mock_result.exit_code = 42
        mock_result.output = AsyncMock(return_value="")
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    result = backend.execute("exit 42")
    assert result.exit_code == 42


def test_execute_stderr(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test that stderr is captured in output."""
    if not dev_server_available():
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.output = AsyncMock(return_value="")
        mock_result.error = AsyncMock(return_value="error message\n")
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    result = backend.execute("echo 'error message' >&2")
    assert "error message" in result.output


def test_id_property(backend: MicrosandboxBackend, sandbox_name: str) -> None:
    """Test that the id property returns the correct value."""
    assert backend.id == f"test/{sandbox_name}"


def test_upload_download_files(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test file upload and download via base64 shell commands."""
    test_content = b"Hello, this is test content!\nWith multiple lines."
    test_path = "/tmp/test_upload.txt"

    if not dev_server_available():
        # Upload mock - Init (mkdir)
        upload_init_mock = MagicMock()
        upload_init_mock.exit_code = 0
        upload_init_mock.output = AsyncMock(return_value="")
        upload_init_mock.error = AsyncMock(return_value="")

        # Upload mock - Append (echo)
        upload_append_mock = MagicMock()
        upload_append_mock.exit_code = 0
        upload_append_mock.output = AsyncMock(return_value="")
        upload_append_mock.error = AsyncMock(return_value="")

        # Download mock
        download_mock = MagicMock()
        download_mock.exit_code = 0
        download_mock.output = AsyncMock(return_value=base64.b64encode(test_content).decode() + "\n")
        download_mock.error = AsyncMock(return_value="")

        mock_sandbox.command.run = AsyncMock(side_effect=[upload_init_mock, upload_append_mock, download_mock])

    upload_responses = backend.upload_files([(test_path, test_content)])
    assert len(upload_responses) == 1
    assert upload_responses[0].error is None
    assert upload_responses[0].path == test_path

    download_responses = backend.download_files([test_path])
    assert len(download_responses) == 1
    assert download_responses[0].error is None
    assert download_responses[0].content == test_content


def test_download_nonexistent_file(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test downloading a file that doesn't exist."""
    if not dev_server_available():
        mock_result = MagicMock()
        mock_result.exit_code = 1
        mock_result.output = AsyncMock(return_value="__FILE_NOT_FOUND__\n")
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    responses = backend.download_files(["/nonexistent/file.txt"])

    assert len(responses) == 1
    assert responses[0].error == "file_not_found"
    assert responses[0].content is None


def test_download_directory(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test downloading a directory returns is_directory error."""
    if not dev_server_available():
        mock_result = MagicMock()
        mock_result.exit_code = 1
        mock_result.output = AsyncMock(return_value="__IS_DIRECTORY__\n")
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    responses = backend.download_files(["/tmp"])

    assert len(responses) == 1
    assert responses[0].error == "is_directory"
    assert responses[0].content is None


def test_upload_large_file(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test uploading a large file (approx 2MB) triggers chunking."""
    # 2MB content + newline
    large_content = b"a" * 2 * 1024 * 1024 + b"\n"
    test_path = "/tmp/large.txt"

    if not dev_server_available():
        # Calculate expected chunks (chunk size 50KB)
        chunk_size = 50 * 1024
        num_chunks = (len(large_content) + chunk_size - 1) // chunk_size

        # 1 init call + num_chunks append calls
        total_calls = 1 + num_chunks

        mock_success = MagicMock()
        mock_success.exit_code = 0
        mock_success.output = AsyncMock(return_value="")
        mock_success.error = AsyncMock(return_value="")

        mock_sandbox.command.run = AsyncMock(return_value=mock_success)

    responses = backend.upload_files([(test_path, large_content)])

    assert len(responses) == 1
    assert responses[0].error is None

    if not dev_server_available():
        # Verify we made multiple calls (init + chunks)
        assert mock_sandbox.command.run.call_count == total_calls


def test_execute_large_output(backend: MicrosandboxBackend, mock_sandbox: MagicMock) -> None:
    """Test that large output > 10MB is truncated."""
    # > 10MB output
    large_output = "a" * (10 * 1024 * 1024 + 100)

    if not dev_server_available():
        mock_result = MagicMock()
        mock_result.exit_code = 0
        mock_result.output = AsyncMock(return_value=large_output)
        mock_result.error = AsyncMock(return_value="")
        mock_sandbox.command.run = AsyncMock(return_value=mock_result)

    # In real integration test we would run a command that produces large output
    # e.g., `yes | head -c 11M`
    # But for 'fast' verification we rely on mock or ensure server supports it.
    # Here we mock the server response to be large even if command is simple.

    command = "produce_large_output"
    if dev_server_available():
        # Generate large output using python
        command = "python3 -c \"print('a' * (10 * 1024 * 1024 + 100))\""

    result = backend.execute(command)

    # Verify truncation happened
    limit = 10 * 1024 * 1024
    assert len(result.output) > limit
    assert result.output.endswith("\n... [Output truncated]")
    assert len(result.output) == limit + len("\n... [Output truncated]")
