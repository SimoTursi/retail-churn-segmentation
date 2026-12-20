PY := .venv/bin/python

# Riproduce tutto: dati puliti, segmenti, modello, offerte, notebook e figure.
all: targets dashboard sql media notebooks test

.PHONY: all setup data eda segments train targets dashboard sql media notebooks test lint

setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

data:
	$(PY) -m src.data

eda: data
	.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda_cleaning.ipynb

segments: data
	$(PY) -m src.segmentation

train: data
	$(PY) -m src.churn

targets: data
	$(PY) -m src.targeting

dashboard: segments targets
	$(PY) -m src.dashboard

sql:
	$(PY) -m src.sql_runner
	$(PY) -m src.cohort_figure

media:
	$(PY) -m src.readme_media

notebooks: segments train
	.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/0*.ipynb

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests
	.venv/bin/ruff format --check src tests
