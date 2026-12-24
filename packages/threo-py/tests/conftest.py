import os

import pytest

os.environ["THREO_AUTOSHOW"] = "0"


@pytest.fixture(autouse=True)
def fresh_runtime():
    """Each test starts with an empty scene and no kernel attached."""
    from threo._runtime import RT, Runtime

    fresh = Runtime()
    for k, v in fresh.__dict__.items():
        setattr(RT, k, v)
    yield
    if RT.kernel is not None:
        RT.kernel.close()
    RT.kernel = None
