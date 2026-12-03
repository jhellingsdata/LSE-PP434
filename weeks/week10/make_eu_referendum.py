"""
Build data/eu_referendum_councils.csv: the 2016 EU referendum result for each English council (2026 boundaries),
with five characteristics from Week 7's data. Used in DS10_6.

    python make_eu_referendum.py

The Electoral Commission's website refuses downloads from scripts (HTTP 403). If so, save the file from the link below in a
browser as data_raw/EU-referendum-result-data.csv; the script uses that copy when it exists.

- Results: Electoral Commission, EU-referendum-result-data.csv (counted in the councils of 2016).
  Councils that have merged since 2016 get the sum of their old councils' votes.
- Characteristics: Week 7's council files (ONS). 2016 values where they exist, otherwise the nearest later year
  (councils created after 2016, and degree level, which starts in 2022).
"""
from pathlib import Path

import pandas as pd
import requests

RESULTS = "https://www.electoralcommission.org.uk/sites/default/files/2019-07/EU-referendum-result-data.csv"
WEEK7 = "https://raw.githubusercontent.com/jhellingsdata/LSE-PP434/main/weeks/week07/data/msa/"
MAP = "https://raw.githubusercontent.com/jhellingsdata/map-data/refs/heads/main/gbr/LAD_ENG_2026_05.json"

# 2016 councils that have since merged, by their 2016 name
MERGED = {
    "E06000058": ["Bournemouth", "Poole", "Christchurch"],
    "E06000059": ["East Dorset", "North Dorset", "Purbeck", "West Dorset", "Weymouth and Portland"],
    "E06000060": ["Aylesbury Vale", "Chiltern", "South Bucks", "Wycombe"],
    "E06000061": ["Corby", "East Northamptonshire", "Kettering", "Wellingborough"],
    "E06000062": ["Daventry", "Northampton", "South Northamptonshire"],
    "E06000063": ["Allerdale", "Carlisle", "Copeland"],
    "E06000064": ["Barrow-in-Furness", "Eden", "South Lakeland"],
    "E06000065": ["Craven", "Hambleton", "Harrogate", "Richmondshire", "Ryedale", "Scarborough", "Selby"],
    "E06000066": ["Mendip", "Sedgemoor", "South Somerset", "Taunton Deane", "West Somerset"],
    "E07000244": ["Suffolk Coastal", "Waveney"],
    "E07000245": ["Forest Heath", "St Edmundsbury"],
    "E08000038": ["Barnsley"],         # new code, same area
    "E08000039": ["Sheffield"],        # new code, same area
}
# indicator, and the date to use (or the nearest later one)
INDICATORS = [("degree_level", "2022"), ("old_age_dependency", "2016"), ("pay_fulltime", "2016"),
              ("employment_rate", "2016"), ("life_expectancy_male", "2014-2016")]


def indicator(name, date):
    d = pd.read_csv(WEEK7 + f"{name}_LAD_ENG.csv", dtype={"date": str}).sort_values("date")
    exact = d[d["date"] == date].set_index("geo_id")["value"]
    later = d[d["date"] >= date].groupby("geo_id")["value"].first()
    return exact.combine_first(later).rename(name)


local = Path(__file__).parent / "data_raw" / "EU-referendum-result-data.csv"
results = pd.read_csv(local if local.exists() else RESULTS)
england = results[results["Area_Code"].str.startswith("E")].copy()
to_new = {old: new for new, olds in MERGED.items() for old in olds}
england["geo_id"] = england["Area"].map(to_new).fillna(england["Area_Code"])
votes = england.groupby("geo_id")[["Electorate", "Valid_Votes", "Remain", "Leave"]].sum()
votes.columns = ["electorate", "valid_votes", "remain", "leave"]

councils = pd.DataFrame([g["properties"] for g in list(requests.get(MAP).json()["objects"].values())[0]["geometries"]])
councils = councils.rename(columns={"id": "geo_id"}).join(votes, on="geo_id")
councils["leave_share"] = (councils["leave"] / councils["valid_votes"]).round(4)
for name, date in INDICATORS:
    councils[name] = councils["geo_id"].map(indicator(name, date))

councils.to_csv("data/eu_referendum_councils.csv", index=False)
print(len(councils), "councils;", councils[["remain", "leave"]].sum().to_dict())
