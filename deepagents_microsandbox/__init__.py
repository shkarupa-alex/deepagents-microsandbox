"""Microsandbox integration for DeepAgents.

This package provides:
- MicrosandboxBackend: Sandbox backend for executing commands in Microsandbox containers
- MicrosandboxProvider: Provider for managing Microsandbox lifecycle

Example usage:
    ```python
    from deepagents_microsandbox import MicrosandboxBackend, MicrosandboxProvider

    provider = MicrosandboxProvider(server_url="http://localhost:5555")
    sandbox = provider.get_or_create(sandbox_id=None)
    result = sandbox.execute("echo 'Hello'")
    provider.delete(sandbox_id=sandbox.id)
    ```
"""

from deepagents_microsandbox.backend import MicrosandboxBackend
from deepagents_microsandbox.provider import MicrosandboxProvider

__all__ = ["MicrosandboxBackend", "MicrosandboxProvider"]
