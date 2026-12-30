import pytest


@pytest.fixture(scope="session")
def spark():
    # Imported here so the Airflow test can run where Spark is not installed.
    from ingredient_tracker.spark import get_spark

    s = get_spark(shuffle_partitions=2)
    yield s
    s.stop()
