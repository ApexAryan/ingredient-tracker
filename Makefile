RUN = docker compose run --rm spark

.PHONY: build test download bronze history changes report all dbt smoke sample label score final-sample label-final
build:    ; docker compose build
test:     ; $(RUN) python -m pytest -q
download: ; $(RUN) python -m ingredient_tracker download
bronze:   ; $(RUN) python -m ingredient_tracker bronze
history:  ; $(RUN) python -m ingredient_tracker history
changes:  ; $(RUN) python -m ingredient_tracker changes
report:   ; $(RUN) python -m ingredient_tracker report
all:      ; $(RUN) sh -c "python -m ingredient_tracker all && dbt build"
dbt:      ; $(RUN) dbt build
smoke:    ; $(RUN) python tests/smoke.py

sample:   ; $(RUN) python -m ingredient_tracker sample
label:    ; python3 -m ingredient_tracker.label
score:    ; python3 -m ingredient_tracker.evaluate tune
final-sample: ; $(RUN) python -m ingredient_tracker final-sample
label-final:  ; python3 -m ingredient_tracker.label final
