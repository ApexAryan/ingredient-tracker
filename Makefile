RUN = docker compose run --rm spark

.PHONY: build test download bronze history report all
build:    ; docker compose build
test:     ; $(RUN) python -m pytest -q
download: ; $(RUN) python -m ingredient_tracker download
bronze:   ; $(RUN) python -m ingredient_tracker bronze
history:  ; $(RUN) python -m ingredient_tracker history
report:   ; $(RUN) python -m ingredient_tracker report
all:      ; $(RUN) python -m ingredient_tracker all
