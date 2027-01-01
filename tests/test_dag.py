"""Runs in the Airflow image: make test-dag"""
import pytest

pytest.importorskip("airflow.sdk", reason="Airflow lives in its own image")


@pytest.fixture(scope="module")
def dag():
    from airflow.sdk import DAG
    from dags import ingredient_tracker as module
    return next(v for v in vars(module).values() if isinstance(v, DAG))


def test_steps_run_in_order(dag):
    after = {t.task_id: {d.task_id for d in t.downstream_list} for t in dag.tasks}
    assert after == {
        "check": {"download", "merge"}, "download": {"bronze"}, "bronze": {"records"}, "records": {"history"}, "merge": {"history"},
        "history": {"changes"}, "changes": {"nutrition"}, "nutrition": {"health"}, "health": {"swaps"}, "swaps": {"dbt_build"},
        "dbt_build": {"report"}, "report": {"finish"}, "finish": set()}


def test_either_branch_is_enough(dag):
    assert dag.get_task("history").trigger_rule == "none_failed_min_one_success"
