"""AWKH Personal Edition: launch in a trusted MCP client over stdio."""
from __future__ import annotations

import argparse
from mcp.server.fastmcp import FastMCP
from .runtime import LocalRuntime, receipt


def build_server(root: str, task_file: str | None = None) -> FastMCP:
    local = LocalRuntime(root)
    server = FastMCP("AWKH MCP Personal")

    @server.tool()
    def system_info() -> dict:
        """Inspect local OS, architecture, logical CPU count and available memory."""
        return receipt("system.identity.get", local.info)

    @server.tool()
    def disk_usage() -> dict:
        """Inspect disk capacity for the configured local workspace."""
        return receipt("filesystem.disk_usage", local.disk)

    @server.tool()
    def filesystem_stat(relative_path: str) -> dict:
        """Inspect a relative path in the explicitly configured workspace, without reading contents."""
        return receipt("filesystem.stat", lambda: local.file_stat(relative_path))

    @server.tool()
    def filesystem_list(relative_path: str = ".", limit: int = 100) -> dict:
        """List at most 500 ordinary visible entries in a workspace directory."""
        return receipt("filesystem.list", lambda: local.file_list(relative_path, limit))

    @server.tool()
    def filesystem_hash(relative_path: str, max_bytes: int = 67108864) -> dict:
        """SHA-256 a regular file inside the workspace (64 MiB max)."""
        return receipt("filesystem.hash.sha256", lambda: local.file_hash(relative_path, max_bytes))

    @server.tool()
    def process_list(limit: int = 30) -> dict:
        """List up to 100 local processes by RSS; no command lines, environments or user names."""
        return receipt("process.list", lambda: local.processes(limit))

    if task_file:
        from .tasks import TaskCatalog
        catalog = TaskCatalog(task_file, local.root)

        @server.tool()
        def local_tasks() -> dict:
            """List fixed tasks explicitly configured by the local device owner."""
            return receipt("task.list", catalog.names)

        @server.tool()
        def run_local_task(name: str) -> dict:
            """Run exactly one owner-defined task by name; no arbitrary arguments or shell."""
            result = receipt("task.run", lambda: catalog.run(name))
            if result["result"] and result["result"]["outcome"] == "failed":
                result["status"] = "failed"
                result["error"] = {"kind": "TaskFailed", "message": "Task did not complete successfully; inspect exit_code and timed_out."}
            return result

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="AWKH local personal MCP (stdio only, read-only by default)")
    parser.add_argument("--root", required=True, help="dedicated local workspace directory")
    parser.add_argument("--tasks", help="optional owner-authored JSON file of fixed argv tasks")
    args = parser.parse_args()
    build_server(args.root, args.tasks).run(transport="stdio")


if __name__ == "__main__":
    main()
