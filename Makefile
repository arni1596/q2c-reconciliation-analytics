PYTHON ?= python3

.PHONY: pipeline test validate build dev

pipeline:
	$(PYTHON) pipeline.py

test:
	$(PYTHON) -m pytest -q

validate: pipeline
	$(PYTHON) scripts/validate_report.py

build: pipeline
	cd reports && npm run sources && npm run validate && npm run build

dev: pipeline
	cd reports && npm run sources && npm run dev
