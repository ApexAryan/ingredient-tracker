"""Weekly pipeline: look for a new USDA release and, when there is one, rebuild every table.

USDA publishes about twice a year, so most weeks the first task finds nothing and the rest are
skipped. To rebuild anyway, for example after changing the parser, trigger it with "force" on.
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

    def step(name: str, command: str, minutes: int, retries: int = 1) -> BashOperator:
        return BashOperator(
            task_id=name,
            bash_command=command,
            cwd="/app",
            retries=retries,
            retry_delay=timedelta(minutes=5),
            execution_timeout=timedelta(minutes=minutes),
        )

    (
        # Exits with 99 when nothing is new, which skips everything after it.
        step("check", STEP + " check {{ '--force' if params.force else '' }}", 5, retries=3)
        >> step("download", f"{STEP} download", 60, retries=3)
        >> step("bronze", f"{STEP} bronze", 30)
        >> step("history", f"{STEP} history", 30)
        >> step("changes", f"{STEP} changes", 30)
        >> step("nutrition", f"{STEP} nutrition", 30)
        >> step("health", f"{STEP} health", 30)
        >> step("swaps", f"{STEP} swaps", 30)
        >> step("dbt_build", "/usr/local/bin/dbt build", 15)
        >> step("report", f"{STEP} report", 15)
        # Only a run that got this far counts, so a failed release is tried again next week.
        >> step("finish", f"{STEP} finish", 5)
    )
