RUN = docker compose run --rm spark

.PHONY: build test download bronze records history changes nutrition health swaps report all update dbt guard smoke airflow airflow-stop test-dag state search-test site site-publish smartlabel site-open site-test recalls recalls-publish photos snowflake snowflake-load snowflake-dbt snowflake-compare sample label score final-sample label-final
build:    ; docker compose build
test:     ; $(RUN) python -m pytest -q
download: ; $(RUN) python -m ingredient_tracker download
bronze:   ; $(RUN) python -m ingredient_tracker bronze
records:  ; $(RUN) python -m ingredient_tracker records
history:  ; $(RUN) python -m ingredient_tracker history
changes:  ; $(RUN) python -m ingredient_tracker changes
nutrition: ; $(RUN) python -m ingredient_tracker nutrition
health:   ; $(RUN) python -m ingredient_tracker health
swaps:    ; $(RUN) python -m ingredient_tracker swaps
report:   ; $(RUN) python -m ingredient_tracker report
all:      ; $(RUN) sh -c "python -m ingredient_tracker all && dbt build && python -m ingredient_tracker finish"
update:   ; $(RUN) sh -c "python -m ingredient_tracker check; c=\$$?; [ \$$c = 99 ] && exit 0; [ \$$c = 0 ] && python -m ingredient_tracker update && dbt build && python -m ingredient_tracker.smartlabel refresh && python -m ingredient_tracker finish"
dbt:      ; $(RUN) dbt build
smoke:    ; $(RUN) python tests/smoke.py

guard:     ; $(RUN) python -m ingredient_tracker.guard
state:     ; ./state.sh get

site-test: ; node --test tests/*.test.mjs
search-test: ; $(RUN) python -c "import duckdb, json; json.dump([b for b, in duckdb.sql(\"select barcode from read_parquet('data/silver/products/*.parquet') where food_service\").fetchall()], open('data/food_service.json', 'w'))" && node tests/search/run.mjs -v
site:      ; $(RUN) python -m ingredient_tracker.site && node ingredient_tracker/pages.mjs
site-publish: ; ./publish_site.sh
smartlabel: ; $(RUN) sh -c "python -m ingredient_tracker.smartlabel collect && python -m ingredient_tracker.smartlabel compare"
recalls:   ; python3 -m ingredient_tracker.recalls site/data/recalls site/data/recalls
recalls-publish: ; ./publish_recalls.sh site/data/recalls "$$(git remote get-url origin)"
photos:    ; $(RUN) sh -c "python -m ingredient_tracker.photos openfoodfacts && python -m ingredient_tracker.photos smartlabel"
site-open: ; python3 -m ingredient_tracker.serve

snowflake:         snowflake-load snowflake-dbt snowflake-compare
snowflake-load: ; docker compose run --rm snowflake python -m ingredient_tracker.warehouse
snowflake-dbt:     ; docker compose run --rm snowflake dbt build --target snowflake
snowflake-compare: ; docker compose run --rm snowflake python -m ingredient_tracker.compare
airflow:      ; docker compose up -d --build airflow && echo "Airflow: http://localhost:8081 (ready in about 30 seconds)"
airflow-stop: ; docker compose stop airflow
test-dag:     ; docker compose run --rm --no-deps airflow /opt/airflow-venv/bin/python -m pytest -q tests/test_dag.py

sample:   ; $(RUN) python -m ingredient_tracker sample
label:    ; python3 -m ingredient_tracker.label
score:    ; python3 -m ingredient_tracker.evaluate tune
final-sample: ; $(RUN) python -m ingredient_tracker final-sample
label-final:  ; python3 -m ingredient_tracker.label final
