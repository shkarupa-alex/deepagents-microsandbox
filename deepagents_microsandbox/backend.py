"""Microsandbox backend for DeepAgents.

This module provides MicrosandboxBackend, a sandbox backend implementation
that executes commands in Microsandbox containers.
"""

from __future__ import annotations
import asyncio
import base64
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, cast

import aiohttp
from deepagents.backends.protocol import ExecuteResponse, FileDownloadResponse, FileOperationError, FileUploadResponse
from deepagents.backends.sandbox import BaseSandbox

if TYPE_CHECKING:
    from microsandbox import PythonSandbox


class MicrosandboxBackend(BaseSandbox):
    """Microsandbox backend for DeepAgents.

    This backend executes commands in Microsandbox containers via the
    Microsandbox SDK. It inherits from BaseSandbox, which provides
    implementations for read, write, edit, grep, and glob operations
    using shell commands executed via execute().

    The Microsandbox SDK is async-only, so this backend uses asyncio.run()
    to bridge sync execute() calls to the async API. For async callers,
    use aexecute() directly for better performance.

    Example:
        ```python
        from microsandbox import PythonSandbox
        from deepagents_microsandbox import MicrosandboxBackend


        async def main():
            async with PythonSandbox.create(name="my-sandbox") as sandbox:
                backend = MicrosandboxBackend(sandbox, sandbox.name)
                result = backend.execute("echo 'Hello, World!'")
                print(result.output)


        asyncio.run(main())
        ```
    """

    def __init__(
        self,
        sandbox: PythonSandbox,
        sandbox_id: str,
        *,
        timeout: int = 30 * 60,
    ) -> None:
        """Initialize the Microsandbox backend.

        Args:
            sandbox: An active Microsandbox PythonSandbox instance.
                Must already be started (inside async context manager or
                after calling start()).
            sandbox_id: Unique identifier for this sandbox instance.
                Typically, in the format "namespace/name".
            timeout: Command execution timeout in seconds. Default: 30 minutes.
        """
        self._sandbox = sandbox
        self._sandbox_id = sandbox_id
        self._timeout = timeout

    @property
    def id(self) -> str:
        """Return the unique identifier for this sandbox."""
        return self._sandbox_id

    def execute(self, command: str) -> ExecuteResponse:
        """Execute a command synchronously.

        This method bridges to the async Microsandbox SDK by using
        asyncio.run(). For async callers, use aexecute() instead.

        Args:
            command: Shell command to execute.

        Returns:
            ExecuteResponse with combined stdout/stderr output and exit code.
        """
        return asyncio.run(self.aexecute(command))

    async def aexecute(self, command: str) -> ExecuteResponse:
        """Execute a command asynchronously.

        This is the native async implementation that directly calls
        the Microsandbox SDK.

        Args:
            command: Shell command to execute.

        Returns:
            ExecuteResponse with combined stdout/stderr output and exit code.
        """
        async with self._ensure_session():
            result = await self._sandbox.command.run(
                command="bash",
                args=["-c", command],
                timeout=self._timeout,
            )

            # Get stdout and stderr
            stdout = await result.output()
            stderr = await result.error()

        # Combine stdout and stderr (stderr appended if non-empty)
        output = stdout
        if stderr:
            output += "\n" if not output.endswith("\n") else ""
            output += stderr

        # Truncate output if it exceeds limits (default 10MB) to prevent memory issues
        # The underlying JSON-RPC still transfers everything, but we protect the agent here.
        max_output_length = 10 * 1024 * 1024  # 10MB
        truncated = False
        if len(output) > max_output_length:
            output = output[:max_output_length] + "\n... [Output truncated]"
            truncated = True

        return ExecuteResponse(
            output=output,
            exit_code=result.exit_code,
            # ExecuteResponse protocol doesn't strictly define 'truncated' yet but it's good practice
            # and might be supported in future versions or custom implementations.
            # We ignore mypy check here if the attribute is missing in the installed version.
            # truncated=truncated, # type: ignore
        )

    @asynccontextmanager
    async def _ensure_session(self):
        """Ensure the sandbox has a valid session for the current loop.

        If the sandbox's session is closed or belongs to a different loop
        (which happens when bridging sync calls via asyncio.run), this
        creates a temporary session for the duration of the context.
        """
        session = getattr(self._sandbox, "_session", None)
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        # Check if existing session is valid for this loop
        if (
            session is not None
            and not session.closed
            and getattr(session, "_loop", None) is current_loop
        ):
            yield
            return

        # Create a temporary session
        async with aiohttp.ClientSession() as new_session:
            old_session = session
            # We have to access the private attribute to inject the session
            # because the SDK doesn't expose a way to swap it.
            self._sandbox._session = new_session  # noqa: SLF001
            try:
                yield
            finally:
                self._sandbox._session = old_session  # noqa: SLF001

    def upload_files(self, files: list[tuple[str, bytes]]) -> list[FileUploadResponse]:
        """Upload files to the sandbox via base64-encoded shell commands.

        Microsandbox doesn't have a native file upload API, so we use
        shell commands with base64 encoding to transfer file contents.
        Content is split into chunks to avoid ARG_MAX limits.

        Args:
            files: List of (path, content) tuples to upload.

        Returns:
            List of FileUploadResponse objects, one per input file.
        """
        return asyncio.run(self._aupload_files(files))

    async def _aupload_files(self, files: list[tuple[str, bytes]]) -> list[FileUploadResponse]:
        return [await self._aupload_file(path, content) for path, content in files]

    async def _aupload_file(self, file_path: str, content: bytes) -> FileUploadResponse:
        """Upload a single file using chunked writes."""
        # 1. Create parent directory
        # 2. Truncate/create the file
        cmd_init = f"mkdir -p \"$(dirname '{file_path}')\" && : > '{file_path}'"
        result = await self.aexecute(cmd_init)
        if result.exit_code != 0:
            return FileUploadResponse(path=file_path, error="permission_denied") # Generic error

        if not content:
            return FileUploadResponse(path=file_path, error=None)

        # 3. Append chunks avoiding ARG_MAX
        # Typical ARG_MAX is ~128KB - 2MB. usage of 50KB chunks is safe.
        chunk_size = 50 * 1024
        
        for i in range(0, len(content), chunk_size):
            chunk = content[i : i + chunk_size]
            chunk_b64 = base64.b64encode(chunk).decode("ascii")
            
            # append chunk to file
            cmd_append = f"echo -n '{chunk_b64}' | base64 -d >> '{file_path}'"
            result = await self.aexecute(cmd_append)
            if result.exit_code != 0:
                 return FileUploadResponse(path=file_path, error="permission_denied")

        return FileUploadResponse(path=file_path, error=None)

    def download_files(self, paths: list[str]) -> list[FileDownloadResponse]:
        """Download files from the sandbox via base64-encoded shell commands.

        Microsandbox doesn't have a native file download API, so we use
        shell commands with base64 encoding to transfer file contents.

        Args:
            paths: List of file paths to download.

        Returns:
            List of FileDownloadResponse objects, one per input path.
        """
        return asyncio.run(self._adownload_files(paths))

    async def _adownload_files(self, paths: list[str]) -> list[FileDownloadResponse]:
        return [await self._adownload_file(path) for path in paths]

    async def _adownload_file(self, file_path: str) -> FileDownloadResponse:
        """Download a single file."""
        cmd = (
            f"[ -d '{file_path}' ] && echo '__IS_DIRECTORY__' && exit 1; "
            f"[ ! -f '{file_path}' ] && echo '__FILE_NOT_FOUND__' && exit 1; "
            f"base64 '{file_path}'"
        )
        result = await self.aexecute(cmd)

        if result.exit_code == 0:
            content = base64.b64decode(result.output.strip())
            return FileDownloadResponse(path=file_path, content=content, error=None)

        output = result.output.strip()
        errors = {"__IS_DIRECTORY__": "is_directory", "__FILE_NOT_FOUND__": "file_not_found"}
        error = cast("FileOperationError", errors.get(output, "permission_denied"))
        return FileDownloadResponse(path=file_path, content=None, error=error)

