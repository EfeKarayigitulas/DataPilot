"""Create the three evaluation datasets in ./data.

- sales.csv    : SYNTHETIC retail orders (seed 42), generated here so results are reproducible.
- students.csv : SYNTHETIC student performance data (seed 7) with missing values.
- titanic.csv  : REAL public dataset (Titanic passengers), downloaded from the seaborn-data repository.
"""
from pathlib import Path
import urllib.request

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
TITANIC_URL = "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/titanic.csv"


def make_sales() -> pd.DataFrame:
    rng = np.random.RandomState(42)
    n = 1200
    products = {
        "Laptop": ("Electronics", 900), "Phone": ("Electronics", 600), "Headphones": ("Electronics", 120),
        "Desk": ("Furniture", 250), "Chair": ("Furniture", 150), "Notebook": ("Stationery", 4),
        "Pen": ("Stationery", 2), "Backpack": ("Accessories", 45),
    }
    names = list(products)
    prod = rng.choice(names, n, p=[.08, .12, .15, .07, .10, .18, .18, .12])
    days = rng.randint(0, 546, n)  # 2024-01-01 .. 2025-06-29
    date = pd.to_datetime("2024-01-01") + pd.to_timedelta(days, unit="D")
    qty = rng.randint(1, 11, n)
    price = np.array([products[p][1] for p in prod]) * rng.uniform(0.95, 1.05, n)
    disc = rng.choice([0.0, 0.05, 0.10, 0.20], n, p=[.55, .2, .15, .1])
    df = pd.DataFrame({
        "order_id": np.arange(1, n + 1),
        "date": date.strftime("%Y-%m-%d"),
        "region": rng.choice(["North", "South", "East", "West", "Central"], n, p=[.25, .2, .2, .2, .15]),
        "product": prod,
        "category": [products[p][0] for p in prod],
        "quantity": qty,
        "unit_price": price.round(2),
        "discount": disc,
        "customer_type": rng.choice(["Retail", "Wholesale"], n, p=[.7, .3]),
    })
    df["revenue"] = (df.quantity * df.unit_price * (1 - df.discount)).round(2)
    return df


def make_students() -> pd.DataFrame:
    rng = np.random.RandomState(7)
    n = 500
    hours = np.clip(rng.normal(12, 5, n), 0, None).round(1)
    attendance = rng.uniform(50, 100, n).round(1)
    midterm = np.clip(45 + 1.2 * hours + 0.15 * attendance + rng.normal(0, 9, n), 0, 100).round(1)
    final = np.clip(0.7 * midterm + 15 + 0.5 * hours + rng.normal(0, 8, n), 0, 100).round(1)
    df = pd.DataFrame({
        "student_id": np.arange(1, n + 1),
        "gender": rng.choice(["F", "M"], n),
        "department": rng.choice(["Computer Science", "Electrical Eng", "Mechanical Eng", "Business", "Psychology"], n),
        "year": rng.randint(1, 5, n),
        "study_hours_per_week": hours,
        "attendance_pct": attendance,
        "midterm": midterm,
        "final": final,
        "scholarship": rng.choice(["Yes", "No"], n, p=[.25, .75]),
        "commute_minutes": rng.randint(5, 90, n),
    })
    df["gpa"] = np.clip((0.4 * df.midterm + 0.6 * df.final) / 25, 0, 4).round(2)
    df.loc[rng.choice(n, 25, replace=False), "study_hours_per_week"] = np.nan  # 5% missing
    return df


def main() -> None:
    DATA.mkdir(exist_ok=True)
    make_sales().to_csv(DATA / "sales.csv", index=False)
    make_students().to_csv(DATA / "students.csv", index=False)
    t = DATA / "titanic.csv"
    if not t.exists():
        urllib.request.urlretrieve(TITANIC_URL, t)
    for f in ("sales", "students", "titanic"):
        d = pd.read_csv(DATA / f"{f}.csv")
        print(f"{f}.csv: {d.shape[0]} rows x {d.shape[1]} columns")


if __name__ == "__main__":
    main()
