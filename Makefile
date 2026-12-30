RUN = docker compose run --rm spark

.PHONY: build test download bronze history changes report all dbt smoke airflow airflow-stop test-dag snowflake-load sample label score final-sample label-final
build:    ; docker compose build
test:     ; $(RUN) python -m pytest -q
download: ; $(RUN) python -m ingredient_tracker download
bronze:   ; $(RUN) python -m ingredient_tracker bronze
history:  ; $(RUN) python -m ingredient_tracker history
changes:  ; $(RUN) python -m ingredient_tracker changes
report:   ; $(RUN) python -m ingredient_tracker report
all:      ; $(RUN) sh -c "python -m ingredient_tracker all && dbt build && python -m ingredient_tracker finish"
dbt:      ; $(RUN) dbt build
smoke:    ; $(RUN) python tests/smoke.py

snowflake-load: ; docker compose run --rm snowflake python -m ingredient_tracker.warehouse
airflow:      ; docker compose up -d --build airflow && echo "Airflow: http://localhost:8081 (ready in about 30 seconds)"
airflow-stop: ; docker compose stop airflow
test-dag:     ; docker compose run --rm --no-deps airflow /opt/airflow-venv/bin/python -m pytest -q tests/test_dag.py

sample:   ; $(RUN) python -m ingredient_tracker sample
label:    ; python3 -m ingredient_tracker.label
score:    ; python3 -m ingredient_tracker.evaluate tune
final-sample: ; $(RUN) python -m ingredient_tracker final-sample
label-final:  ; python3 -m ingredient_tracker.label final
