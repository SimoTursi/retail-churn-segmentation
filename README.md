<p align="center">
  <img src="docs/assets/banner.svg" alt="Of 4,250 active customers, 64 get a strong offer, 990 a light offer and 3,196 no action. Cost £12,460, expected net return £8,441." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-257de0?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/SQL-DuckDB-f2a600?logo=duckdb&logoColor=white" alt="SQL with DuckDB">
  <img src="https://img.shields.io/badge/Power_BI-dashboard-f47230" alt="Power BI dashboard">
  <img src="https://img.shields.io/badge/ML-scikit--learn_%7C_XGBoost-00b894?logo=scikitlearn&logoColor=white" alt="scikit-learn and XGBoost">
  <img src="https://img.shields.io/badge/tests-pytest-3b4d66?logo=pytest&logoColor=white" alt="Tested with pytest">
</p>

# Customer retention: who should get an offer?

A CRM team has a limited budget for retention offers. This project takes two years of raw transactions from a UK online gift retailer and answers: **which customers should get an offer, which one, and what return to expect?**

Machine learning estimates who is likely to leave and what each customer is worth. Python runs the analysis, SQL rebuilds and cross-checks the pipeline, and Power BI puts the decision in the hands of the CRM team.

**Contents:** [Answer](#the-answer) · [Skills](#skills-shown-here) · [Findings](#what-the-data-says) · [Pipeline](#how-it-works) · [Machine learning](#machine-learning) · [SQL](#sql-the-pipeline-in-duckdb) · [Power BI](#power-bi-the-dashboard) · [Limitations](#limitations) · [Next](#what-i-would-build-next) · [Run it](#run-it)

## The answer

As of 10 December 2011 there are 4,250 active customers. If a strong offer wins back 20% of the customers who would leave, and the margin is 30%:

| Action | Customers | Cost | Expected net return |
| --- | ---: | ---: | ---: |
| **Strong offer:** voucher, £40 each | 64 | £2,560 | £3,540 |
| **Light offer:** personal email + free shipping, £10 each | 990 | £9,900 | £4,901 |
| **No action** | 3,196 | – | – |
| **Total** | **1,054 contacted** | **£12,460** | **£8,441** |

1. **Start with 225 customers.** They are worth contacting even if offers work half as well as assumed.
2. **Focus on "slipping" customers**, who used to order often but stopped about six months ago. They bring £4,301 of the expected return, the largest share.
3. **Do not chase everyone at risk.** Many likely churners spend too little to cover the cost of an offer.
4. **Keep a random control group.** The share of customers an offer wins back is not in the data, and the result depends on it:

<p align="center">
  <img src="reports/figures/24_targeting_animation.gif" alt="Animated scatter plot: as the recovery rate rises from 10% to 30%, the customers worth contacting grow from 225 to 2,029 and the expected net return from £1.4k to £22.0k." width="85%">
</p>

> [!IMPORTANT]
> If the true rate is 10%, sending the full campaign of 1,054 offers would lose about £2,000. That is why the recommendation starts small and measures first.

Read more: [one-page summary for non-technical readers](docs/business_summary.md) · [full customer list](reports/retention_targets.csv)

## Skills shown here

| | What I did | Where to look |
| --- | --- | --- |
| **Machine learning** | Churn classification (logistic regression, XGBoost), K-means clustering, probabilistic customer value (BG/NBD + Gamma-Gamma). Validation over time, calibration checks, SHAP | [Machine learning](#machine-learning) · [`churn.py`](src/churn.py) · [`clv.py`](src/clv.py) |
| **Python** | Cleaned 1.07M rows and built a reproducible pipeline with pandas and scikit-learn. Logic in tested modules, not in notebooks | [`src/`](src/) · [`tests/`](tests/) · [`notebooks/`](notebooks/) |
| **SQL** | Six queries with CTEs, window functions, cohort analysis, anti-joins and self-joins. Automated tests compare each one with pandas | [`sql/`](sql/) · [`test_sql.py`](tests/test_sql.py) |
| **Power BI** | Star schema, DAX measures with time intelligence, drill-through, and a what-if simulator for the campaign | [`retail_churn.pbix`](dashboard/retail_churn.pbix) · [screenshots](#power-bi-the-dashboard) |
| **Business** | Turned a probability into a decision with costs, scenarios and stated limits | [The answer](#the-answer) |

## What the data says

### A few customers carry the business

The top 20% of customers generate 77% of revenue, and the top 1% alone 31%. K-means on recency, frequency and spend separates four groups:

![Profile of the four customer segments](reports/figures/11_cluster_profiles.png)

| Segment | Customers | Revenue | What it means for the CRM team |
| --- | ---: | ---: | --- |
| **Best customers** | 20% | 74% | Protect them: losing one is expensive |
| **Slipping** | 25% | 16% | Best target for offers: valuable, but fading |
| **Recent, occasional** | 22% | 6% | Bought recently, low spend so far |
| **Lost** | 34% | 4% | Rarely worth the cost of an offer |

### "Churn" has to be defined, because nobody cancels a subscription

90% of repeat purchases happen within 148 days. A customer therefore counts as churned after **150 days without buying**. This means inactive, not lost forever: in a check on 2010 data, almost half came back later.

### Targeting value beats targeting risk

I tested two rules on July 2011, where the real outcome is known. Each contacts 1,707 customers with the same £22,110 budget, assuming a 20% recovery rate:

| Rule | Contacted customers who really churned | Net result |
| --- | ---: | ---: |
| Contact who has not bought for the longest | 65% | about −£3,200 |
| **Contact by expected value** | 33% | **about +£11,700** |

The expected-value rule finds fewer churners, but the ones it finds are worth more. At a 10% recovery rate both rules lose money.

## How it works

```mermaid
flowchart LR
    A[("Raw CSV<br/>1.07M rows")] --> B["Clean<br/>770k sales"]
    B --> C["RFM +<br/>K-means"]
    B --> D["Churn<br/>model"]
    B --> E["Customer<br/>value"]
    C --> F{{"Expected value<br/>per customer"}}
    D --> F
    E --> F
    F --> G["Target list"]
    G --> H["Power BI"]
    B -. "same logic, cross-checked" .- S["SQL<br/>DuckDB"]
    S -.- G
```

The decision rule is one line:

> **expected value = P(churn) × customer value × margin × recovery rate − offer cost**

Each customer gets the offer with the highest expected value, or none if both lose money.

| Step | Method | Result |
| --- | --- | --- |
| [1. Cleaning](notebooks/01_eda_cleaning.ipynb) | Duplicates, returns, cancelled orders, non-product codes | 1,067,371 → 770,416 rows |
| [2. Segmentation](notebooks/02_rfm_segmentation.ipynb) | RFM scores, then K-means (k = 4) | Silhouette 0.37, stability (ARI) 0.98 |
| [3. Churn model](notebooks/03_churn_model.ipynb) | Logistic regression vs XGBoost vs a simple rule | ROC-AUC 0.78 vs 0.73 for the rule |
| [4. Customer value](notebooks/04_clv_and_targeting.ipynb) | BG/NBD + Gamma-Gamma vs last year's spend | Mean error £1,270 vs £1,074 |
| [5. Targeting](notebooks/04_clv_and_targeting.ipynb) | Expected value with 10/20/30% scenarios | 1,054 customers, £8,441 |

## Machine learning

Three models feed the decision. Each one is compared with a simpler alternative, because a complex model has to earn its place.

| Task | Models compared | Chosen |
| --- | --- | --- |
| Who is likely to leave? | Recency rule, logistic regression, XGBoost | Logistic regression |
| How much is a customer worth? | Last year's spend, BG/NBD + Gamma-Gamma | Last year's spend |
| Which groups exist? | K-means with k from 2 to 8, RFM rules | K-means, k = 4 |

### Churn model

| Test period: July 2011, 4,309 customers | ROC-AUC | PR-AUC | Lift in top 20% |
| --- | ---: | ---: | ---: |
| Simple rule: days since last purchase | 0.73 | 0.66 | 1.58 |
| **Logistic regression (chosen)** | **0.78** | **0.71** | **1.67** |
| XGBoost | 0.78 | 0.70 | 1.62 |

<p align="center">
  <img src="reports/figures/17_cumulative_gains.png" alt="Cumulative gains: the models beat the recency rule, but only slightly in the top 20%" width="70%">
</p>

The gain is real, but small where it matters: in the top 20%, 75% of the customers picked by the model churn, against 71% with the simple rule. XGBoost did not beat logistic regression on validation or on test, so I kept the simpler model.

### What drives the prediction

Mean absolute SHAP value of the five strongest features, out of twelve:

| Feature | Importance | Effect on churn risk |
| --- | ---: | --- |
| Orders in the last 90 days | 0.30 | More orders, lower risk |
| Orders in the 90 days before | 0.27 | More orders, lower risk |
| Total orders | 0.18 | More orders, lower risk |
| Days since last purchase | 0.17 | More days, higher risk |
| Days since first purchase | 0.13 | Longer history, lower risk |

Recent activity matters most: a good customer who stops ordering is at risk, whatever their history.

### How the models are validated

<details open>
<summary><b>No data leakage</b></summary>

- Features use only data before the cutoff date. Labels look only at the 150 days after it.
- The split is by time, never random. The model trains on eight monthly snapshots of the customer base (29,931 rows), whose labels all end before the test period starts.
- The model was chosen on a separate validation period (February 2011 cutoff), not on the test period.
- A unit test changes all future sales and checks that the features stay the same.

</details>

<details>
<summary><b>Calibration: can the probabilities be trusted?</b></summary>

The decision rule multiplies the probability by money, so it has to be realistic and not just well ranked. On the test period the model predicts 48% churn on average, against 45% observed. The Brier score is 0.191, against 0.247 when always predicting the average.

</details>

<details>
<summary><b>Customer value: why the probabilistic model lost</b></summary>

Both methods were tested on the 12 months after the end of 2010. BG/NBD + Gamma-Gamma had a mean error of £1,270 per customer, against £1,074 for "next year = last year", and it also ranked customers less well (Spearman 0.58 against 0.62). It overestimated low-value customers most: £434 predicted on average for the lowest fifth, £176 observed. A plausible reason is that these models assume regular retail purchases, while many customers here look like resellers with large, irregular orders.

</details>

<details>
<summary><b>Clustering: why four groups</b></summary>

K-means runs on log-scaled, standardised recency, frequency and spend. Two groups had the highest silhouette score, but they only split good customers from lost ones. Four groups had the second highest (0.37), stayed stable on random 80% subsamples (ARI 0.98), and each one suggests a different action.

</details>

## SQL: the pipeline in DuckDB

| Query | Business question | Techniques |
| --- | --- | --- |
| [`01_clean_sales`](sql/01_clean_sales.sql) | Which rows are real sales? | CTEs, `CASE`, anti-join, `ROW_NUMBER` |
| [`02_monthly_kpis`](sql/02_monthly_kpis.sql) | How is the business trending? | `DATE_TRUNC`, `LAG` |
| [`03_rfm`](sql/03_rfm.sql) | Who are the best customers? | `RANK`, window aggregates |
| [`04_cohort_retention`](sql/04_cohort_retention.sql) | Do new customers come back? | `MIN() OVER`, self-join, pivot |
| [`05_churn_labels`](sql/05_churn_labels.sql) | Who stopped buying? | `LEFT JOIN`, `COALESCE`, `HAVING` |
| [`06_retention_targets`](sql/06_retention_targets.sql) | Who should we contact first? | `CROSS JOIN`, `QUALIFY` |

Churn probabilities and customer value come from the Python models. SQL recomputes the offer decision from them.

**Example: choosing the best offer for each customer**

```sql
SELECT *
FROM customer_offers            -- one row per customer and possible action
QUALIFY row_number() OVER (
    PARTITION BY customer_id
    ORDER BY expected_return DESC, (cost = 0) DESC, cost DESC
) = 1
```

**Example: cohort retention.** Each row is a group of customers who first bought in the same month.

<p align="center">
  <img src="reports/figures/23_cohort_retention.png" alt="Cohort heatmap: about one in five new customers buys again the next month" width="80%">
</p>

The darker diagonal bands are the autumn peak: several cohorts buy more again when the Christmas season comes.

More questions, with answers, are in [`sql/exploration/`](sql/exploration/). One of them: **with only £2,000, contact the first 50 customers.** That is 16% of the full cost for 38% of the expected return.

## Power BI: the dashboard

**Campaign simulator.** Change the recovery rate or the offer costs, and the target list, cost and return update.

![Retention campaign simulator](dashboard/screenshots/04_retention_campaign.png)

| Overview | Churn risk |
| --- | --- |
| ![Overview page](dashboard/screenshots/01_overview.png) | ![Churn risk page](dashboard/screenshots/03_churn_risk.png) |

<details>
<summary><b>Segments page and how the report is built</b></summary>

![Segments page](dashboard/screenshots/02_segments.png)

- **Model:** star schema with date, country and segment dimensions.
- **DAX:** `CALCULATE`, `DIVIDE`, same month of the previous year, and the offer decision rewritten as measures.
- **Interaction:** what-if parameters, slicers, and drill-through from a segment to its customers.
- **Check:** with the default settings the report matches the Python results (£8,442 instead of £8,441, from rounding in the exported file).

</details>

Open [`retail_churn.pbix`](dashboard/retail_churn.pbix) in Power BI Desktop to use it.

## Limitations

- **Returns depend on assumptions.** Margin, offer costs and recovery rate are not in the data. They are declared in [`src/targeting.py`](src/targeting.py).
- **Purchases without a customer ID are excluded:** 13% of valid revenue (£2.6M of £19.6M).
- **Customer value is optimistic.** In a past test it overstated the following year's revenue by 24%.
- **One retailer, 2009–2011.** The method transfers to other businesses; the numbers do not.

## What I would build next

- **Uplift modelling.** A churn model finds who will leave, not who an offer would convince to stay. With data from the control group, I would model the effect of the offer itself.
- **Deployment.** Track experiments with MLflow and serve churn probability, value and recommended action through a FastAPI endpoint.
- **Monitoring.** Compare live features with the training data to detect drift and decide when to retrain.

## Run it

Requires Python 3.11. Download [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (UCI Machine Learning Repository) and save it as `data/raw/online_retail_II.csv`.

```bash
make setup   # virtual environment and pinned requirements
make all     # data, models, SQL, figures, notebooks and tests
```

<details>
<summary><b>Repository structure</b></summary>

```text
├── src/            cleaning, features, segmentation, churn, value, targeting
├── sql/            the pipeline in DuckDB, plus exploration queries
├── tests/          unit tests and SQL vs pandas checks
├── notebooks/      the analysis, step by step
├── dashboard/      Power BI report, its data and screenshots
├── reports/        figures, model metrics, target list
└── docs/           one-page business summary
```

Notebooks and code comments are in Italian. The README, business summary and dashboard are in English.

</details>

---

Built by **Simone Tursi** · [GitHub](https://github.com/SimoTursi)
