"""Paths and the list of USDA releases to load."""
import os
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", "data"))
RAW, BRONZE, SILVER = DATA / "raw", DATA / "bronze", DATA / "silver"

URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_branded_food_csv_{}.zip"

# The releases to start from. Newer ones are found by releases.py.
# Each release is cumulative: it still contains the older records for a barcode.
RELEASES = ["2026-04-30", "2026-10-29"]

US_MARKETS = ["United States", "US"]
