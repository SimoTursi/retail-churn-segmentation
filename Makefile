PY := .venv/bin/python

.PHONY: setup data eda segments churn train targets notebooks test lint

setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

data:
	$(PY) -m src.data

eda: data
	.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda_cleaning.ipynb

segments: data
	$(PY) -m src.segmentation

churn: data
	$(PY) -m src.churn

train: data
	$(PY) -m src.churn

targets: data
	$(PY) -m src.targeting

notebooks: segments
	.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/0*.ipynb

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests
	.venv/bin/ruff format --check src tests
