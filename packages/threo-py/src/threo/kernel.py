"""The reactive cell kernel behind 3odesic.

Cells are ordinary Python. The kernel works out which names each cell defines and uses, and when
a cell changes it re-runs exactly that cell and the cells that (transitively) depend on it, in
dependency order (ties broken by position), like Desmos. On top of that:

* **Mutation reactivity.** When a threo observable (a ``Point``, ``PointArray``, ``state``,
  ``slider``…) changes outside a cell run (because it was dragged, or a loop, button or handler
  changed it) the cells that depend on the name holding it re-run. Its defining cell does not, so
  the change sticks. Rebinding a global from a callback (``global t; t += dt``) counts too.
* **Async cells.** Top-level ``await`` works; such cells run in the background, redrawing at
  each ``await threo.frame()``, and their dependents run when they finish.
* **Stable randomness.** Each cell's random draws are seeded from (seed, cell, call number).

The kernel is transport-agnostic: it reports through ``emit(json_text, buffers)``. The 3odesic
web app drives it inside Pyodide; a future local live server can drive it the same way.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import builtins
import copy
import heapq
import importlib
import importlib.util
import inspect
import io
import json
import linecache
import math
import os
import re
import symtable
import sys
import time
import traceback
import weakref
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import _runtime
from .functions import Fn, is_plain_function
from ._display import format_value
from ._encode import encode_with_buffers
from ._runtime import RT, CellContext, Runtime, current, reset_context, set_context
from .controls import Slider, Widget

OUT = "_3o_out_"
BLOCKING = {"error", "waiting", "timeout", "interrupted", "syntax"}
# Files a graph can keep (in the browser): plain names, nothing hidden, up to 25 MB each.
MAX_FILE_BYTES = 25 * 1024 * 1024
_FILE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ .()+-]{0,119}")


def file_name_ok(name: Any) -> bool:
    """A name a graph's file can have: no folders, nothing hidden."""
    return isinstance(name, str) and bool(_FILE_NAME.fullmatch(name)) and name not in (".", "..")


LIMITED_ORIGINS = {"typing", "drag", "widget", "slider", "load", "viewport", "ink", "key"}
_MISSING = object()


def _prelude() -> dict[str, Any]:
    import threo

    return {"threo": threo, "np": np, "math": math}


# --------------------------------------------------------------------------------------------
# static analysis


class _TopLevelDefs(ast.NodeVisitor):
    """Names a cell binds at module level (not inside functions, classes, lambdas or
    comprehensions, except walrus targets which bind to the module)."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.comp_targets: set[str] = set()
        #: names bound only as top-level ``for`` targets: scratch, not something the cell exports
        self.loop_names: set[str] = set()

    def _bind(self, target: ast.AST) -> None:
        for n in ast.walk(target):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                self.names.add(n.id)
            elif isinstance(n, (ast.Subscript, ast.Attribute)):
                # P[0] = … and P.x = … mutate, they don't define
                pass

    def _store_names(self, target: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self.names.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._store_names(elt)
        elif isinstance(target, ast.Starred):
            self._store_names(target.value)

    def visit_Assign(self, node: ast.Assign) -> None:
        for t in node.targets:
            self._store_names(t)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._store_names(node.target)
        if node.value is not None:
            self.visit(node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._store_names(node.target)
        self.visit(node.value)

    def visit_For(self, node: ast.For) -> None:
        names, self.names = self.names, set()
        self._store_names(node.target)
        self.loop_names |= self.names
        self.names = names
        self.generic_visit(node)

    visit_AsyncFor = visit_For  # type: ignore[assignment]

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            if item.optional_vars is not None:
                self._store_names(item.optional_vars)
        self.generic_visit(node)

    visit_AsyncWith = visit_With  # type: ignore[assignment]

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            self.names.add(a.asname or a.name.split(".")[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for a in node.names:
            if a.name != "*":
                self.names.add(a.asname or a.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.names.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.names.add(node.name)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        pass

    def _comp(self, node) -> None:
        for gen in node.generators:
            for n in ast.walk(gen.target):
                if isinstance(n, ast.Name):
                    self.comp_targets.add(n.id)
        for n in ast.walk(node):
            if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name):
                self.names.add(n.target.id)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comp  # type: ignore[assignment]

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        if isinstance(node.target, ast.Name):
            self.names.add(node.target.id)
        self.visit(node.value)

    def visit_MatchAs(self, node) -> None:  # pragma: no cover - 3.10+ syntax
        if node.name:
            self.names.add(node.name)
        self.generic_visit(node)

    def visit_MatchStar(self, node) -> None:  # pragma: no cover
        if node.name:
            self.names.add(node.name)

    def visit_MatchMapping(self, node) -> None:  # pragma: no cover
        if node.rest:
            self.names.add(node.rest)
        self.generic_visit(node)

    def visit_TypeAlias(self, node) -> None:  # pragma: no cover - 3.12+
        if isinstance(node.name, ast.Name):
            self.names.add(node.name.id)


@dataclass
class Analysis:
    tree: ast.Module
    defs: set[str]
    refs: set[str]
    display_name: str | None
    #: top-level loop variables (``for j in …``): bound by the cell but not exported, so two
    #: cells can both loop over ``j``
    scratch: set[str] = field(default_factory=set)


def analyze(code: str) -> Analysis:
    """Parse a cell and find the names it defines and the names it uses.

    Uses inside functions and lambdas count (``plot(lambda x: a*x)`` uses ``a``); mutations like
    ``P[0] = …`` or ``P.append(…)`` are uses, not definitions. Raises SyntaxError.
    """
    tree = ast.parse(code, mode="exec")
    compile(tree, "<cell>", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True)
    v = _TopLevelDefs()
    for stmt in tree.body:
        v.visit(stmt)
    defs = v.names
    refs: set[str] = set()
    table = _symtable(code, tree)
    for s in table.get_symbols():
        if s.is_referenced():
            refs.add(s.get_name())
    stack = list(table.get_children())
    while stack:
        t = stack.pop()
        for s in t.get_symbols():
            if s.is_global() and (s.is_referenced() or s.is_assigned()):
                refs.add(s.get_name())
        stack.extend(t.get_children())
    refs -= v.comp_targets - defs
    scratch = v.loop_names - defs
    return Analysis(tree, defs, refs - defs - scratch, _display_name(tree), scratch)


def _symtable(code: str, tree: ast.Module) -> symtable.SymbolTable:
    """The cell's symbol table. Since Python 3.14, ``symtable`` rejects top-level ``await``
    (which ``compile`` accepts, and cells use for ``await threo.frame()``), so for those cells
    it reads a copy with the awaits removed: the names it finds are the same."""
    try:
        return symtable.symtable(code, "<cell>", "exec")
    except SyntaxError:
        plain = _Desync().visit(copy.deepcopy(tree))
        return symtable.symtable(ast.unparse(ast.fix_missing_locations(plain)), "<cell>", "exec")


class _Desync(ast.NodeTransformer):
    """``await x`` becomes ``x``, and ``async for``/``async with``/async comprehensions become
    their plain forms. Only used to find names: the cell itself is compiled unchanged."""

    def visit_Await(self, node: ast.Await) -> ast.AST:
        return self.visit(node.value)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.AST:
        self.generic_visit(node)
        loop = ast.For(target=node.target, iter=node.iter, body=node.body, orelse=node.orelse, type_comment=None)
        return ast.copy_location(loop, node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.AST:
        self.generic_visit(node)
        return ast.copy_location(ast.With(items=node.items, body=node.body, type_comment=None), node)

    def visit_comprehension(self, node: ast.comprehension) -> ast.AST:
        self.generic_visit(node)
        node.is_async = 0
        return node


def _display_name(tree: ast.Module) -> str | None:
    if not tree.body:
        return None
    last = tree.body[-1]
    if isinstance(last, ast.Assign) and len(last.targets) == 1 and isinstance(last.targets[0], ast.Name):
        return last.targets[0].id
    if isinstance(last, (ast.AnnAssign, ast.AugAssign)) and isinstance(last.target, ast.Name):
        if isinstance(last, ast.AugAssign) or last.value is not None:
            return last.target.id
    return None


def _compile_cell(tree: ast.Module, filename: str):
    tree = copy.deepcopy(tree)
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = tree.body[-1]
        assign = ast.Assign(targets=[ast.Name(id=OUT, ctx=ast.Store())], value=last.value)
        tree.body[-1] = ast.copy_location(assign, last)
        ast.fix_missing_locations(tree)
    return compile(tree, filename, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True)


# --------------------------------------------------------------------------------------------
# kernel state


@dataclass
class Cell:
    id: str
    code: str = ""
    kind: str = "code"
    index: int = 0
    good_code: str | None = None
    code_obj: Any = None
    defs: set[str] = field(default_factory=set)
    refs: set[str] = field(default_factory=set)
    scratch: set[str] = field(default_factory=set)
    #: names whose functions were made into threo.Fn on the last run
    promoted: list[str] = field(default_factory=list)
    display_name: str | None = None
    syntax: dict | None = None
    status: str = "idle"
    result: dict = field(default_factory=dict)
    last_defs: set[str] = field(default_factory=set)
    run_count: int = 0
    run_token: int = 0
    stdout: list[str] = field(default_factory=list)
    tasks: set = field(default_factory=set)
    loops: list[str] = field(default_factory=list)
    widgets: list[str] = field(default_factory=list)
    extra_plots: int = 0
    callback_error: dict | None = None

    @property
    def filename(self) -> str:
        return f"<3o:{self.id}>"


@dataclass
class Handler:
    kind: str
    fn: Callable
    target: Any
    owner: str | None


@dataclass
class Graph:
    definers: dict[str, list[str]]
    deps: dict[str, set[str]]
    dependents: dict[str, set[str]]
    errors: dict[str, str]


class _StdoutRouter(io.TextIOBase):
    """Sends print() output to the cell (or callback owner) that is running."""

    def __init__(self, kernel: Kernel, real) -> None:
        self.kernel = kernel
        self.real = real

    def write(self, s: str) -> int:
        ctx = current()
        if ctx is not None and ctx.cell_id in self.kernel.cells:
            self.kernel._append_stdout(ctx.cell_id, s)
        elif self.real is not None:
            self.real.write(s)
        return len(s)

    def flush(self) -> None:
        if self.real is not None:
            self.real.flush()

    def writable(self) -> bool:
        return True


class Kernel:
    def __init__(self, emit: Callable[[str, list], Any] | None = None, *, capture_stdout: bool = True,
                 seed: int | None = None, on_cell_start: Callable[[str], Any] | None = None,
                 watch_files: bool = False):
        self.emit = emit or (lambda _json, _bufs: None)
        # In the browser the graph keeps its files: what the cells write in the working folder is
        # sent back with each update. (On a computer the folder itself keeps them.)
        self.watch_files = watch_files
        self._files: dict[str, tuple[int, int]] = {}  # name: (mtime, size) the graph has
        self._file_sent: dict[str, float] = {}
        self._file_rescan: Any = None
        self._too_big: list[str] = []  # files that grew past MAX_FILE_BYTES, to say so once
        self._files_for_sync: set[str] = set()  # files that came with a graph being opened
        self._files_coming: set[str] = set()  # files arriving over several messages, so far
        # What was written on each cell's inks, which the graph keeps (its `ink`): cell id → the
        # strokes of each threo.ink() the cell makes, in the order it makes them.
        self.ink_kept: dict[str, list[list[np.ndarray]]] = {}
        self._inks: dict[str, list[Any]] = {}  # the inks each cell made on its last run
        self._ink_changed: set[str] = set()  # cells whose inks changed, to send to the graph
        self.on_cell_start = on_cell_start
        self.cells: dict[str, Cell] = {}
        self.order: list[str] = []
        self.g: dict[str, Any] = {}
        self.stale: set[str] = set()
        self.skip_once: set[str] = set()
        self._dirty: set[str] = set()
        self._seen: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self.widgets: dict[str, Widget] = {}
        self.loops: dict[str, Any] = {}
        # tasks that drive @loop functions (reported as loops, not as "running" cells)
        self._loop_tasks: weakref.WeakSet = weakref.WeakSet()
        self.handlers: list[Handler] = []
        self._loop_counter = 0
        self._real_stdout = None
        self._reset_runtime(seed)
        self.g = self._fresh_globals()
        if capture_stdout:
            self._real_stdout = sys.stdout
            sys.stdout = _StdoutRouter(self, self._real_stdout)

    # -- lifecycle ------------------------------------------------------------------------

    def _reset_runtime(self, seed: int | None) -> None:
        fresh = Runtime()
        for k, v in fresh.__dict__.items():
            setattr(RT, k, v)
        if seed is not None:
            RT.global_seed = int(seed)
        RT.kernel = self

    def _fresh_globals(self) -> dict[str, Any]:
        return {"__name__": "__main__", "__builtins__": builtins, **_prelude()}

    def close(self) -> None:
        for c in self.cells.values():
            for t in c.tasks:
                t.cancel()
        if self._real_stdout is not None and isinstance(sys.stdout, _StdoutRouter):
            sys.stdout = self._real_stdout
        if RT.kernel is self:
            RT.kernel = None

    # -- entry point ----------------------------------------------------------------------

    async def handle(self, msg: Any) -> Any:
        """Process one message from the host. Returns a value only for ``call`` messages."""
        if not isinstance(msg, dict):
            msg = dict(msg)
        kind = msg.get("type")
        async with self._lock:
            try:
                if kind == "sync":
                    await self._sync(msg.get("cells", []), msg.get("origin", "typing"), msg.get("timeouts") or [],
                                     msg.get("seed"), msg.get("ink"))
                elif kind == "run":
                    ids = msg.get("ids") or [c for c in self.order if self.cells[c].kind == "code"]
                    await self._run_roots(set(ids), msg.get("origin", "explicit"))
                elif kind == "drag":
                    await self._drag(msg)
                elif kind == "viewport":
                    RT.set_viewport(msg["xmin"], msg["xmax"], msg["ymin"], msg["ymax"],
                                    msg.get("width"), msg.get("height"))
                elif kind == "widget":
                    await self._widget(msg)
                elif kind == "click":
                    await self._click(float(msg["x"]), float(msg["y"]))
                elif kind == "ink":
                    await self._ink(msg)
                elif kind == "key":
                    await self._key(msg)
                elif kind == "files":
                    await self._files_msg(msg)
                elif kind == "loop":
                    await self._loop_msg(msg)
                elif kind == "stop":
                    self._stop_all()
                elif kind == "reroll":
                    RT.global_seed = int(msg.get("seed", RT.global_seed + 1))
                    await self._run_roots({c for c in self.order if self.cells[c].kind == "code"}, "explicit")
                elif kind == "call":
                    return self._call(msg.get("fn"), list(msg.get("args") or []))
            except KeyboardInterrupt:
                pass
            finally:
                self._emit_update()
        return None

    # -- syncing cells ----------------------------------------------------------------------

    async def _sync(self, cells: Iterable[Any], origin: str, timeouts: Iterable[str], seed: Any = None,
                    ink: Any = None) -> None:
        cells = [dict(c) if not isinstance(c, dict) else c for c in cells]
        roots: set[str] = set()
        if seed is not None and int(seed) != RT.global_seed:
            # a new seed (reroll, or another graph) changes every random draw
            RT.global_seed = int(seed)
            roots |= {c.id for c in self._code_cells()}
        if isinstance(ink, dict):
            # what the graph keeps written on its inks (all of it: a graph opened, or a new Python)
            kept = parse_ink(ink)
            roots |= {cid for cid in set(kept) | set(self.ink_kept)
                      if cid in self.cells and not _same_ink(kept.get(cid), self.ink_kept.get(cid))}
            self.ink_kept = kept
            self._ink_changed.clear()
        new_ids = [str(c["id"]) for c in cells]
        keep = set(new_ids)
        for cid in [c for c in self.order if c not in keep]:
            c = self.cells.pop(cid)
            roots |= self._referencing(c.defs) | self._defining(c.defs)
            self._teardown(c, remove_defs=True)
            self.stale.discard(cid)
        self.order = new_ids
        for i, cd in enumerate(cells):
            cid, kind, code = str(cd["id"]), cd.get("kind", "code") or "code", cd.get("code", "") or ""
            c = self.cells.get(cid)
            is_new = c is None
            if c is None:
                c = Cell(cid)
                self.cells[cid] = c
            c.index = i
            if not is_new and c.code == code and c.kind == kind:
                continue
            c.code = code
            old_defs = set(c.defs)
            if kind != "code":
                if c.kind == "code" and not is_new:
                    roots |= self._referencing(old_defs) | self._defining(old_defs)
                    self._teardown(c, remove_defs=True)
                c.kind = kind
                c.defs, c.refs, c.good_code, c.code_obj, c.syntax = set(), set(), None, None, None
                c.status, c.result = "idle", {}
                self._dirty.add(cid)
                continue
            c.kind = kind
            if self._analyze(c):
                roots.add(cid)
                roots |= self._referencing(old_defs | c.defs) | self._defining(old_defs | c.defs)
            else:
                if c.good_code is None:
                    c.status = "syntax"
                self._dirty.add(cid)
        for cid in timeouts:
            if cid in self.cells:
                self.skip_once.add(cid)
                roots.add(cid)
        if self._files_for_sync:
            # the opened graph's cells that read its files
            roots |= self._mentioning(self._files_for_sync)
            self._files_for_sync.clear()
        roots |= self.stale
        await self._run_roots(roots, origin)

    def _analyze(self, c: Cell) -> bool:
        try:
            a = analyze(c.code)
        except SyntaxError as e:
            c.syntax = {"message": e.msg or "invalid syntax", "line": e.lineno, "col": e.offset}
            return False
        except (ValueError, RecursionError, MemoryError) as e:
            c.syntax = {"message": str(e), "line": None, "col": None}
            return False
        c.syntax = None
        c.good_code = c.code
        c.defs, c.refs, c.display_name, c.scratch = a.defs, a.refs, a.display_name, a.scratch
        c.code_obj = _compile_cell(a.tree, c.filename)
        linecache.cache[c.filename] = (len(c.code), None, c.code.splitlines(True), c.filename)
        return True

    def _code_cells(self) -> list[Cell]:
        out = []
        for cid in self.order:
            c = self.cells.get(cid)
            if c is not None and c.kind == "code":
                out.append(c)
        return out

    def _referencing(self, names: set[str]) -> set[str]:
        if not names:
            return set()
        return {c.id for c in self._code_cells() if c.refs & names}

    def _defining(self, names: set[str]) -> set[str]:
        if not names:
            return set()
        return {c.id for c in self._code_cells() if c.defs & names}

    # -- dependency graph -------------------------------------------------------------------

    def _graph(self) -> Graph:
        definers: dict[str, list[str]] = {}
        cells = [c for c in self._code_cells() if c.good_code is not None]
        for c in cells:
            for n in c.defs:
                definers.setdefault(n, []).append(c.id)
        # a loop variable that would overwrite another cell's variable is a clash too
        for c in cells:
            for n in c.scratch:
                if n in definers and c.id not in definers[n]:
                    definers[n].append(c.id)
        errors: dict[str, str] = {}
        for n, ds in definers.items():
            if len(ds) > 1:
                where = ", ".join(str(self.cells[d].index + 1) for d in ds)
                for d in ds:
                    errors.setdefault(d, f"'{n}' is defined in more than one cell (cells {where})")
        deps: dict[str, set[str]] = {c.id: set() for c in cells}
        dependents: dict[str, set[str]] = {c.id: set() for c in cells}
        for c in cells:
            for n in c.refs:
                for d in definers.get(n, ()):
                    if d != c.id:
                        deps[c.id].add(d)
                        dependents[d].add(c.id)
        return Graph(definers, deps, dependents, errors)

    def _closure(self, roots: Iterable[str], G: Graph, skip: set[str] | None = None) -> set[str]:
        out: set[str] = set()
        skip = skip or set()
        stack = [r for r in roots if r in G.deps and r not in skip]
        while stack:
            cid = stack.pop()
            if cid in out:
                continue
            out.add(cid)
            stack.extend(d for d in G.dependents.get(cid, ()) if d not in skip)
        return out

    def _follows(self, cid: str) -> set[int] | None:
        """For a cell whose only machinery is loops that follow objects (``loop.follows``), the
        ids of those objects; else None."""
        c = self.cells.get(cid)
        lps = [self.loops.get(i) for i in c.loops] if c is not None else []
        if not lps or any(lp is None or getattr(lp, "follows", None) is None for lp in lps):
            return None
        if any(h.owner == cid for h in self.handlers) or c.widgets:
            return None
        return {id(o) for lp in lps for o in lp.follows}

    def _is_machinery(self, cid: str) -> bool:
        """Cells that set up loops, event handlers, buttons or are still running asynchronously.

        They watch objects rather than compute from them, so a mutation of something they use
        must not re-run (and so reset) them; their functions read the live objects anyway.
        """
        c = self.cells.get(cid)
        if c is None:
            return False
        if c.loops or any(not t.done() for t in c.tasks):
            return True
        if any(h.owner == cid for h in self.handlers):
            return True
        return any(getattr(self.widgets.get(w), "kind", "") == "button" for w in c.widgets)

    def _toposort(self, targets: set[str], G: Graph) -> tuple[list[str], list[str]]:
        indeg = {t: len(G.deps[t] & targets) for t in targets}
        heap = [(self.cells[t].index, t) for t, d in indeg.items() if d == 0]
        heapq.heapify(heap)
        order: list[str] = []
        while heap:
            _, t = heapq.heappop(heap)
            order.append(t)
            for d in G.dependents.get(t, ()):
                if d in indeg:
                    indeg[d] -= 1
                    if indeg[d] == 0:
                        heapq.heappush(heap, (self.cells[d].index, d))
        cyclic = sorted((t for t in targets if t not in set(order)), key=lambda t: self.cells[t].index)
        return order, cyclic

    def topological_order(self) -> list[str]:
        G = self._graph()
        order, cyclic = self._toposort(set(G.deps), G)
        return order + cyclic

    # -- running ------------------------------------------------------------------------------

    async def _run_roots(self, roots: set[str], origin: str) -> None:
        G = self._graph()
        targets = self._closure(roots, G)
        order, cyclic = self._toposort(targets, G)
        for cid in cyclic:
            G.errors.setdefault(cid, "circular dependency: this cell's inputs depend on its own outputs")
        await self._run_order(order + cyclic, G, origin)

    async def _run_order(self, order: list[str], G: Graph, origin: str) -> None:
        failed: set[str] = set()
        for pos, cid in enumerate(order):
            c = self.cells.get(cid)
            if c is None:
                continue
            if cid in self.skip_once:
                self.skip_once.discard(cid)
                self._teardown(c, remove_defs=True)
                self._set_result(c, "timeout", error=_timeout_error())
                failed.add(cid)
                continue
            err = G.errors.get(cid)
            if err:
                self._teardown(c, remove_defs=True)
                self._set_result(c, "error", error={"type": "Error", "message": err, "line": None, "traceback": ""})
                failed.add(cid)
                self.stale.discard(cid)
                continue
            blockers = [d for d in G.deps.get(cid, ())
                        if d in failed or self.cells[d].status in BLOCKING or self.cells[d].status == "running"]
            if blockers:
                self._teardown(c, remove_defs=True)
                nums = sorted(self.cells[d].index + 1 for d in blockers)
                self._set_result(c, "waiting", waiting=nums)
                failed.add(cid)
                self.stale.discard(cid)
                continue
            try:
                ok = self._run_cell(c)
            except KeyboardInterrupt:
                status = "timeout" if origin in LIMITED_ORIGINS else "interrupted"
                self._set_result(c, status, error=_timeout_error() if status == "timeout" else _interrupt_error())
                c.last_defs = {n for n in c.defs if n in self.g}
                for rest in order[pos + 1 :]:
                    rc = self.cells.get(rest)
                    if rc is not None:
                        self.stale.add(rest)
                        self._set_result(rc, "waiting", waiting=[c.index + 1])
                break
            if not ok:
                failed.add(cid)
        self._refresh_seen()

    def _run_cell(self, c: Cell) -> bool:
        self._teardown(c, remove_defs=True)
        c.run_count += 1
        c.stdout = []
        c.callback_error = None
        if self.on_cell_start is not None:
            try:
                self.on_cell_start(c.id)
            except Exception:  # noqa: BLE001
                pass
        ctx = CellContext(cell_id=c.id, index=c.index)
        token = set_context(ctx)
        t0 = time.perf_counter()
        error = None
        value = None
        status = "ok"
        try:
            res = eval(c.code_obj, self.g)  # noqa: S307 - running the user's own code is the point
            if inspect.iscoroutine(res):
                status = "running"
                self._start_async(c, res)
            else:
                self._promote_functions(c)
                value = self._result_value(c)
        except KeyboardInterrupt:
            reset_context(token)
            token = None
            self.g.pop(OUT, None)
            self._restore_prelude()
            raise
        except BaseException as e:  # noqa: BLE001 - user code may raise anything (even SystemExit)
            error = self._format_error(e, c)
            self.g.pop(OUT, None)
        finally:
            if token is not None:
                reset_context(token)
        c.last_defs = {n for n in c.defs if n in self.g}
        self._restore_prelude()
        self.stale.discard(c.id)
        duration = (time.perf_counter() - t0) * 1000
        if error is not None:
            self._set_result(c, "error", error=error, duration=duration)
            return False
        self._set_result(c, status, value=value, duration=duration)
        return True

    def _promote_functions(self, c: Cell) -> None:
        """Functions a cell defines (``def``, ``name = lambda``) become threo.Fn, so ``f**2`` and
        ``a*f`` work (see functions.py). Aliases share one wrapper."""
        made: dict[int, Fn] = {}
        c.promoted = []
        for n in sorted(c.defs):
            v = self.g.get(n)
            if is_plain_function(v, c.filename):
                self.g[n] = made.setdefault(id(v), Fn(v))
                c.promoted.append(n)

    def _result_value(self, c: Cell) -> Any:
        if OUT in self.g:
            return self.g.pop(OUT)
        if c.display_name and c.display_name in self.g:
            return self.g[c.display_name]
        return None

    def _start_async(self, c: Cell, coro) -> None:
        token = c.run_token

        async def runner():
            set_context(CellContext(cell_id=c.id, index=c.index, in_run=False, plot_prefix="a"))
            error = None
            try:
                await coro
            except asyncio.CancelledError:
                raise
            except KeyboardInterrupt:
                error = _interrupt_error()
            except BaseException as e:  # noqa: BLE001
                error = self._format_error(e, c)
            async with self._lock:
                if c.run_token != token or self.cells.get(c.id) is not c:
                    return
                c.tasks.discard(task)
                value = self._result_value(c)
                c.last_defs = {n for n in c.defs if n in self.g}
                if error is not None:
                    self._set_result(c, "error", error=error)
                else:
                    self._set_result(c, "ok", value=value)
                G = self._graph()
                targets = self._closure(G.dependents.get(c.id, set()), G) - {c.id}
                order, cyclic = self._toposort(targets, G)
                try:
                    await self._run_order(order + cyclic, G, "background")
                except KeyboardInterrupt:
                    pass
                self._emit_update()

        task = asyncio.ensure_future(runner())
        c.tasks.add(task)

    def _teardown(self, c: Cell, remove_defs: bool) -> None:
        for t in list(c.tasks):
            t.cancel()
        c.tasks.clear()
        for lid in c.loops:
            self.loops.pop(lid, None)
        c.loops = []
        self.handlers = [h for h in self.handlers if h.owner != c.id]
        for wid in c.widgets:
            self.widgets.pop(wid, None)
        c.widgets = []
        RT.scene.remove_owner(c.id)
        self._inks.pop(c.id, None)
        c.extra_plots = 0
        c.run_token += 1
        if remove_defs:
            for n in c.last_defs:
                self.g.pop(n, None)
            c.last_defs = set()
            self._restore_prelude()

    def _restore_prelude(self) -> None:
        for k, v in _prelude().items():
            if k not in self.g:
                self.g[k] = v

    def _set_result(self, c: Cell, status: str, *, value: Any = None, error: dict | None = None,
                    waiting: list[int] | None = None, duration: float | None = None) -> None:
        c.status = status
        display = None
        if status in ("ok",) and error is None:
            try:
                display = format_value(value)
            except Exception as e:  # noqa: BLE001
                display = {"type": "text", "text": f"<could not display: {e}>"}
        c.result = {"display": display, "error": error, "waiting": waiting, "duration": duration}
        self._dirty.add(c.id)

    def _format_error(self, e: BaseException, c: Cell) -> dict:
        frames = traceback.extract_tb(e.__traceback__)
        lines = []
        line = None
        for fr in frames:
            if fr.filename.startswith("<3o:"):
                cid = fr.filename[4:-1]
                owner = self.cells.get(cid)
                num = owner.index + 1 if owner else "?"
                text = (fr.line or "").strip()
                lines.append(f"cell {num}, line {fr.lineno}: {text}")
                if cid == c.id:
                    line = fr.lineno
        if frames and not frames[-1].filename.startswith("<3o:"):
            fr = frames[-1]
            mod = fr.filename.rsplit("/", 1)[-1]
            lines.append(f"in {mod}, line {fr.lineno} ({fr.name})")
        message = str(e)
        if isinstance(e, NameError) and getattr(e, "name", None):
            message += " (no cell defines it yet)"
        elif isinstance(e, ModuleNotFoundError) and "Pyodide distribution" in message:
            # Pyodide's own advice (micropip) doesn't apply: 3odesic loads packages itself
            message = f"couldn't load the package for '{e.name}' (are you offline?)"
        return {"type": type(e).__name__, "message": message, "line": line, "traceback": "\n".join(lines[-8:])}

    # -- callbacks, loops, mutation reactivity -------------------------------------------

    def register_widget(self, w: Widget) -> None:
        c = self.cells.get(w.owner) if w.owner else None
        self.widgets[w.id] = w
        if c is not None:
            c.widgets.append(w.id)
            self._dirty.add(c.id)

    def register_handler(self, kind: str, fn: Callable, target: Any) -> None:
        ctx = current()
        self.handlers.append(Handler(kind, fn, target, ctx.cell_id if ctx else None))

    def register_loop(self, lp) -> None:
        ctx = current()
        owner = ctx.cell_id if ctx else None
        self._loop_counter += 1
        lp.owner = owner
        lp.id = f"{owner}:loop{self._loop_counter}"
        self.loops[lp.id] = lp
        c = self.cells.get(owner) if owner else None
        task = asyncio.ensure_future(self._loop_task(lp))
        self._loop_tasks.add(task)
        if c is not None:
            c.loops.append(lp.id)
            c.tasks.add(task)
            self._dirty.add(c.id)

    async def _loop_task(self, lp) -> None:
        loop = asyncio.get_event_loop()
        last = loop.time()
        period = 1.0 / lp.fps
        due = last + period
        while True:
            # aim for the requested rate: the time a frame took comes off the wait, but always
            # leave a moment for drags and edits to get in
            await asyncio.sleep(max(due - loop.time(), min(0.004, period)))
            if self.loops.get(lp.id) is not lp:
                return
            now = loop.time()
            due = max(due + period, now)
            if not lp.running:
                last = now
                continue
            dt = now - last
            last = now
            async with self._lock:
                if self.loops.get(lp.id) is not lp or not lp.running:
                    continue
                try:
                    self._tick(lp, dt)
                    await self._propagate("loop")
                except KeyboardInterrupt:
                    lp.running = False
                    if lp.owner:
                        self._dirty.add(lp.owner)
                self._emit_update()

    def _tick(self, lp, dt: float) -> None:
        """Call a loop's function once; returning False (or raising) pauses the loop."""
        out: list = []
        ok = self._invoke(lp.owner, lp.fn, (dt,) if lp.wants_dt else (), out)
        lp.frame += 1
        r = out[0] if out else None
        if not ok or r is False or (isinstance(r, np.bool_) and not r):
            lp.running = False
            lp.finished = ok
        if lp.owner:
            self._dirty.add(lp.owner)

    async def _loop_msg(self, msg: dict) -> None:
        lp = self.loops.get(msg.get("id"))
        if lp is None:
            return
        action = msg.get("action")
        if action == "step":
            lp.running = False
            self._tick(lp, 1.0 / lp.fps)
            await self._propagate("loop")
        elif action == "reset":
            # re-run everything the loop's cell depends on (and so the cell itself): with stable
            # random numbers that is exactly the starting state
            G = self._graph()
            roots = {lp.owner} | self._ancestors(lp.owner, G)
            await self._run_roots({r for r in roots if r}, "explicit")
        else:
            running = bool(msg.get("running", not lp.running))
            lp.play() if running else lp.pause()
        if lp.owner:
            self._dirty.add(lp.owner)

    def _ancestors(self, cid: str | None, G: Graph) -> set[str]:
        out: set[str] = set()
        stack = list(G.deps.get(cid, ())) if cid else []
        while stack:
            d = stack.pop()
            if d not in out:
                out.add(d)
                stack.extend(G.deps.get(d, ()))
        return out

    def _invoke(self, owner: str | None, fn: Callable, args: tuple, out: list | None = None) -> bool:
        c = self.cells.get(owner) if owner else None
        ctx = CellContext(cell_id=owner or "", index=c.index if c else 0, in_run=False, plot_prefix="x")
        if c is not None:
            ctx.plot_counter = c.extra_plots
        token = set_context(ctx if owner else None)
        try:
            r = fn(*args)
            if out is not None:
                out.append(r)
            if inspect.iscoroutine(r):
                task = asyncio.ensure_future(self._await_callback(owner, r))
                if c is not None:
                    c.tasks.add(task)
            return True
        except KeyboardInterrupt:
            raise
        except Exception as e:  # noqa: BLE001
            if c is not None:
                c.callback_error = self._format_error(e, c)
                self._dirty.add(c.id)
            return False
        finally:
            reset_context(token)
            if c is not None:
                c.extra_plots = ctx.plot_counter

    async def _await_callback(self, owner: str | None, coro) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except BaseException as e:  # noqa: BLE001
            c = self.cells.get(owner) if owner else None
            if c is not None:
                c.callback_error = self._format_error(e, c)
                self._dirty.add(c.id)
        async with self._lock:
            await self._propagate("callback")
            self._emit_update()

    async def frame(self, seconds: float | None) -> None:
        """Called by ``threo.frame()`` / ``threo.sleep()`` from async cells."""
        async with self._lock:
            try:
                await self._propagate("frame")
            except KeyboardInterrupt:
                pass
            self._emit_update()
        await asyncio.sleep(seconds if seconds is not None else 1 / 60)

    def _refresh_seen(self) -> None:
        self._seen = {n: v for n, v in self._defined_items()}

    def _defined_items(self):
        for c in self._code_cells():
            for n in c.last_defs:
                v = self.g.get(n, _MISSING)
                if v is not _MISSING:
                    yield n, v

    async def _propagate(self, origin: str) -> None:
        objs = RT.take_changed()
        ids = {id(o) for o in objs}
        for o in objs:
            if isinstance(o, Widget) and o.owner in self.cells:
                self._dirty.add(o.owner)
        names: set[str] = set()
        for n, v in self._defined_items():
            if self._seen.get(n, _MISSING) is not v:
                names.add(n)
            elif ids and (id(v) in ids or _contains(v, ids)):
                names.add(n)
        if not names:
            return
        G = self._graph()
        definers = {d for n in names for d in G.definers.get(n, ())}
        self._refresh_displays(definers, names)
        roots: set[str] = set()
        for d in definers:
            roots |= G.dependents.get(d, set())
        skip = {cid for cid in G.deps if self._is_machinery(cid)}
        # a cell whose loop copied its inputs when it started (threo.nn.fit) re-runs when they
        # change, but not for what its own loop changes (the network it trains)
        soft = {cid: own for cid in skip if (own := self._follows(cid)) is not None}
        roots = {r for r in roots
                 if r not in soft or any(n in self.cells[r].refs and id(self.g.get(n)) not in soft[r] for n in names)}
        targets = self._closure(roots, G, skip - set(soft)) - definers
        if not targets:
            self._refresh_seen()
            return
        order, cyclic = self._toposort(targets, G)
        await self._run_order(order + cyclic, G, origin)

    def _refresh_displays(self, cids: set[str], names: set[str]) -> None:
        """A cell that shows an object it defines (``A = threo.pointarray(…)``) isn't re-run when
        the object is dragged or mutated, so show its new value."""
        for cid in cids:
            c = self.cells.get(cid)
            if c is None or c.status != "ok" or c.display_name not in names or not c.result:
                continue
            try:
                c.result["display"] = format_value(self.g.get(c.display_name))
            except Exception:  # noqa: BLE001
                continue
            self._dirty.add(cid)

    async def _drag(self, msg: dict) -> None:
        from .geometry import Point, PointArray

        h = RT.scene.get(str(msg.get("id")))
        if h is None or not h.draggable:
            return
        x, y = float(msg["x"]), float(msg["y"])
        if not (math.isfinite(x) and math.isfinite(y)):
            return
        mode = h._style.get("drag")
        src = h.source
        idx = int(msg.get("index", 0) or 0)
        if isinstance(src, PointArray):
            if not 0 <= idx < len(src):
                return
            ox, oy = src._data[idx]
        elif isinstance(src, Point):
            ox, oy = src.x, src.y
        else:
            return
        if mode == "x":
            y = float(oy)
        elif mode == "y":
            x = float(ox)
        else:
            x, y = _constrain_polar(mode, float(ox), float(oy), x, y)
        if isinstance(src, PointArray):
            src[idx] = (x, y)
        else:
            src._set(x, y)
        parent = src._parent if isinstance(src, Point) else None
        for hd in list(self.handlers):
            if hd.kind == "drag" and (hd.target is src or (parent is not None and hd.target is parent)):
                self._invoke(hd.owner, hd.fn, (idx, x, y))
        await self._propagate("drag")

    async def _ink(self, msg: dict) -> None:
        """A stroke drawn with the pen: add it to the ink that is drawn as plot ``id``."""
        from .ink import Ink

        h = RT.scene.get(str(msg.get("id")))
        if h is None or not isinstance(h.source, Ink):
            return
        xs = np.asarray(msg.get("xs") or [], dtype=float)
        ys = np.asarray(msg.get("ys") or [], dtype=float)
        if len(xs) and len(xs) == len(ys):
            h.source.add(np.column_stack([xs, ys]))
        await self._propagate("ink")

    def adopt_ink(self, obj: Any) -> None:
        """A cell made an ink (``threo.ink()``): it starts with what the graph kept written on it,
        and from now on what is written on it is kept."""
        ctx = current()
        if ctx is None or ctx.cell_id not in self.cells:
            return
        inks = self._inks.setdefault(ctx.cell_id, [])
        kept = self.ink_kept.get(ctx.cell_id) or []
        if len(inks) < len(kept):
            obj._strokes = [s.copy() for s in kept[len(inks)]]
        inks.append(obj)

    def ink_changed(self, obj: Any) -> None:
        """An ink's strokes changed. Changes made outside cell runs (drawing, a button, a loop) are
        kept with the graph; a cell's own code drawing on it while it runs is not, as that code
        runs again (like ``notify_changed``)."""
        ctx = current()
        if ctx is not None and ctx.in_run:
            return
        for cid, inks in self._inks.items():
            if any(i is obj for i in inks):
                self._ink_changed.add(cid)
                return

    def _take_ink(self) -> dict[str, Any]:
        """The cells whose inks changed since the last update: their strokes, for the graph to
        keep (None: nothing written on them)."""
        out: dict[str, Any] = {}
        for cid in sorted(self._ink_changed):
            if cid not in self.cells:
                continue
            strokes = [[s.copy() for s in i._strokes] for i in self._inks.get(cid, [])]
            if any(strokes):
                self.ink_kept[cid] = strokes
                out[cid] = [[encode_stroke(s) for s in ss] for ss in strokes]
            else:
                self.ink_kept.pop(cid, None)
                out[cid] = None
        self._ink_changed.clear()
        return out

    async def _files_msg(self, msg: dict) -> None:
        """Files added to or removed from the graph: written to (or deleted from) the working
        folder, where cells read them by name. ``keep`` leaves files that are already there alone
        (opening a graph on a computer doesn't overwrite the folder's files). Cells that mention a
        file by name re-run; with ``defer`` (a graph being opened, whose cells come next) they run
        at the next sync instead, so the old graph's cells never run on the new graph's files.

        Big files come in pieces (a WebSocket message has a size limit): ``more`` says more pieces
        or files are coming, so cells wait for the last; ``append`` adds a piece to its file."""
        append = bool(msg.get("append"))
        for name, data in (msg.get("files") or {}).items():
            if not file_name_ok(name):
                continue
            if not isinstance(data, str):  # None (JavaScript's null arrives in Pyodide as JsNull)
                try:
                    os.remove(name)
                except OSError:
                    pass
                self._files.pop(name, None)
            else:
                if append and name not in self._files_coming:
                    continue  # the rest of a file that was kept as it was
                if not append and msg.get("keep") and os.path.exists(name):
                    continue
                raw = base64.b64decode(data)  # before opening, which empties the file
                with open(name, "ab" if append else "wb") as f:
                    f.write(raw)
                st = os.stat(name)
                self._files[name] = (st.st_mtime_ns, st.st_size)
            self._files_coming.add(name)
        if msg.get("more"):
            return
        changed, self._files_coming = self._files_coming, set()
        if msg.get("defer"):
            self._files_for_sync.update(changed)
            return
        ids = self._mentioning(changed)
        if ids:
            await self._run_roots(ids, "files")

    def _mentioning(self, names: Iterable[str]) -> set[str]:
        """The code cells that mention any of these file names."""
        names = list(names)
        return {c.id for c in self._code_cells() if any(n in c.code for n in names)}

    def _scan_files(self) -> dict[str, str | None]:
        """Files the cells wrote, changed or deleted in the working folder since the last look,
        as base64 (None: deleted). A file that keeps changing (saved every frame of a loop) is sent
        at most once a second."""
        out: dict[str, str | None] = {}
        now = time.monotonic()
        seen = set()
        try:
            entries = [e for e in os.scandir(".") if e.is_file() and file_name_ok(e.name)]
        except OSError:
            return out
        later = False
        for e in entries:
            seen.add(e.name)
            st = e.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if self._files.get(e.name) == sig:
                continue
            if st.st_size > MAX_FILE_BYTES:
                # too big to keep in a graph: it lets go of any copy it had, so that an old one
                # doesn't come back when the graph is opened again (the file itself stays here
                # while the page is open)
                if e.name not in self._files or self._files[e.name][1] <= MAX_FILE_BYTES:
                    self._too_big.append(e.name)
                self._files[e.name] = sig
                out[e.name] = None
                continue
            if now - self._file_sent.get(e.name, -math.inf) < 1.0:
                later = True
                continue
            try:
                with open(e.name, "rb") as f:
                    data = f.read()
            except OSError:
                continue
            self._files[e.name] = sig
            self._file_sent[e.name] = now
            out[e.name] = base64.b64encode(data).decode("ascii")
        for name in [n for n in self._files if n not in seen]:
            del self._files[name]
            out[name] = None
        if later and self._file_rescan is None:
            def rescan() -> None:
                self._file_rescan = None
                self._emit_update()

            try:
                self._file_rescan = asyncio.get_event_loop().call_later(1.0, rescan)
            except RuntimeError:
                pass
        return out

    async def _key(self, msg: dict) -> None:
        """A key pressed or released while the graph has focus (``all``: the graph lost focus,
        so every key counts as released)."""
        from .dynamics import _arity, key_name

        if msg.get("all"):
            RT.keys.clear()
            return
        name = key_name(msg.get("key", ""))
        if not msg.get("down", True):
            RT.keys.discard(name)
            return
        RT.keys.add(name)
        called = False
        for hd in list(self.handlers):
            if hd.kind == "key" and hd.target in (None, name):
                called = self._invoke(hd.owner, hd.fn, (name,) if _arity(hd.fn) >= 1 else ()) or called
        if called:
            await self._propagate("key")

    async def _widget(self, msg: dict) -> None:
        w = self.widgets.get(str(msg.get("id")))
        if w is None:
            return
        if isinstance(w, Slider):
            w.value = float(msg.get("value", w.value))
        elif hasattr(w, "click"):
            self._invoke(w.owner, w.click, ())
        await self._propagate("widget")

    async def _click(self, x: float, y: float) -> None:
        for hd in list(self.handlers):
            if hd.kind == "click":
                self._invoke(hd.owner, hd.fn, (x, y))
        await self._propagate("widget")

    def _stop_all(self) -> None:
        for lp in self.loops.values():
            lp.running = False
            if lp.owner:
                self._dirty.add(lp.owner)
        for c in self._code_cells():
            if c.status == "running":
                for t in list(c.tasks):
                    t.cancel()
                c.tasks.clear()
                self._set_result(c, "interrupted", error=_interrupt_error())

    def _append_stdout(self, cid: str, s: str) -> None:
        c = self.cells.get(cid)
        if c is None:
            return
        c.stdout.append(s)
        if len(c.stdout) > 400:
            c.stdout = c.stdout[-200:]
        self._dirty.add(cid)

    # -- reporting ------------------------------------------------------------------------

    def _payload(self, c: Cell) -> dict:
        plots = RT.scene.owned_by(c.id)
        warnings = []
        for h in plots:
            if h.errors.first is not None:
                e = h.errors.first
                warnings.append(f"plot: {type(e).__name__}: {e}")
        loops = [
            {"id": lid, "name": getattr(self.loops[lid].fn, "__name__", "loop"), "fps": self.loops[lid].fps,
             "running": self.loops[lid].running, "frame": self.loops[lid].frame,
             "finished": self.loops[lid].finished}
            for lid in c.loops if lid in self.loops
        ]
        widgets = []
        for wid in c.widgets:
            w = self.widgets.get(wid)
            if w is None:
                continue
            d = w.describe()
            if d.get("label") is None:
                d["label"] = self._name_of(w, c)
            widgets.append(d)
        out = "".join(c.stdout)
        return {
            "id": c.id,
            "status": c.status,
            "display": c.result.get("display"),
            "error": c.result.get("error"),
            "waiting": c.result.get("waiting"),
            "duration": c.result.get("duration"),
            "syntax": c.syntax,
            "stdout": out[-4000:],
            "runCount": c.run_count,
            "defs": sorted(c.defs),
            "plots": [{"id": h.id, "kind": h.kind, "color": h._style.get("color")} for h in plots[:50]],
            "plotCount": len(plots),
            "widgets": widgets,
            "loops": loops,
            "callbackError": c.callback_error,
            "warnings": warnings[:5],
            "active": any(not t.done() and t not in self._loop_tasks for t in c.tasks),
        }

    def _name_of(self, obj: Any, c: Cell) -> str | None:
        for n in c.last_defs:
            if self.g.get(n) is obj:
                return n
        return None

    def _emit_update(self) -> None:
        try:
            ops = RT.scene.flush()
        except KeyboardInterrupt:
            ops = []
        for h in RT.scene.plots.values():
            if h.errors.first is not None and h.owner in self.cells and not getattr(h, "_reported", False):
                h._reported = True  # type: ignore[attr-defined]
                self._dirty.add(h.owner)
        files = self._scan_files() if self.watch_files else {}
        ink = self._take_ink()
        if not ops and not self._dirty and not files and not ink:
            return
        results = {cid: self._payload(self.cells[cid]) for cid in sorted(self._dirty) if cid in self.cells}
        self._dirty.clear()
        msg = {"type": "update", "ops": ops, "results": results, "active": self._active_count()}
        if files:
            msg["files"] = files
        if ink:
            msg["ink"] = ink
        if self._too_big:
            msg["filesTooBig"], self._too_big = self._too_big, []
        text, bufs = encode_with_buffers(msg)
        self.emit(text, bufs)

    def _active_count(self) -> int:
        n = sum(1 for lp in self.loops.values() if lp.running)
        for c in self.cells.values():
            n += sum(1 for t in c.tasks if not t.done() and t not in self._loop_tasks)
        return n

    def snapshot_results(self) -> dict:
        return {cid: self._payload(self.cells[cid]) for cid in self.order}

    # -- utility calls --------------------------------------------------------------------

    def _call(self, fn: str | None, args: list) -> str:
        if fn == "export_order":
            # the order cells run in, and the functions each defines (the export wraps them in
            # threo.fn so `f**2` keeps working outside 3odesic)
            fns = {c.id: c.promoted for c in self._code_cells() if c.promoted}
            return json.dumps({"order": self.topological_order(), "fns": fns})
        if fn == "split":
            return json.dumps(split_source(str(args[0]) if args else ""))
        if fn == "manifest":
            return json.dumps(api_manifest())
        raise ValueError(f"unknown kernel call {fn!r}")


# --------------------------------------------------------------------------------------------
# helpers


# What a graph keeps written on its inks (its `ink`): cell id → a list per threo.ink() in the cell →
# a list of strokes → [x0, y0, x1, y1, …]. It can come from anywhere (a shared graph), so there
# are limits.
MAX_INK_NUMBERS = 400_000


def encode_stroke(s: np.ndarray) -> list[float]:
    """A stroke as the graph keeps it: x, y, x, y, … to 6 significant digits."""
    return [float(f"{v:.6g}") for v in s.ravel()]


def parse_ink(raw: Any) -> dict[str, list[list[np.ndarray]]]:
    """A graph's `ink`, checked: anything that isn't strokes of finite numbers is left out."""
    from .ink import _as_stroke

    out: dict[str, list[list[np.ndarray]]] = {}
    budget = MAX_INK_NUMBERS
    for cid, inks in (raw.items() if isinstance(raw, dict) else ()):
        if not isinstance(cid, str) or not isinstance(inks, (list, tuple)):
            continue
        cell: list[list[np.ndarray]] = []
        for strokes in inks:
            kept: list[np.ndarray] = []
            for s in strokes if isinstance(strokes, (list, tuple)) else ():
                if not isinstance(s, (list, tuple)) or len(s) % 2 or len(s) > budget:
                    continue
                try:
                    arr = _as_stroke(np.asarray(s, dtype=float))
                except (TypeError, ValueError):
                    continue
                if len(arr):
                    budget -= len(s)
                    kept.append(arr)
            cell.append(kept)
        if any(cell):
            out[cid] = cell
    return out


def _same_ink(a: list[list[np.ndarray]] | None, b: list[list[np.ndarray]] | None) -> bool:
    a, b = a or [], b or []
    return len(a) == len(b) and all(
        len(x) == len(y) and all(s.shape == t.shape and np.allclose(s, t) for s, t in zip(x, y))
        for x, y in zip(a, b))


def _contains(v: Any, ids: set[int]) -> bool:
    if isinstance(v, (list, tuple)) and len(v) <= 10000:
        return any(id(x) in ids for x in v)
    if isinstance(v, dict) and len(v) <= 10000:
        return any(id(x) in ids for x in v.values())
    return False


def _timeout_error() -> dict:
    return {"type": "Timeout", "message": "took too long while you were typing, so it was paused",
            "line": None, "traceback": ""}


def _interrupt_error() -> dict:
    return {"type": "Interrupted", "message": "stopped", "line": None, "traceback": ""}


_SKIP_IMPORT = ("import threo", "import numpy as np", "import math")
# lines a 3odesic export adds that are not part of any cell
_EXPORT_NOISE = re.compile(
    r"^(?:(\w+) = threo\.fn\(\1\)"
    r"|# Exported from 3odesic\..*"
    r"|# \(cells are listed in dependency order.*"
    r"|# functions are wrapped in threo\.fn.*"
    r"|# note: cells using top-level `await`.*)$"
)


def _keep(line: str) -> bool:
    s = line.strip()
    return s not in _SKIP_IMPORT and not _EXPORT_NOISE.match(s)


def imported_modules(code: str) -> list[str]:
    """Every module a cell imports (``import a.b``, ``from c import d``), in order, including
    imports inside functions. Code that doesn't parse imports nothing."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mods.append(node.module)
            mods += [f"{node.module}.{a.name}" for a in node.names if a.name != "*"]
    return list(dict.fromkeys(mods))


def preimport(code: str, on_import: Callable[[str], Any] | None = None) -> list[str]:
    """Import what a cell imports, ahead of running it, so that a slow first import (scikit-learn
    takes seconds) isn't counted against the time limit for runs started by typing. Failures
    are ignored here: the cell reports them when it runs. ``on_import(name)`` is called before
    each new import. Returns the modules newly imported."""
    done = []
    for name in imported_modules(code):
        if name in sys.modules:
            continue
        try:
            if importlib.util.find_spec(name) is None:  # `from m import f`: f isn't a module
                continue
            if on_import is not None:
                on_import(name)
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 - the cell reports real import errors when it runs
            continue
        done.append(name)
    return done


def split_source(code: str) -> list[str]:
    """Split a Python file into cells: by ``# %%`` markers if present, otherwise one cell per
    top-level statement (keeping comments attached). Prelude imports are dropped."""
    lines = code.splitlines()
    if any(ln.lstrip().startswith("# %%") for ln in lines):
        chunks: list[list[str]] = [[]]
        for ln in lines:
            if ln.lstrip().startswith("# %%"):
                chunks.append([ln])
            else:
                chunks[-1].append(ln)
        exported = any(ln.startswith("# Exported from 3odesic.") for ln in chunks[0])
        if exported and chunks[0] and chunks[0][0].startswith("# "):
            chunks[0] = chunks[0][1:]  # the graph's title line
        out = []
        for ch in chunks:
            body = [ln for ln in ch if _keep(ln)]
            text = "\n".join(body).strip("\n")
            if text.strip() and not (len(body) == 1 and body[0].lstrip().startswith("# %%")):
                out.append(text)
        return out
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return [code]
    out = []
    prev_end = 0
    for node in tree.body:
        start = node.lineno - 1
        if getattr(node, "decorator_list", None):
            start = min(d.lineno - 1 for d in node.decorator_list)
        end = node.end_lineno or node.lineno
        seg_start = prev_end
        while seg_start < start and not lines[seg_start].strip():
            seg_start += 1
        text = "\n".join(lines[seg_start:end]).strip("\n")
        prev_end = end
        if text.strip() in _SKIP_IMPORT:
            continue
        out.append(text)
    return out


def _plain_signature(obj: Any) -> str:
    """``(n=1, a=0.0, b=1.0)``: the signature without type annotations or private parameters."""
    sig = inspect.signature(obj)
    params = [p.replace(annotation=inspect.Parameter.empty) for p in sig.parameters.values()
              if not p.name.startswith("_")]
    return str(sig.replace(parameters=params, return_annotation=inspect.Signature.empty))


def _rst_to_text(doc: str) -> str:
    """Docstring markup to the light markdown the app shows: ``x`` and :class:`X` become `x`,
    and ``Example::`` becomes ``Example:`` (the indented block after it stays code)."""
    doc = re.sub(r":(?:class|func|meth|attr|mod):`~?([^`]+)`", r"`\1`", doc)
    doc = doc.replace("``", "`")
    doc = re.sub(r"(\S)::$", r"\1:", doc, flags=re.M)
    return re.sub(r"^[ \t]*::[ \t]*$\n?", "", doc, flags=re.M).strip()


def _own_doc(obj: Any) -> str:
    if isinstance(obj, np.ufunc) or getattr(obj, "__module__", "").startswith("numpy"):
        return ""  # numpy's own docs are written for numpy; the reference has a plain summary
    if inspect.isclass(obj):
        raw = obj.__dict__.get("__doc__")  # not a base class's
        return inspect.cleandoc(raw) if raw else ""
    if inspect.isfunction(obj) or inspect.ismodule(obj) or inspect.isbuiltin(obj) or isinstance(obj, Fn):
        return inspect.getdoc(obj) or ""
    return ""


def _reference_entry(name: str, obj: Any, category: str) -> dict:
    from . import _reference as R

    kind = ("module" if inspect.ismodule(obj) else "class" if inspect.isclass(obj)
            else "function" if callable(obj) else "value")
    sig = R.SIGNATURES.get(name)
    if sig is None:
        sig = ""
        if kind in ("function", "class"):
            try:
                sig = _plain_signature(obj)
            except (TypeError, ValueError):
                sig = "(…)"
    paras = [p for p in _rst_to_text(_own_doc(obj)).split("\n\n") if p.strip()]
    if name in R.SUMMARIES:
        summary, rest = R.SUMMARIES[name], paras
    else:
        summary, rest = (" ".join(paras[0].split()) if paras else ""), paras[1:]
    example = R.EXAMPLES.get(name, [])
    defs: set[str] = set()
    for cell in example:
        try:
            defs |= analyze(cell).defs
        except SyntaxError:
            pass
    entry = {"name": name, "signature": sig, "kind": kind, "category": category, "summary": summary,
             "doc": "\n\n".join(rest), "example": example, "defs": sorted(defs),
             "members": [{"name": m, "doc": d} for m, d in R.MEMBERS.get(name, [])]}
    if kind == "value":
        entry["value"] = _clip_repr(obj)
    return entry


def _clip_repr(v: Any) -> str:
    text = repr(v)
    return text if len(text) <= 80 else text[:79] + "…"


def _reference_object(name: str) -> Any:
    import threo

    obj: Any = threo
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def _constrain_polar(mode: str | None, ox: float, oy: float, x: float, y: float) -> tuple[float, float]:
    """A drag of the point (ox, oy) to (x, y), kept on its line through the origin (``"r"``) or
    on its circle about the origin (``"theta"``)."""
    n = math.hypot(ox, oy)
    if mode == "r" and n > 0:
        t = (x * ox + y * oy) / n
        return t * ox / n, t * oy / n
    if mode == "theta":
        m = math.hypot(x, y)
        return (x * n / m, y * n / m) if m > 0 else (ox, oy)
    return x, y


def api_reference() -> dict:
    """Every public name of threo, by category, with signatures, summaries, docs, examples and
    the properties of its types: the Reference page and autocomplete in 3odesic."""
    from . import _reference as R

    categories, entries = [], []
    for category, blurb, names in R.CATEGORIES:
        categories.append({"name": category, "blurb": blurb})
        entries += [_reference_entry(n, _reference_object(n), category) for n in names]
    return {"categories": categories, "entries": entries}


def api_manifest() -> list[dict]:
    """The reference entries alone (see :func:`api_reference`)."""
    return api_reference()["entries"]


__all__ = ["Kernel", "analyze", "split_source", "api_manifest", "api_reference", "_runtime"]
