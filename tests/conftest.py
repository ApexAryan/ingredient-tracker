import pytest

from ingredient_tracker.spark import get_spark


@pytest.fixture(scope="session")
def spark():
    s = get_spark(shuffle_partitions=2)
    yield s
    s.stop()
