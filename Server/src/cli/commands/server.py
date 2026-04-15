"""Server CLI commands for starting the MCP server and creating sessions."""

import asyncio
import json
import os
import shutil
import subprocess
import sys

import click

from cli.utils.config import get_config
from cli.utils.output import print_error, print_success, print_info


@click.group()
def server():
    """MCP server management - start server, create sessions."""
    pass


def _find_server_executable() -> list[str]:
    """Find the mcp-for-unity executable or fall back to python -m main."""
    exe = shutil.which("mcp-for-unity")
    if exe:
        return [exe]
    # Fall back: run python -m main from the Server/src directory
    src_dir = os.path.join(os.path.dirname(__file__), "..", "..")
    return [sys.executable, "-m", "main", "--cwd-hint", os.path.abspath(src_dir)]


@server.command("start")
@click.option(
    "--http-host",
    default=None,
    envvar="UNITY_MCP_HTTP_HOST",
    help="HTTP server host (default: 127.0.0.1).",
)
@click.option(
    "--http-port",
    default=None,
    type=int,
    envvar="UNITY_MCP_HTTP_PORT",
    help="HTTP server port (default: 8080).",
)
@click.option(
    "--default-instance",
    default=None,
    help="Default Unity instance to target (project name, hash, or Name@hash).",
)
@click.option(
    "--project-scoped-tools",
    is_flag=True,
    help="Keep custom tools scoped to the active Unity project.",
)
@click.option(
    "--foreground/--background",
    default=True,
    help="Run in foreground (default) or background.",
)
def start(
    http_host: str | None,
    http_port: int | None,
    default_instance: str | None,
    project_scoped_tools: bool,
    foreground: bool,
):
    """Start the MCP HTTP server.

    Launches the MCP for Unity server in HTTP transport mode. Unity will
    connect automatically via WebSocket at ws://<host>:<port>/hub/plugin
    (configure the URL in Unity's MCP for Unity settings).

    AI assistants and CLI sessions connect via the MCP endpoint at
    http://<host>:<port>/mcp.

    \\b
    Examples:
        unity-mcp server start
        unity-mcp server start --http-port 9000
        unity-mcp server start --background
        unity-mcp server start --default-instance "MyProject@abc123"
    """
    import main as server_module

    host = http_host or "127.0.0.1"
    port = http_port or 8080

    # Configure environment so that server_module.main() picks up our settings
    os.environ["UNITY_MCP_TRANSPORT"] = "http"
    os.environ["UNITY_MCP_HTTP_HOST"] = host
    os.environ["UNITY_MCP_HTTP_PORT"] = str(port)
    if default_instance:
        os.environ["UNITY_MCP_DEFAULT_INSTANCE"] = default_instance
    if project_scoped_tools:
        os.environ["UNITY_MCP_PROJECT_SCOPED_TOOLS"] = "true"

    if foreground:
        print_info(f"Starting MCP server on {host}:{port} ...")
        print_info(f"  Unity WebSocket: ws://{host}:{port}/hub/plugin")
        print_info(f"  MCP endpoint:    http://{host}:{port}/mcp")
        print_info("Press Ctrl+C to stop.\n")
        try:
            # Inject args that server_module.main() will parse
            sys.argv = [
                "mcp-for-unity",
                "--transport", "http",
                "--http-host", host,
                "--http-port", str(port),
            ]
            if default_instance:
                sys.argv.extend(["--default-instance", default_instance])
            if project_scoped_tools:
                sys.argv.append("--project-scoped-tools")
            server_module.main()
        except KeyboardInterrupt:
            click.echo()
            print_info("Server stopped.")
    else:
        # Background mode: spawn a separate process
        cmd = _find_server_executable()
        cmd.extend(["--transport", "http", "--http-host", host, "--http-port", str(port)])
        if default_instance:
            cmd.extend(["--default-instance", default_instance])
        if project_scoped_tools:
            cmd.append("--project-scoped-tools")

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        print_success(
            f"MCP server started in background (PID {process.pid}) "
            f"on {host}:{port}"
        )
        print_info(f"  Unity WebSocket: ws://{host}:{port}/hub/plugin")
        print_info(f"  MCP endpoint:    http://{host}:{port}/mcp")


@server.command("setup")
@click.option(
    "--unity-path",
    default=None,
    envvar="UNITY_EDITOR_PATH",
    help="Path to Unity Editor executable.",
)
@click.option(
    "--project-path",
    default=None,
    envvar="UNITY_PROJECT_PATH",
    help="Path to Unity project folder.",
)
@click.option(
    "--http-url",
    default=None,
    help="HTTP base URL to configure in Unity (default: http://127.0.0.1:8080).",
)
@click.option(
    "--no-auto-start",
    is_flag=True,
    help="Don't enable auto-start on editor load.",
)
@click.option(
    "--batch/--no-batch",
    default=True,
    help="Run Unity in batch mode (default) or interactive mode.",
)
def setup(
    unity_path: str | None,
    project_path: str | None,
    http_url: str | None,
    no_auto_start: bool,
    batch: bool,
):
    """Configure a Unity project for MCP HTTP transport.

    Calls Unity's -executeMethod to configure the MCP plugin settings
    (HTTP transport, auto-start, URL). This is the initial setup step
    before using 'server start' and 'server session'.

    In batch mode (default), Unity opens headless, applies settings, and
    exits. In interactive mode, Unity opens normally and also starts the
    server and connects.

    \\b
    Examples:
        unity-mcp server setup --project-path /path/to/project
        unity-mcp server setup --unity-path /path/to/Unity --project-path /path/to/project
        unity-mcp server setup --project-path /path/to/project --http-url http://127.0.0.1:9000
        unity-mcp server setup --project-path /path/to/project --no-batch
    """
    if not project_path:
        print_error("--project-path is required. Specify the path to your Unity project.")
        sys.exit(1)

    if not os.path.isdir(project_path):
        print_error(f"Project path does not exist: {project_path}")
        sys.exit(1)

    unity_exe = unity_path or _find_unity_executable()
    if not unity_exe:
        print_error(
            "Could not find Unity Editor. Specify --unity-path or set UNITY_EDITOR_PATH.\n"
            "  Common locations:\n"
            "    macOS:   /Applications/Unity/Hub/Editor/<version>/Unity.app/Contents/MacOS/Unity\n"
            "    Windows: C:\\Program Files\\Unity\\Hub\\Editor\\<version>\\Editor\\Unity.exe\n"
            "    Linux:   ~/Unity/Hub/Editor/<version>/Editor/Unity"
        )
        sys.exit(1)

    cmd = [unity_exe, "-projectPath", project_path]

    if batch:
        cmd.append("-batchmode")
        cmd.append("-nographics")
        cmd.append("-quit")

    cmd.extend([
        "-executeMethod",
        "MCPForUnity.Editor.Setup.QuickSetupCommand.ExecuteFromCommandLine",
    ])

    if http_url:
        cmd.extend(["-mcpHttpUrl", http_url])
    if no_auto_start:
        cmd.append("-mcpNoAutoStart")

    mode = "batch" if batch else "interactive"
    print_info(f"Running Unity quick setup ({mode} mode)...")
    print_info(f"  Project: {project_path}")
    print_info(f"  Unity:   {unity_exe}")
    if http_url:
        print_info(f"  URL:     {http_url}")

    try:
        if batch:
            result = subprocess.run(cmd, check=False)
            if result.returncode == 0:
                print_success("Unity MCP setup complete.")
                print_info("Settings configured. Run 'unity-mcp server start' to launch the server.")
            else:
                print_error(f"Unity exited with code {result.returncode}. Check Unity logs.")
                sys.exit(result.returncode)
        else:
            subprocess.Popen(cmd)
            print_success("Unity launched. Quick Setup will run when the editor loads.")
    except FileNotFoundError:
        print_error(f"Unity executable not found: {unity_exe}")
        sys.exit(1)


def _find_unity_executable() -> str | None:
    """Try to find Unity Editor on common paths."""
    candidates = []

    if sys.platform == "darwin":
        import glob
        candidates.extend(glob.glob("/Applications/Unity/Hub/Editor/*/Unity.app/Contents/MacOS/Unity"))
    elif sys.platform == "win32":
        import glob
        candidates.extend(glob.glob(r"C:\Program Files\Unity\Hub\Editor\*\Editor\Unity.exe"))
    else:
        import glob
        home = os.path.expanduser("~")
        candidates.extend(glob.glob(f"{home}/Unity/Hub/Editor/*/Editor/Unity"))

    # Sort by version (descending) to prefer newest
    candidates.sort(reverse=True)

    # Also check PATH
    path_unity = shutil.which("Unity") or shutil.which("unity")
    if path_unity:
        candidates.insert(0, path_unity)

    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate

    return None


@server.command("session")
@click.option(
    "--server-url",
    default=None,
    help="MCP server URL (default: http://<host>:<port>/mcp).",
)
def session(server_url: str | None):
    """Create an interactive MCP session.

    Connects to a running MCP HTTP server, initializes a new session,
    and opens an interactive REPL where you can call tools, read
    resources, and list capabilities.

    \\b
    Examples:
        unity-mcp server session
        unity-mcp server session --server-url http://localhost:9000/mcp
        unity-mcp -p 9000 server session
    """
    config = get_config()
    url = server_url or f"http://{config.host}:{config.port}/mcp"

    asyncio.run(_interactive_session(url))


async def _interactive_session(url: str) -> None:
    """Run an interactive MCP client session."""
    from fastmcp import Client

    print_info(f"Connecting to {url} ...")

    client = Client(url)

    try:
        async with client:
            print_success("Session established.")

            tools = await client.list_tools()
            resources = await client.list_resources()
            print_info(f"{len(tools)} tools, {len(resources)} resources available.")

            click.echo(
                "\nType a command. Available commands:\n"
                "  tools                    - List all tools\n"
                "  resources                - List all resources\n"
                "  call <tool> [json_args]  - Call a tool\n"
                "  read <resource_uri>      - Read a resource\n"
                "  help                     - Show this help\n"
                "  exit / quit              - End session\n"
            )

            while True:
                try:
                    line = click.prompt("mcp", prompt_suffix="> ").strip()
                except (EOFError, KeyboardInterrupt):
                    click.echo()
                    break

                if not line:
                    continue

                parts = line.split(None, 1)
                cmd = parts[0].lower()
                rest = parts[1] if len(parts) > 1 else ""

                if cmd in ("exit", "quit"):
                    break
                elif cmd == "help":
                    click.echo(
                        "  tools                    - List all tools\n"
                        "  resources                - List all resources\n"
                        "  call <tool> [json_args]  - Call a tool\n"
                        "  read <resource_uri>      - Read a resource\n"
                        "  exit / quit              - End session"
                    )
                elif cmd == "tools":
                    tools = await client.list_tools()
                    for t in tools:
                        desc = (t.description or "")[:60]
                        click.echo(f"  {t.name:40s} {desc}")
                elif cmd == "resources":
                    resources = await client.list_resources()
                    for r in resources:
                        desc = (r.description or "")[:60]
                        click.echo(f"  {r.uri}  {desc}")
                elif cmd == "call":
                    await _handle_call(client, rest)
                elif cmd == "read":
                    await _handle_read(client, rest)
                else:
                    print_error(f"Unknown command: {cmd}. Type 'help' for usage.")

    except Exception as e:
        print_error(f"Failed to connect: {e}")
        sys.exit(1)

    print_info("Session closed.")


async def _handle_call(client, rest: str) -> None:
    """Handle a 'call <tool> [json_args]' command."""
    parts = rest.split(None, 1)
    if not parts:
        print_error("Usage: call <tool_name> [json_args]")
        return

    tool_name = parts[0]
    args = {}
    if len(parts) > 1:
        try:
            args = json.loads(parts[1])
        except json.JSONDecodeError as e:
            print_error(f"Invalid JSON arguments: {e}")
            return

    try:
        result = await client.call_tool(tool_name, args)
        for item in result:
            if hasattr(item, "text"):
                try:
                    data = json.loads(item.text)
                    click.echo(json.dumps(data, indent=2, ensure_ascii=False))
                except (json.JSONDecodeError, ValueError):
                    click.echo(item.text)
            else:
                click.echo(str(item))
    except Exception as e:
        print_error(f"Tool call failed: {e}")


async def _handle_read(client, rest: str) -> None:
    """Handle a 'read <resource_uri>' command."""
    uri = rest.strip()
    if not uri:
        print_error("Usage: read <resource_uri>")
        return

    try:
        result = await client.read_resource(uri)
        if isinstance(result, str):
            try:
                data = json.loads(result)
                click.echo(json.dumps(data, indent=2, ensure_ascii=False))
            except (json.JSONDecodeError, ValueError):
                click.echo(result)
        elif isinstance(result, list):
            for item in result:
                click.echo(str(item))
        else:
            click.echo(str(result))
    except Exception as e:
        print_error(f"Resource read failed: {e}")
