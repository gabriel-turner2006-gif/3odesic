import base64
import json
import os

import pytest
from test_kernel import Harness, run

import threo
import threo.files
from threo.kernel import Kernel, file_name_ok


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class FileHarness(Harness):
    """A kernel that keeps the graph's files, as in the browser; records the files it reports."""

    def __init__(self):
        super().__init__()
        self.k.close()
        self.files = {}
        self.k = Kernel(self._emit, capture_stdout=True, seed=1, watch_files=True)

    def _emit(self, text, bufs):
        super()._emit(text, bufs)
        self.files.update(json.loads(text).get("files", {}))


def test_file_names():
    assert all(map(file_name_ok, ["iris.csv", "My data (2).txt", "a+b.npz", "x"]))
    assert not any(map(file_name_ok, [".hidden", "../up", "a/b.csv", "", "..", 3]))


def test_files_go_both_ways(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    async def go():
        h = FileHarness()
        await h.sync("rows = len(open('data.csv').read().splitlines())", "other = 1")
        assert h.r("c0")["error"] is not None  # no file yet
        # a file is dropped onto the graph: the cell that names it runs
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"x,y\n1,2\n3,4\n")}})
        assert h.value("rows") == 3 and h.runs("c1") == 1
        assert "data.csv" not in h.files  # not echoed back
        # replacing it re-runs the cell
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"x,y\n1,2\n")}})
        assert h.value("rows") == 2
        # a file a cell writes is reported, so the graph keeps it
        await h.edit("c1", "import numpy as np\nnp.savez('w.npz', a=np.arange(3))\nother = 2")
        assert base64.b64decode(h.files["w.npz"])[:2] == b"PK"
        # and one it deletes is reported as gone
        await h.edit("c1", "import os\nos.remove('w.npz')\nother = 3")
        assert h.files["w.npz"] is None
        # opening a graph on a computer leaves the folder's own files alone
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"changed")}, "keep": True})
        assert open("data.csv").read() == "x,y\n1,2\n"
        await h.k.handle({"type": "files", "files": {"data.csv": None}})
        assert not os.path.exists("data.csv")
        h.k.close()

    run(go())


def test_fetch_downloads_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    calls = []
    monkeypatch.setattr(threo.files, "_download", lambda url: calls.append(url) or b"1,2\n")
    assert threo.fetch("https://example.com/data/my%20data.csv?x=1") == "my data.csv"
    assert threo.fetch("https://example.com/data/my%20data.csv?x=1") == "my data.csv"
    assert len(calls) == 1 and open("my data.csv").read() == "1,2\n"
    threo.fetch("https://example.com/data/my%20data.csv", refresh=True)
    assert len(calls) == 2
    assert threo.fetch("https://example.com/", name="home.html") == "home.html"
    with pytest.raises(ValueError):
        threo.fetch("ftp://example.com/x")
    with pytest.raises(ValueError):
        threo.fetch("https://example.com/x", name="../escape")
