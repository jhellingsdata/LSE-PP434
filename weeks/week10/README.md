# Week 10: Machine learning

Machine learning on real policy data. One notebook per method, numbered in the order of the lecture and getting harder as they go. Each asks a question a government, central bank or researcher would ask. `DS10_13` and `DS10_14` are **stretch** notebooks: each takes a method you have already met further, after a pared-back version of the main idea. Do them after the core notebooks.

**Start with the three marked ★**: they are the lecture practical, and each shows one kind of machine learning in its simplest form. Every method uses the same `scikit-learn` recipe: choose a model, `fit` it, then `predict`.

## Supervised learning: regression (predicting a number)

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS10_1_Supervised_LinReg1`](notebooks/DS10_1_Supervised_LinReg1.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_1_Supervised_LinReg1.ipynb) | ★ **Linear regression: the Glasgow effect.** How much does deprivation explain life expectancy across 61 Glasgow neighbourhoods? One input, one line: fit, predict, and test on neighbourhoods the model hasn't seen |
| [`DS10_1b_Supervised_LinReg1b`](notebooks/DS10_1b_Supervised_LinReg1b.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_1b_Supervised_LinReg1b.ipynb) | **Several inputs.** Four measures of deprivation at once: correlations, one weight per input, why correlated inputs give weights that make no sense (multicollinearity) and the simplest fix; do more inputs predict better?; actual-vs-predicted and residual charts |
| [`DS10_2_Supervised_LinReg2`](notebooks/DS10_2_Supervised_LinReg2.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_2_Supervised_LinReg2.ipynb) | **Testing and tuning.** Cross-validation (a steadier test than one split); `Ridge` regression, trying several penalty strengths (`alpha`) in a loop to keep the weights sensible; residuals: who lives longer than predicted? |
| [`DS10_3_Supervised_LinReg3`](notebooks/DS10_3_Supervised_LinReg3.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_3_Supervised_LinReg3.ipynb) | **Regression over time: the Taylor rule.** Learning how the US Federal Reserve sets interest rates from 20 years of decisions. The data rediscovers Taylor's famous weights, then the rule breaks out of sample (zero lower bound, 2021–22) |
| [`DS10_13_Supervised_RegTrees`](notebooks/DS10_13_Supervised_RegTrees.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_13_Supervised_RegTrees.ipynb) | **Stretch: trees and forests for numbers.** The Glasgow data again: a one-input regression tree draws a staircase instead of a line; too many questions overfit; does a tree or random forest beat the line? (On 61 neighbourhoods, no; on 294 councils, narrowly) |
| [`DS10_14_Supervised_Pipelines`](notebooks/DS10_14_Supervised_Pipelines.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_14_Supervised_Pipelines.ipynb) | **Stretch: scaling, pipelines and `RidgeCV`.** Inputs in different units (pounds, years, percentages) on 294 councils: `StandardScaler`, `make_pipeline`, why the Ridge penalty depends on units, choosing `alpha` automatically, and a map of who lives longer than predicted |

## Supervised learning: classification (predicting a category)

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS10_4_Supervised_Classification1`](notebooks/DS10_4_Supervised_Classification1.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_4_Supervised_Classification1.ipynb) | ★ **Logistic regression: will there be a recession?** The New York Fed's yield curve model in its simplest form: an answer column a year ahead (`shift`), one input, a probability out |
| [`DS10_5_Supervised_Classification2`](notebooks/DS10_5_Supervised_Classification2.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_5_Supervised_Classification2.ipynb) | **Evaluating a forecast.** The recession model properly: a train/test split by time, confusion matrices, thresholds, false alarms and the ROC curve. Then a rival: the Sahm rule |
| [`DS10_6_Supervised_Classification3`](notebooks/DS10_6_Supervised_Classification3.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_6_Supervised_Classification3.ipynb) | **Decision trees: which places voted Leave?** The 2016 EU referendum by council. A one-question tree (graduate share) gets 93% right; deeper trees overfit; random forests and feature importance; nearest neighbours (KNN) and why scaling matters |

## Unsupervised learning (finding structure, no answers given)

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS10_7_Unsupervised_KMeans1`](notebooks/DS10_7_Unsupervised_KMeans1.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_7_Unsupervised_KMeans1.ipynb) | ★ **K-means: which mayoral areas are alike?** England's 22 strategic authorities on two indicators (employment, child poverty). Standardising, three clusters, and each area's nearest neighbours |
| [`DS10_8_Unsupervised_KMeans2`](notebooks/DS10_8_Unsupervised_KMeans2.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_8_Unsupervised_KMeans2.ipynb) | **K-means on real data: London's crime profiles.** 1,000 neighbourhoods and 14 crime types: `pivot_table`, crime volume vs crime mix, reading and mapping clusters, and choosing k (elbow, silhouette) |
| [`DS10_9_Unsupervised_PCA`](notebooks/DS10_9_Unsupervised_PCA.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_9_Unsupervised_PCA.ipynb) | **Principal component analysis.** Nine indicators for the mayoral areas reduced to two components ('prosperity and health', 'older and more rural'), then k-means seen through PCA |

## Case study: what Parliament says (Hansard, text as data)

Three notebooks on 715,000 speeches in the House of Commons since 2015, using progressively more powerful methods.

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS10_10_Hansard1_Dictionary`](notebooks/DS10_10_Hansard1_Dictionary.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_10_Hansard1_Dictionary.ipynb) | **Where is 'left behind'?** Counting words: 'levelling up' and 'left behind' over time and by who is speaking; finding councils with a gazetteer and regular expressions; what goes wrong ('the Member for Hartlepool', 'Second Reading'); a map |
| [`DS10_11_Hansard2_Classifier`](notebooks/DS10_11_Hansard2_Classifier.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_11_Hansard2_Classifier.ipynb) | **Can a model tell who is speaking?** Bag of words, TF-IDF and logistic regression: 83% accurate at telling Conservative from Labour, until the July 2024 election, when it falls to 33%. It learnt government versus opposition, not party |
| [`DS10_12_Hansard3_Embeddings`](notebooks/DS10_12_Hansard3_Embeddings.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_12_Hansard3_Embeddings.ipynb) | **Searching by meaning.** Sentence embeddings with a small open model: semantic search, topics by k-means, and the classifier again. Use a GPU runtime. Leads into Week 11 (LLMs) |

## Visualising model results

Charts of a model show it *against* something: the data, a simple guess, or its own mistakes. Use alongside any of the notebooks above.

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS10_15_Visualising_Models`](notebooks/DS10_15_Visualising_Models.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week10/notebooks/DS10_15_Visualising_Models.ipynb) | **A chart gallery for model results.** Ten charts, one cell each, on this week's data: inputs by group, a fit line with a band, actual vs predicted, cross-validation errors against a baseline, Ridge weight paths, the probability curve, a confusion matrix, the threshold trade-off, decision boundaries with and without scaling, and a cluster profile heatmap. Start here for CC10 charts |

## Data

In [`data/`](data/):

| File | Rows | What it is | Used in |
|---|---|---|---|
| `fred_recession_monthly.csv` | 884 | Monthly, April 1953 to November 2026: 10-year Treasury yield (`GS10`), 3-month bill rate (`TB3MS`), NBER recession months (`USREC`), unemployment rate (`UNRATE`). From [FRED](https://fred.stlouisfed.org) | DS10_4, DS10_5, DS10_15 |
| `fred_taylor_quarterly.csv` | 271 | Quarterly averages, 1959 Q1 to 2026 Q3: federal funds rate, core PCE prices, CPI, real GDP, CBO potential GDP. From FRED | DS10_3 |
| `eu_referendum_councils.csv` | 296 | 2016 EU referendum votes for each English council (2026 boundaries; merged councils' votes added up), with graduate share, age, pay, employment and life expectancy from Week 7. Built by [`make_eu_referendum.py`](make_eu_referendum.py) from the [Electoral Commission](https://www.electoralcommission.org.uk/) results | DS10_6, DS10_13, DS10_14, DS10_15 |
| `london_crime_msoa.csv.gz` | 395,267 | Street-level crime recorded by the police in London, counted by neighbourhood (MSOA), month and crime type, September 2022 to August 2025. From [police.uk](https://data.police.uk/) | DS10_8 |
| `hansard/` | | Commons speeches: see below | DS10_10 to DS10_12 |

The FRED files are snapshots, so everyone gets the same numbers; each notebook has a commented line that reads the latest data from FRED instead. Other notebooks read data from earlier weeks (Week 7's mayoral areas and councils) and the Glasgow data from Richard's site.

Hansard data, in [`data/hansard/`](data/hansard/):

| File | Rows | What it is |
|---|---|---|
| `speeches_sample.parquet` | 72,000 | Conservative and Labour speeches of 40+ words, 3,000 per party per year, February 2015 to 1 December 2026 |
| `left_behind.parquet` | 8,293 | Every Commons speech since 2015 that says 'left behind' or 'levelling up', any party |
| `left_behind_embeddings.npy` | 8,293 | The 384-number embedding of each `left_behind.parquet` speech (same order), made with `all-MiniLM-L6-v2`. Optional: saves students on a slow CPU from computing them in DS10_12 |
| `place_names.csv` | 411 | The gazetteer: each UK council (LAD, 2025) and the names it is matched by ('Hull', 'Grimsby', ...) |
| `place_mentions.csv` | 11,551 | Council x year x who was speaking: speeches mentioning it, and how many also say 'left behind' or 'levelling up'. From all 715,000 speeches |
| `speeches_per_year.csv` | 48 | Total speeches by year and who was speaking (to turn counts into shares) |

Each speech has the MP's party, constituency, and any government or opposition post on the day (`speaker_group`: Minister, Government backbencher, Opposition frontbencher, Opposition backbencher).

[`download_hansard.py`](download_hansard.py) builds these files from [TheyWorkForYou](https://www.theyworkforyou.com/)'s scraped Hansard and [ParlParse](https://github.com/mysociety/parlparse)'s lists of MPs and posts. Hansard is Parliamentary copyright, reused under the Open Parliament Licence.
