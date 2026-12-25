import asyncio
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
        self.too_big = []
        self.k = Kernel(self._emit, capture_stdout=True, seed=1, watch_files=True)

    def _emit(self, text, bufs):
        super()._emit(text, bufs)
        msg = json.loads(text)
        self.files.update(msg.get("files", {}))
        self.too_big += msg.get("filesTooBig", [])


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


def test_a_file_that_grows_too_big_leaves_the_graph(tmp_path, monkeypatch):
    import threo.kernel

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(threo.kernel, "MAX_FILE_BYTES", 100)

    async def go():
        h = FileHarness()
        await h.sync("n = 10", "open('log.bin', 'wb').write(b'x' * n)")
        assert h.files["log.bin"] == b64(b"x" * 10)
        await h.edit("c0", "n = 500")  # too big now: the graph lets go of its old copy, and says so
        assert h.files["log.bin"] is None and h.too_big == ["log.bin"]
        assert os.path.getsize("log.bin") == 500  # still there for the cells
        await asyncio.sleep(1.1)
        await h.edit("c0", "n = 600")
        assert h.too_big == ["log.bin"]  # once
        h.k.close()

    run(go())


def test_opening_a_graph_runs_only_its_own_cells_on_its_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    async def go():
        h = FileHarness()
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"a\n1\n")}})
        await h.sync("old = open('data.csv').read()\nopen('out.txt', 'w').write(old)")
        assert h.value("old") == "a\n1\n"
        # another graph is opened: its files first, held back for its cells
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"b\n2\n3\n")}, "defer": True})
        assert h.runs("c0") == 1 and open("out.txt").read() == "a\n1\n"  # the old cell didn't run
        await h.sync("rows = len(open('data.csv').read().splitlines())", ids=["n0"], origin="load")
        assert h.value("rows") == 3
        # the same graph again, with only its file changed: the cell that reads it still runs
        await h.k.handle({"type": "files", "files": {"data.csv": b64(b"b\n")}, "defer": True})
        await h.sync("rows = len(open('data.csv').read().splitlines())", ids=["n0"], origin="load")
        assert h.value("rows") == 1 and h.runs("n0") == 2
        h.k.close()

    run(go())


def test_a_big_file_comes_in_pieces(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = bytes(range(256)) * 40

    async def go():
        h = FileHarness()
        await h.sync("size = len(open('big.bin', 'rb').read())", "other = 1")
        pieces = [data[i : i + 3000] for i in range(0, len(data), 3000)]
        for i, p in enumerate(pieces):
            more = i < len(pieces) - 1
            await h.k.handle({"type": "files", "files": {"big.bin": b64(p)}, "append": i > 0, "more": more})
            if more:
                assert h.runs("c0") == 1  # cells wait for the last piece
        assert open("big.bin", "rb").read() == data and h.value("size") == len(data) and h.runs("c0") == 2
        # a file kept as it was (opening a graph with the threo command) keeps all its pieces out
        await h.k.handle({"type": "files", "files": {"big.bin": b64(b"new")}, "keep": True, "more": True})
        await h.k.handle({"type": "files", "files": {"big.bin": b64(b"er")}, "keep": True, "append": True})
        assert open("big.bin", "rb").read() == data
        h.k.close()

    run(go())
