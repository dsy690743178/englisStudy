import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from els_harness import App  # noqa: E402


@pytest.fixture(scope="session")
def app():
    """One harness process for the whole session: it loads the real index.html."""
    handle = App()
    yield handle
    handle.close()
