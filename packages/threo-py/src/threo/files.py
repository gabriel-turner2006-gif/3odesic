"""Files a graph keeps: ``threo.fetch`` downloads one.

In the app, files dropped onto the graph (or added from the ☰ menu) sit in the working folder,
so cells open them by name like any file: ``open("notes.txt")``, ``pd.read_csv("data.csv")``,
``np.load("weights.npz")``. On the website the graph keeps them, along with any file a cell
writes (``net.save("model.npz")``), so they are there next time and in a saved ``.3o.json``.
With the ``threo`` command they are files in the folder.
"""

from __future__ import annotations

import os
import re
import sys
import urllib.parse


def fetch(url: str, name: str | None = None, *, refresh: bool = False) -> str:
    """Download ``url`` into the graph's files and return the file's name, to open like any file::

        iris = pd.read_csv(threo.fetch("https://example.com/iris.csv"))

    It downloads once: after that the file is part of the graph (and works offline).
    ``refresh=True`` downloads it again. ``name`` chooses the file's name.
    """
    from .kernel import file_name_ok

    if not re.match(r"https?://", str(url)):
        raise ValueError(f"fetch needs a web address starting with https:// (got {url!r})")
    name = name or _name_from(url)
    if not file_name_ok(name):
        raise ValueError(f"{name!r} can't be a file name: use letters, digits, spaces and . _ - ( ) +")
    if os.path.exists(name) and not refresh:
        return name
    data = _download(url)
    with open(name, "wb") as f:
        f.write(data)
    return name


def _name_from(url: str) -> str:
    path = urllib.parse.urlparse(url).path
    last = urllib.parse.unquote(path.rstrip("/").rsplit("/", 1)[-1])
    clean = re.sub(r"[^A-Za-z0-9_ .()+-]", "_", last).lstrip("._ ")[:100]
    return clean or "download"


def _download(url: str) -> bytes:
    if sys.platform == "emscripten":
        return _download_in_browser(url)
    import ssl
    import urllib.request

    try:
        import certifi

        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = None
    req = urllib.request.Request(url, headers={"User-Agent": "threo"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=context) as r:
            return r.read()
    except Exception as e:  # noqa: BLE001
        raise ConnectionError(f"couldn't download {url}: {e}") from None


def _download_in_browser(url: str) -> bytes:
    from js import XMLHttpRequest  # type: ignore[import-not-found]

    req = XMLHttpRequest.new()
    req.open("GET", url, False)  # Python waits for it (this runs in a worker, where that's allowed)
    req.responseType = "arraybuffer"
    try:
        req.send(None)
    except Exception:  # noqa: BLE001
        raise ConnectionError(
            f"couldn't download {url}. The site may not let web pages download its files; download "
            "it yourself and drop it onto the graph instead.") from None
    if not 200 <= req.status < 300:
        raise ConnectionError(f"couldn't download {url} (the site answered {req.status})")
    return bytes(req.response.to_py())
