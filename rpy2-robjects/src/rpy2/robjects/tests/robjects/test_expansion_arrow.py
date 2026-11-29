import pytest

rpy2_arrow = pytest.importorskip(
    'rpy_arrow',
    reason='Rpy2 expansion rpy2-arrow is required.'
)


def test_rpy2_arrow():
    r = pytest.main(['--pyargs', 'rpy2_arrow.tests'])
    assert r == 0
