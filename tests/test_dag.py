"""Runs in the Airflow image: make test-dag"""
import pytest

pytest.importorskip("airflow.sdk", reason="Airflow lives in its own image")


@pytest.fixture(scope="module")
def dag():
    from airflow.sdk import DAG
    from dags import ingredient_tracker as module
    return next(v for v in vars(module).values() if isinstance(v, DAG))


def test_steps_run_in_order(dag):
    order, task = [], dag.roots[0]
    while task:
        order.append(task.task_id)
        assert len(task.downstream_list) <= 1
        task = task.downstream_list[0] if task.downstream_list else None
    assert order == ["check", "download", "bronze", "history", "changes", "nutrition", "health", "swaps", "dbt_build", "report", "finish"]
    assert len(order) == len(dag.tasks)
