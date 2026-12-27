import asyncio
import re

import pytest
from test_kernel import Harness, run

import threo
from threo import _reference as R
from threo import nn
from threo.kernel import api_reference

LISTED = [n for _, _, names in R.CATEGORIES for n in names]
ENTRIES = {e["name"]: e for e in api_reference()["entries"]}


def test_every_public_name_is_in_the_reference_once():
    public = set(threo.__all__) | {f"nn.{n}" for n in nn.__all__} | {"nn", "min", "max", "round", "abs"}
    assert sorted(n for n in LISTED if LISTED.count(n) > 1) == []
    assert set(LISTED) == public
    assert set(R.EXAMPLES) == public  # and every name has an example
    assert set(R.SUMMARIES) <= public and set(R.SIGNATURES) <= public and set(R.MEMBERS) <= public


def test_entries_read_plainly():
    for name, e in ENTRIES.items():
        assert e["summary"], name
        assert "out=None" not in e["signature"] and "_parent" not in e["signature"], name
        assert "``" not in e["summary"] + e["doc"] and ":class:" not in e["doc"], name
        assert "Mixin" not in e["summary"] + e["doc"], name  # no docs inherited from internals
    assert ENTRIES["sin"]["signature"] == "(x)" and ENTRIES["sin"]["doc"] == ""
    assert ENTRIES["pi"]["kind"] == "value" and ENTRIES["pi"]["value"].startswith("3.14159")
    assert ENTRIES["Point"]["kind"] == "class" and ENTRIES["nn"]["kind"] == "module"
    assert ENTRIES["regress"]["defs"] == ["X", "Y", "fit"]
    assert [c["name"] for c in api_reference()["categories"]][0] == "Random"


SAMPLES = {
    "Point": lambda: threo.point(1, 2),
    "PointArray": lambda: threo.pointarray([(0, 0), (1, 1)]),
    "Segment": lambda: threo.segment((0, 0), (1, 1)),
    "Line": lambda: threo.line((0, 0), (1, 1)),
    "Ray": lambda: threo.ray((0, 0), (1, 1)),
    "Vector": lambda: threo.vector((0, 0), (1, 1)),
    "Polygon": lambda: threo.polygon((0, 0), (1, 0), (0, 1)),
    "Circle": lambda: threo.circle((0, 0), 1),
    "Distribution": lambda: threo.normaldist(),
    "Fit": lambda: threo.linreg([1, 2, 3], [2, 4, 7]),
    "Plot": lambda: threo.plot(threo.point(0, 0)),
    "Slider": lambda: threo.slider(0, 1),
    "State": lambda: threo.state(1),
    "Button": lambda: threo.button("b", lambda: None),
    "Fn": lambda: threo.fn(lambda x: x),
    "nn.Module": lambda: nn.MLP([1, 1]),
    "nn.Adam": lambda: nn.Adam(nn.MLP([1, 1])),
    "nn.SGD": lambda: nn.SGD(nn.MLP([1, 1])),
    "nn.Training": lambda: nn.fit(nn.MLP([1, 1]), [0.0, 1.0], [0.0, 1.0], epochs=1),
    "nn.Tensor": lambda: nn.tensor([1.0]),
    "Ink": lambda: threo.ink([[(0, 0), (1, 1)]]),
    "Image": lambda: threo.image([[0.0, 1.0]]),
    "Model": lambda: threo.model("letters"),
}


@pytest.mark.parametrize("type_name", sorted(R.MEMBERS))
def test_listed_members_exist(type_name):
    obj = SAMPLES[type_name]()
    for member, doc in R.MEMBERS[type_name]:
        attr = R.MEMBER_ATTRS.get(type_name, {}).get(member) or re.match(r"\.?(\w+)", member).group(1)
        assert hasattr(obj, attr) or hasattr(type(obj), attr), f"{type_name}.{member}"
        assert doc.endswith("."), f"{type_name}.{member}"
    threo.clear()


@pytest.fixture(autouse=True)
def _no_network(monkeypatch, tmp_path):
    # examples write files where they run, and threo.fetch's doesn't go online in tests
    import threo.files

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(threo.files, "_download", lambda url: b"sepal_length,species\n5.1,setosa\n")


@pytest.mark.parametrize("name", LISTED)
def test_every_example_runs(name):
    cells = R.EXAMPLES[name]

    async def go():
        h = Harness()
        await h.sync(*cells, origin="explicit")
        await asyncio.sleep(0.02)  # let loops and async cells take a step
        for i in range(len(cells)):
            r = h.r(f"c{i}")
            assert r["error"] is None, (name, i, r["error"])
            assert r["callbackError"] is None, (name, i, r["callbackError"])
        h.k.close()

    run(go())


def test_examples_follow_the_renaming_convention():
    # assignments have spaces around "=", keyword arguments don't (the app relies on it when it
    # renames an example's names that clash with the graph's)
    for name, cells in R.EXAMPLES.items():
        for code in cells:
            for d in ENTRIES[name]["defs"]:
                assert not re.search(rf"(?<![.\w]){d}=(?!=)", code), (name, d)
