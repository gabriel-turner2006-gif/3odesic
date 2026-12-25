"""The graph file the local app is editing, and the other graphs and scripts in its folder.

A graph is saved as ``name.3o.json``, the same file 3odesic.com saves and opens. Opening a
script (``.py``) splits it into cells, as the web app does. The script itself is never written
to: the graph made from it is saved next to it as ``script.3o.json`` (``script-2.3o.json`` if
that is taken), and only once something changes. New graphs and examples work the same way, so
looking around never leaves files behind.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from ..kernel import split_source

GRAPH = ".3o.json"


class FileError(Exception):
    """A file that can't be opened or saved; the message is shown to the user."""


def is_graph(name: str) -> bool:
    return name.endswith(GRAPH) or name.endswith(".json")


def stem_of(name: str) -> str:
    for suffix in (GRAPH, ".json", ".py"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def clean_stem(text: str) -> str:
    """A file name from a title or example name ("Neural network" -> "neural-network")."""
    s = re.sub(r"[^\w\- ]+", "", text.strip())
    s = re.sub(r"\s+", "-", s).strip("-.").lower()
    return s or "graph"


def check_doc(doc: Any) -> None:
    if not isinstance(doc, dict) or doc.get("format") != "3odesic" or not isinstance(doc.get("cells"), list):
        raise FileError("not a 3odesic graph")


class Workspace:
    """One folder, and the graph in it that the page is editing."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder.resolve()
        self.current: Path = self.unique("untitled")
        #: the cells and title of a script opened as a graph, until the graph is first saved
        self.imported: dict[str, Any] | None = None

    # -- choosing files ---------------------------------------------------------------------

    def unique(self, stem: str) -> Path:
        """``stem.3o.json``, or ``stem-2.3o.json`` and so on if that file exists."""
        stem = clean_stem(stem)
        path = self.folder / f"{stem}{GRAPH}"
        n = 2
        while path.exists():
            path = self.folder / f"{stem}-{n}{GRAPH}"
            n += 1
        return path

    def resolve(self, name: str) -> Path:
        """A file in this folder, by name. Anything else (other folders, hidden files) is refused."""
        if not name or name != os.path.basename(name) or "\\" in name or name.startswith("."):
            raise FileError(f"{name!r} is not a file in {self.folder}")
        return self.folder / name

    def start(self, path: Path | None) -> None:
        """Begin with a graph (existing or new), a script to import, or a new untitled graph."""
        if path is None:
            self.current, self.imported = self.unique("untitled"), None
        elif path.suffix == ".py":
            self.import_script(path)
        elif is_graph(path.name):
            self.current, self.imported = path.resolve(), None
            if path.exists():
                self.read(path)  # fail now, in the terminal, if it isn't a graph
        else:
            raise FileError(f"{path.name}: threo opens .3o.json graphs and .py scripts")

    def import_script(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as e:
            raise FileError(f"can't read {path.name}: {e.strerror}") from e
        stem = stem_of(path.name)
        self.current = self.unique(stem)
        self.imported = {"cells": split_source(text), "title": stem, "source": path.name}

    # -- the page's requests ------------------------------------------------------------------

    def read(self, path: Path) -> dict:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except OSError as e:
            raise FileError(f"can't read {path.name}: {e.strerror}") from e
        except ValueError as e:
            raise FileError(f"{path.name} is not valid JSON ({e})") from e
        try:
            check_doc(doc)
        except FileError as e:
            raise FileError(f"{path.name} is {e}") from None
        return doc

    def info(self) -> dict:
        """What the page needs to show the current graph."""
        out: dict[str, Any] = {
            "name": self.current.name,
            "folder": str(self.folder),
            "exists": self.current.exists(),
            "title": stem_of(self.current.name),
            "doc": None,
            "cells": None,
            "source": None,
        }
        if self.imported is not None:
            out.update(self.imported)
        elif out["exists"]:
            out["doc"] = self.read(self.current)
        return out

    def save(self, body: bytes) -> dict:
        try:
            doc = json.loads(body)
        except ValueError as e:
            raise FileError(f"not valid JSON ({e})") from e
        check_doc(doc)
        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".threo-", suffix=".tmp", dir=self.folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, self.current)
        except OSError as e:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise FileError(f"can't save {self.current.name}: {e.strerror}") from e
        self.imported = None
        return {"name": self.current.name, "exists": True}

    def files(self) -> list[dict]:
        out = []
        for p in sorted(self.folder.iterdir(), key=lambda p: p.name.lower()):
            if p.name.startswith(".") or not p.is_file():
                continue
            if p.name.endswith(GRAPH) or p.suffix == ".py":
                out.append({"name": p.name, "kind": "script" if p.suffix == ".py" else "graph",
                            "current": p == self.current})
        return out

    def open(self, name: str) -> dict:
        path = self.resolve(name)
        if not path.is_file():
            raise FileError(f"{name} doesn't exist")
        if path.suffix == ".py":
            self.import_script(path)
        elif is_graph(name):
            self.read(path)
            self.current, self.imported = path, None
        else:
            raise FileError(f"{name}: threo opens .3o.json graphs and .py scripts")
        return self.info()

    def new(self, stem: str) -> dict:
        """A new graph file (not written until the page first saves it)."""
        self.current, self.imported = self.unique(stem or "untitled"), None
        return self.info()
