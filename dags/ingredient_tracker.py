"""Weekly pipeline: look for new USDA records and bring every table up to date.

USDA adds records about once a month, so most weeks the first task finds nothing and the rest are skipped. New records
from the API are merged into the tables. About twice a year there is a new full release, and then every table is loaded
from scratch. To do that anyway, trigger it with "force" on.
"""
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

STEP = "/usr/local/bin/python -m ingredient_tracker"

with DAG(
    dag_id="ingredient_tracker",
    description="Load USDA releases, find ingredient changes and build the dbt tables",
    schedule="0 9 * * 1",  # Mondays 09:00 UTC
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,  # Every run writes the same tables.
    is_paused_upon_creation=False,
    params={"force": Param(False, type="boolean", description="Rebuild even when nothing is new")},
    doc_md=__doc__,
) as dag:

    def step(name: str, command: str, minutes: int, retries: int = 1, **more) -> BashOperator:
        return BashOperator(
            task_id=name,
            bash_command=command,
            cwd="/app",
            retries=retries,
            retry_delay=timedelta(minutes=5),
            execution_timeout=timedelta(minutes=minutes),
            **more,
        )

    force = "{{ '--force' if params.force else '' }}"
    # Exits with 99 when nothing is new, which skips everything after it. So do the first step of the branch that isn't needed.
    check = step("check", f"{STEP} check {force}", 10, retries=3)
    full = step("download", f"{STEP} download --only-new {force}", 60, retries=3)
    loaded = full >> step("bronze", f"{STEP} bronze", 30) >> step("records", f"{STEP} records", 40)
    merged = step("merge", f"{STEP} merge {force}", 20)
    check >> [full, merged]
    (
        [loaded, merged]
        >> step("history", f"{STEP} history", 30, trigger_rule="none_failed_min_one_success")
        >> step("changes", f"{STEP} changes", 30)
        >> step("nutrition", f"{STEP} nutrition", 30)
        >> step("health", f"{STEP} health", 30)
        >> step("swaps", f"{STEP} swaps", 30)
        >> step("dbt_build", "/usr/local/bin/dbt build", 15)
        >> step("report", f"{STEP} report", 15)
        # Only a run that got this far counts, so one that failed is tried again next week.
        >> step("finish", f"{STEP} finish", 5)
    )
