"""Microsandbox provider for DeepAgents.

This module provides MicrosandboxProvider, a sandbox provider that manages
the lifecycle of Microsandbox containers.
"""

from __future__ import annotations
import asyncio
import os
import uuid
from typing import Any

import aiohttp
from deepagents.backends.sandbox import SandboxInfo, SandboxListResponse, SandboxProvider
from microsandbox import PythonSandbox

from deepagents_microsandbox.backend import MicrosandboxBackend


class MicrosandboxProvider(SandboxProvider[dict[str, Any]]):
    """Microsandbox provider for managing sandbox lifecycle.

    This provider creates, connects to, and deletes Microsandbox containers.
    It integrates with the DeepAgents framework via the SandboxProvider interface.

    The provider manages aiohttp.ClientSession instances manually rather than
    using the async context manager pattern, since DeepAgents expects persistent
    sandbox instances.

    Sandbox IDs are in the format "namespace/name".

    Example:
        ```python
        from deepagents_microsandbox import MicrosandboxProvider

        provider = MicrosandboxProvider(server_url="http://localhost:5555", namespace="my-project")

        # Create a new sandbox
        sandbox = provider.get_or_create(
            sandbox_id=None,
            image="microsandbox/python",
            memory=1024,
        )

        # Execute commands
        result = sandbox.execute("python --version")

        # Clean up
        provider.delete(sandbox_id=sandbox.id)
        ```
    """

    def __init__(
        self,
        server_url: str | None = None,
        api_key: str | None = None,
        namespace: str = "default",
    ) -> None:
        """Initialize the Microsandbox provider.

        Args:
            server_url: Microsandbox server URL. Defaults to MSB_SERVER_URL
                environment variable or "http://127.0.0.1:5555".
            api_key: API key for authentication. Defaults to MSB_API_KEY
                environment variable.
            namespace: Namespace for organizing sandboxes. Default: "default".
        """
        self._server_url = server_url or os.environ.get("MSB_SERVER_URL", "http://127.0.0.1:5555")
        self._api_key = api_key or os.environ.get("MSB_API_KEY")
        self._namespace = namespace

        # Track active sandboxes and their sessions for cleanup
        self._active_sandboxes: dict[str, tuple[PythonSandbox, aiohttp.ClientSession]] = {}

        # Shared session for API calls (alist)
        self._shared_session: aiohttp.ClientSession | None = None

    async def close(self) -> None:
        """Close the provider and release resources."""
        if self._shared_session:
            await self._shared_session.close()
            self._shared_session = None

        # Note: We don't automatically close active sandboxes here as they might be
        # intended to persist. Use delete() for that.

    def list(
        self,
        *,
        cursor: str | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> SandboxListResponse[dict[str, Any]]:
        """Async list of sandboxes via the sandbox.metrics.get JSON-RPC endpoint.

        Args:
            cursor: Ignored (the API does not support pagination).
            **kwargs: Optional provider-specific filters:
                namespace: Namespace to query. Defaults to ``"*"`` (all).

        Returns:
            SandboxListResponse with sandbox info items and cursor=None.
        """
        return asyncio.run(self.alist(cursor=cursor, **kwargs))

    async def alist(
        self,
        *,
        cursor: str | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> SandboxListResponse[dict[str, Any]]:
        """Async list of sandboxes via the sandbox.metrics.get JSON-RPC endpoint.

        Args:
            cursor: Ignored (the API does not support pagination).
            **kwargs: Optional provider-specific filters:
                namespace: Namespace to query. Defaults to ``"*"`` (all).

        Returns:
            SandboxListResponse with sandbox info items and cursor=None.
        """
        namespace = kwargs.get("namespace", "*")

        payload = {
            "jsonrpc": "2.0",
            "method": "sandbox.metrics.get",
            "params": {"namespace": namespace},
            "id": str(uuid.uuid4()),
        }

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        current_loop = asyncio.get_running_loop()
        if (
            self._shared_session is None
            or self._shared_session.closed
            or getattr(self._shared_session, "_loop", None) is not current_loop
        ):
            self._shared_session = aiohttp.ClientSession()

        async with self._shared_session.post(
            f"{self._server_url}/api/v1/rpc",
            json=payload,
            headers=headers,
        ) as resp:
            resp.raise_for_status()
            data = await resp.json()

        result = data.get("result", {})
        sandboxes = result.get("sandboxes", [])

        items: list[SandboxInfo[dict[str, Any]]] = []
        for entry in sandboxes:
            ns = entry.get("namespace", self._namespace)
            name = entry.get("name", "")
            metadata = {k: v for k, v in entry.items() if k not in ("namespace", "name")}
            items.append(
                SandboxInfo(
                    sandbox_id=f"{ns}/{name}",
                    metadata=metadata,  # type: ignore[arg-type]
                )
            )

        return SandboxListResponse(items=items, cursor=None)

    def get_or_create(
        self,
        *,
        sandbox_id: str | None = None,
        timeout: int = 180,
        image: str | None = None,
        memory: int = 512,
        cpus: float = 1.0,
        **kwargs: Any,  # noqa: ANN401, ARG002
    ) -> MicrosandboxBackend:
        """Get an existing sandbox or create a new one.

        Args:
            sandbox_id: Unique identifier of an existing sandbox to retrieve.
                Format: "namespace/name" or just "name" (uses default namespace).
                If None, creates a new sandbox with an auto-generated name.
            timeout: Sandbox startup timeout in seconds. Default: 180.
            image: Docker image to use. Default: Microsandbox Python image.
            memory: Memory limit in MB. Default: 512.
            cpus: CPU limit. Default: 1.0.
            **kwargs: Additional arguments (ignored).

        Returns:
            MicrosandboxBackend instance connected to the sandbox.

        Raises:
            RuntimeError: If connection to an existing sandbox fails.
        """
        return asyncio.run(
            self.aget_or_create(
                sandbox_id=sandbox_id,
                timeout=timeout,
                image=image,
                memory=memory,
                cpus=cpus,
            )
        )

    async def aget_or_create(
        self,
        *,
        sandbox_id: str | None = None,
        timeout: int = 180,
        image: str | None = None,
        memory: int = 512,
        cpus: float = 1.0,
        **kwargs: Any,  # noqa: ANN401, ARG002
    ) -> MicrosandboxBackend:
        """Async version of get_or_create.

        Args:
            sandbox_id: Unique identifier of an existing sandbox to retrieve.
            timeout: Sandbox startup timeout in seconds. Default: 180.
            image: Docker image to use. Default: Microsandbox Python image.
            memory: Memory limit in MB. Default: 512.
            cpus: CPU limit. Default: 1.0.
            **kwargs: Additional arguments (ignored).

        Returns:
            MicrosandboxBackend instance connected to the sandbox.
        """
        # Parse sandbox_id to extract namespace and name
        if sandbox_id is not None:
            if "/" in sandbox_id:
                namespace, name = sandbox_id.split("/", 1)
            else:
                namespace = self._namespace
                name = sandbox_id
        else:
            namespace = self._namespace
            name = None  # Auto-generate

        # Check if we already have this sandbox active
        full_id = f"{namespace}/{name}" if name else None
        if full_id and full_id in self._active_sandboxes:
            sandbox, _ = self._active_sandboxes[full_id]
            return MicrosandboxBackend(sandbox, full_id)

        # Create aiohttp session manually (not using context manager)
        session = aiohttp.ClientSession()

        try:
            # Create PythonSandbox instance
            sandbox = PythonSandbox(
                server_url=self._server_url,
                namespace=namespace,
                name=name,
                api_key=self._api_key,
            )

            # Inject our session
            sandbox._session = session  # noqa: SLF001

            # Start the sandbox
            start_kwargs: dict[str, Any] = {
                "timeout": float(timeout),
                "memory": memory,
                "cpus": cpus,
            }
            if image is not None:
                start_kwargs["image"] = image

            await sandbox.start(**start_kwargs)

            # Get the actual sandbox ID (name may have been auto-generated)
            actual_name = sandbox._name  # noqa: SLF001
            full_sandbox_id = f"{namespace}/{actual_name}"

            # Track the sandbox
            self._active_sandboxes[full_sandbox_id] = (sandbox, session)

            return MicrosandboxBackend(sandbox, full_sandbox_id)

        except Exception:
            # Clean up session on failure
            await session.close()
            raise

    def delete(
        self,
        *,
        sandbox_id: str,
        **kwargs: Any,  # noqa: ANN401, ARG002
    ) -> None:
        """Delete a sandbox instance.

        This method is idempotent - calling delete on a non-existent or
        already-deleted sandbox will succeed without raising an error.

        Args:
            sandbox_id: Unique identifier of the sandbox to delete.
                Format: "namespace/name".
            **kwargs: Additional arguments (ignored).
        """
        asyncio.run(self.adelete(sandbox_id=sandbox_id))

    async def adelete(
        self,
        *,
        sandbox_id: str,
        **kwargs: Any,  # noqa: ANN401, ARG002
    ) -> None:
        """Async version of delete.

        Args:
            sandbox_id: Unique identifier of the sandbox to delete.
            **kwargs: Additional arguments (ignored).
        """
        # Normalize sandbox_id
        if "/" not in sandbox_id:
            sandbox_id = f"{self._namespace}/{sandbox_id}"

        # Check if we have this sandbox tracked
        if sandbox_id not in self._active_sandboxes:
            # Sandbox not tracked - either never created or already deleted
            # Idempotent: don't raise an error
            return

        sandbox, session = self._active_sandboxes.pop(sandbox_id)

        current_loop = asyncio.get_running_loop()
        
        try:
            # If session is invalid for current loop, use a temporary one for stopping
            if (
                session.closed 
                or getattr(session, "_loop", None) is not current_loop
            ):
                async with aiohttp.ClientSession() as temp_session:
                    # We need to temporarily set the session on the sandbox to stop it
                    original_session = getattr(sandbox, "_session", None)
                    sandbox._session = temp_session
                    try:
                        await sandbox.stop()
                    finally:
                        sandbox._session = original_session
            else:
                # Session is valid, just stop
                await sandbox.stop()

        except Exception:  # noqa: BLE001, S110, S112
            # Ignore errors during stop (sandbox might already be stopped)
            pass
        finally:
            # Only close the session if it belongs to the current loop
            if (
                not session.closed 
                and getattr(session, "_loop", None) is current_loop
            ):
                await session.close()
