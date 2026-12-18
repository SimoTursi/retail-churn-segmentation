PY := .venv/bin/python

.PHONY: setup data eda test lint

setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

data:
	$(PY) -m src.data

eda: data
	.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda_cleaning.ipynb

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests
	.venv/bin/ruff format --check src tests
