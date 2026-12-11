# Week 11: Large language models

Language models as a step in a data pipeline: sending them requests from Python, choosing between them on cost and accuracy, combining and checking their answers, and using them on text, embeddings, photos and tools. Most notebooks test the models on questions where we know the answer, as we tested our own models in Week 10.

**Start with the two marked ★**: they are the lecture practical. Click **Open in Colab**, then **File → Save a copy in Drive** before you start.

## Before you start

- **Your key is your GitHub username.** The notebooks use the course gateway, which passes your requests to the model companies and keeps count of what you spend. You each have **$5**, which is plenty for the week. `DS11_1` shows how to check your budget.
- **Never put a paid key in a notebook you share.** If you use your own OpenRouter or OpenAI key, read [Keeping API keys secret](../../setup/06-api-keys.md) first.
- **New to functions?** Start with `DS11_0`: every notebook this week puts its requests inside functions.

## Talking to a model

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS11_0_Functions_QuickStart`](notebooks/DS11_0_Functions_QuickStart.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_0_Functions_QuickStart.ipynb) | **Functions: quick start.** Defining and calling a function, `return`, inputs and defaults, a dictionary out, a function in a loop, and finally a function that asks a model. No AI needed until the last section |
| [`DS11_1_LLM_FirstCalls`](notebooks/DS11_1_LLM_FirstCalls.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_1_LLM_FirstCalls.ipynb) | ★ **First calls.** Connecting to the gateway, a first request, tokens and what each request costs, structured output (answers in a fixed JSON format), and a small pipeline over 20 Commons speeches |
| [`DS11_2_LLM_ChoosingModels`](notebooks/DS11_2_LLM_ChoosingModels.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_2_LLM_ChoosingModels.ipynb) | ★ **Do you need the biggest model?** Which party gave this speech? Three cheap models on 20 speeches, then the saved results for 16 models on 200 speeches: accuracy against cost, hidden reasoning tokens, context versus size, and a method for choosing |

## Combining and checking models

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS11_3_LLM_CombiningModels`](notebooks/DS11_3_LLM_CombiningModels.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_3_LLM_CombiningModels.ipynb) | **Cheap models first, an expensive one only when needed.** When two cheap models agree they're usually right; send only the disagreements to a flagship. A cascade gets 97% at 40% of the flagship's cost, tested honestly on speeches it wasn't chosen on |
| [`DS11_4_LLM_CheckingDictionary`](notebooks/DS11_4_LLM_CheckingDictionary.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_4_LLM_CheckingDictionary.ipynb) | **A second reader.** Week 10's dictionary found 6,000 place names in 'left behind' speeches; a model reads the text around each one: is it the place, and is it described as left behind? Then checking the checker against 120 matches labelled by hand |

## Embeddings from an API

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS11_5_Embeddings_API`](notebooks/DS11_5_Embeddings_API.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_5_Embeddings_API.ipynb) | **A bigger embedding model: what changes?** Week 10's MiniLM against `text-embedding-3-small` on the Hansard speeches: one sentence, whole speeches, search side by side, the classifier again, and cost, speed and privacy |
| [`DS11_6_Embeddings_Petitions`](notebooks/DS11_6_Embeddings_Petitions.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_6_Embeddings_Petitions.ipynb) | **What is the country asking for?** All 17,855 petitions to Parliament since October 2024: search by meaning; can embeddings find the petition a duplicate repeats? (four methods, one test marked by Parliament's staff); topics by k-means, named by a model. A GPU runtime speeds up section 3 |

## Beyond text

| Notebook | Colab | What it covers |
|---|---|---|
| [`DS11_7_Images_HomeTypes`](notebooks/DS11_7_Images_HomeTypes.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_7_Images_HomeTypes.ipynb) | **Reading photos: what kind of home is this?** 120 openly licensed photos of homes in England: an image in a request, a schema for what's in the photo, and ten models tested on all 120. Accuracy and cost per 1,000 photos, and where the models and the labels disagree |
| [`DS11_8_Agents_Petitions`](notebooks/DS11_8_Agents_Petitions.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_8_Agents_Petitions.ipynb) | **A model with tools.** An agent for the petitions data, built by hand: two Python functions as tools, how a model asks to use them, the loop (with a step limit and a running cost), and a test with known answers, including one question with no answer |
| [`DS11_9_Images_MenuPrices`](notebooks/DS11_9_Images_MenuPrices.ipynb) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jhellingsdata/LSE-PP434/blob/main/weeks/week11/notebooks/DS11_9_Images_MenuPrices.ipynb) | **Reading menus: does this photo show prices, and what are they?** 300 photos that people posted on Google Maps of cafes, pubs and restaurants, labelled by hand: a cheap check for prices, then every item and price in a fixed format, checked against our research pipeline's reading. Why the check comes first: cost, and prices invented from photos that have none |

## Data

In [`data/`](data/):

| File | Rows | What it is | Used in |
|---|---|---|---|
| `hansard_llm_test.csv` | 200 | Commons speeches from after the July 2024 election, 100 Conservative and 100 Labour, 60 to 250 words each: the test set for choosing models | DS11_1 to DS11_3 |
| `model_comparison.csv` | 4,400 | Every model's answer for every test speech (22 setups x 200 speeches), with cost and tokens. Made by `compare_models.py` | DS11_2, DS11_3 |
| `place_matches.csv` | 5,970 | Week 10's place-name matches in 'left behind' speeches, with 300 characters either side | DS11_4 |
| `place_checks.csv` | 5,970 | `gpt-6-luna`'s answers for every match: is it the place, is it described as left behind, and why | DS11_4 |
| `place_labels.csv` | 120 | Matches labelled by hand, to check the model against | DS11_4 |
| `place_checks_compare.csv` | 1,080 | Nine setups' answers for the 120 labelled matches | DS11_4 |
| `left_behind_te3small.npy` | 8,293 | `text-embedding-3-small` embeddings (512 numbers) of Week 10's `left_behind.parquet` speeches, in the same order | DS11_5 |
| `hansard_sample_12k.csv` | 12,000 | 500 speeches per party per year from Week 10's sample, for the classifier | DS11_5 |
| `hansard_sample_12k_te3small.npy` | 12,000 | Their embeddings, in the same order | DS11_5 |
| `petitions.csv` | 17,855 | Every petition on [petition.parliament.uk](https://petition.parliament.uk) since October 2024: title, background, signatures, state, department, the government's response, rejection reason, and the petition a duplicate repeats | DS11_6, DS11_8 |
| `petitions_te3small.npy` | 17,855 | `text-embedding-3-small` embeddings of the petitions | DS11_6, DS11_8 |
| `petitions_qwen3.npy` | 17,855 | `qwen3-embedding-8b` embeddings of the petitions | DS11_6 |
| `home_photos.csv` | 120 | Photos of homes in England from [Wikimedia Commons](https://commons.wikimedia.org), labelled by their Commons category (detached, semi-detached, terraced, bungalow, flats), with links, authors and licences. | DS11_7 |
| `image_comparison.csv` | 1,200 | Ten setups' answers for every photo, with cost and tokens | DS11_7 |
| `menu_photos.csv` | 300 | Photos that people posted on Google Maps of 60 cafes, pubs and restaurants in London, Manchester, Glasgow and Wales (none with faces): venue type, city, the Google tab each is filed under, and our labels (does it show prices?). The photos themselves come from the course gateway, for registered students only | DS11_9 |
| `menu_reference_items.csv` | 2,881 | The items and prices our research pipeline read from 122 of the photos (venue names replaced by `[venue]`) | DS11_9 |
| `menu_check.csv` | 900 | Three models' answers to 'does this photo show prices?' for every photo, with cost and tokens | DS11_9 |
| `menu_extractions.csv` | 900 | Three models' items and prices for every photo (as JSON text), with cost and tokens | DS11_9 |

Hansard is Parliamentary copyright and petitions data is reused under the [Open Parliament Licence](https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/). The photos of homes are openly licensed (CC0, CC BY or CC BY-SA, or public domain): credit their authors if you reuse them. The menu photos are Google Maps users' photos: they aren't in this repository, and the gateway serves them for this class only.

## How the data were made

The saved results let you compare models without paying for the expensive ones. These scripts made them, through the course gateway; you don't need to run them.

| Script | What it does |
|---|---|
| [`compare_models.py`](compare_models.py) | Picks the 200 test speeches and asks 22 model setups which party gave each one (`hansard_llm_test.csv`, `model_comparison.csv`) |
| [`check_places.py`](check_places.py) | Asks a model about every place-name match, and nine setups about the 120 labelled ones (`place_*.csv`) |
| [`build_embeddings.py`](build_embeddings.py) | Downloads the petitions and makes the embeddings (`petitions*.csv`/`.npy`, `left_behind_te3small.npy`, `hansard_sample_12k*`) |
| [`compare_images.py`](compare_images.py) | Asks ten model setups what kind of home is in each photo (`image_comparison.csv`) |
| [`copy_home_photos.py`](copy_home_photos.py) | Copies the 120 home photos from Wikimedia Commons into `data/home_photos/`, politely, and points `home_photos.csv` at the copies |
| [`compare_menus.py`](compare_menus.py) | Asks three cheap models whether each menu photo shows prices, and to read its items and prices (`menu_check.csv`, `menu_extractions.csv`) |

The gateway itself, for teachers: [`gateway/`](gateway/README.md).
