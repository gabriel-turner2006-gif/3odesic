"""Where plots go when threo runs outside 3odesic.

* Jupyter / IPython kernels: the graph is displayed inline after each cell that plots.
* Scripts: the graph opens in a browser tab when the script ends (unless ``threo.show()`` was
  called, or ``THREO_AUTOSHOW=0``).
* Interactive REPL: call ``threo.show()``.
"""

from __future__ import annotations

import atexit
import os
import sys

from .._runtime import RT

_atexit_registered = False
_jupyter_hooked = False


def environment() -> str:
    if RT.kernel is not None:
        return "3odesic"
    if "pyodide" in sys.modules or sys.platform == "emscripten":
        return "pyodide"
    ip = _ipython()
    if ip is not None and type(ip).__name__ == "ZMQInteractiveShell":
        return "jupyter"
    if hasattr(sys, "ps1") or sys.flags.interactive or ip is not None:
        return "repl"
    return "script"


def _ipython():
    mod = sys.modules.get("IPython")
    if mod is None:
        return None
    try:
        return mod.get_ipython()
    except Exception:  # noqa: BLE001
        return None


def autoshow_enabled() -> bool:
    return os.environ.get("THREO_AUTOSHOW", "1").strip().lower() not in ("0", "false", "no", "off")


def note_plot() -> None:
    """Called whenever something is plotted outside 3odesic."""
    global _atexit_registered, _jupyter_hooked
    RT.shown = False
    env = environment()
    if env == "script" and not _atexit_registered:
        atexit.register(_show_at_exit)
        _atexit_registered = True
    elif env == "jupyter" and not _jupyter_hooked:
        ip = _ipython()
        if ip is not None:
            ip.events.register("post_run_cell", _jupyter_post_run)
            _jupyter_hooked = True


def _show_at_exit() -> None:
    if RT.shown or not RT.scene.has_unshown() or not autoshow_enabled():
        return
    try:
        from ..plotting import show as threo_show

        path = threo_show()
        print(f"threo: graph opened in your browser ({path})", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print(f"threo: could not open the graph: {e}", file=sys.stderr)


def _jupyter_post_run(*_args) -> None:
    if RT.shown or not RT.scene.has_unshown() or not autoshow_enabled():
        return
    from ..plotting import show as threo_show

    threo_show()


def show(path: str | None = None, open_browser: bool = True):
    env = environment()
    if env == "jupyter":
        from .jupyter import display_scene

        display_scene()
        return None
    from .html import write_and_open

    return write_and_open(path=path, open_browser=open_browser)
