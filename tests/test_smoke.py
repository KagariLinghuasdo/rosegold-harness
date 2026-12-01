"""Repository bootstrap smoke test.

Verifies package import layout and pytest/CI wiring before Phase 3 implementation.
"""

import rsg


def test_package_exposes_version() -> None:
    assert isinstance(rsg.__version__, str)
    assert rsg.__version__ != ""
