"""``threo``: open 3odesic in the browser, with cells running on this computer's Python.

    threo                  a new graph in this folder
    threo graph.3o.json    open a graph (or start one with that name)
    threo script.py        open a script as cells (saved as script.3o.json)
    threo some/folder      a new graph in that folder
"""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from pathlib import Path

from .. import __version__
from .files import FileError, Workspace
from .server import LocalServer
from .session import Host


def app_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "_app"


def make_workspace(target: str | None) -> Workspace:
    """The folder and file to start with, from the command line's argument."""
    if target is None:
        ws = Workspace(Path.cwd())
        ws.start(None)
        return ws
    path = Path(target).expanduser()
    if path.is_dir():
        ws = Workspace(path)
        ws.start(None)
        return ws
    if not path.parent.is_dir():
        raise FileError(f"no folder {path.parent}")
    if path.suffix == ".py" and not path.is_file():
        raise FileError(f"{target} doesn't exist")
    if path.suffix != ".py" and not path.name.endswith(".json"):
        raise FileError(f"{path.name}: threo opens .3o.json graphs and .py scripts (or a folder)")
    ws = Workspace(path.parent)
    ws.start(path)
    return ws


def describe(ws: Workspace) -> str:
    name = ws.current.name
    if ws.imported is not None:
        return f"Opened {ws.imported['source']} as a graph; changes are saved to {name}."
    if ws.current.exists():
        return f"Editing {name}."
    return f"New graph: it's saved as {name} once you change it."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="threo",
        description="Open 3odesic in your browser, with cells running on this computer's Python.",
    )
    parser.add_argument(
        "file", nargs="?", help="a .3o.json graph (started if it doesn't exist), a .py script, or a folder"
    )
    parser.add_argument("--port", type=int, default=0, help="port to listen on (default: any free port)")
    parser.add_argument("--no-browser", action="store_true", help="print the address but don't open a browser")
    parser.add_argument("--version", action="version", version=f"threo {__version__}")
    args = parser.parse_args(argv)

    try:
        ws = make_workspace(args.file)
    except FileError as e:
        print(f"threo: {e}", file=sys.stderr)
        return 2
    app = app_dir()
    if not (app / "index.html").is_file():
        print("threo: the 3odesic app isn't built in this copy of threo (run `pnpm build:local` in the "
              "3odesic repository); copies installed from PyPI include it", file=sys.stderr)
        return 1

    # graphs in the app are shown by the app, not opened as files when Python exits
    os.environ["THREO_AUTOSHOW"] = "0"
    host = Host()
    try:
        server = LocalServer(host, ws, app, port=args.port)
    except OSError as e:
        print(f"threo: can't listen on port {args.port}: {e.strerror}", file=sys.stderr)
        return 1
    server.start()
    print(f"3odesic is running on Python {sys.version.split()[0]} ({sys.executable}):", flush=True)
    print(f"\n    {server.url}\n", flush=True)
    print(f"{describe(ws)} Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(server.url)
    try:
        host.run()
    finally:
        server.stop()
    print("Stopped.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
