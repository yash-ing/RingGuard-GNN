from ringguard import __version__
from ringguard.settings import seed_all
import numpy as np


def test_seed():
    seed_all(42)
    a = np.random.random(5)
    seed_all(42)
    assert np.array_equal(a, np.random.random(5))
    assert __version__
