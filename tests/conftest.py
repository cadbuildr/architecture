"""Silence foundation's pydantic deprecation noise (not this library's), and
skip the OpenSees-backed tests where openseespy can't install (its wheels
need Python 3.12+)."""

from importlib.util import find_spec

import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "filterwarnings",
        "ignore:Accessing the 'model_fields' attribute:DeprecationWarning",
    )
    config.addinivalue_line(
        "markers", "opensees: needs openseespy (Python 3.12+) for the static solve"
    )


def pytest_collection_modifyitems(config, items):
    if find_spec("openseespy") is not None:
        return
    skip = pytest.mark.skip(reason="openseespy is not installed (its wheels need Python 3.12+)")
    for item in items:
        if "opensees" in item.keywords:
            item.add_marker(skip)
