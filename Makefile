.PHONY: setup dev api test test-web test-fn parity eval demo-data thresholds audit readme build

setup:
	python -m pip install -r requirements-dev.txt
	cd frontend && npm install

dev:
	python dev.py

api:
	uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

test:
	python -m pytest tests -q

test-web:
	cd frontend && npm test

test-fn:
	node --test tests/node/functions.test.mjs

parity:
	python scripts/parity_check.py

thresholds:
	python scripts/sync_thresholds.py

eval:
	python -m eval.select_thresholds
	python -m eval.baselines
	python -m eval.ablations.ablate
	python -m eval.benchmarks.grounding
	python -m eval.benchmarks.latency
	python -m eval.plots
	python scripts/export_demo.py

demo-data:
	python scripts/export_demo.py

readme:
	python scripts/render_readme.py

audit:
	python scripts/audit_release.py

build:
	cd frontend && npm run typecheck && npm run build
