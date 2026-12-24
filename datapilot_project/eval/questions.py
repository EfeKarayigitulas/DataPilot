"""30 evaluation questions. Ground truth is computed by independent reference pandas code
(`ref`) executed through the same sandbox, so no answer is typed in by hand.

Fields: id, dataset, difficulty (easy|medium|hard), question, ref (reference code), ordered (bool).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

Q = [
    # ---------------- sales (synthetic) ----------------
    dict(id="S1", dataset="sales", difficulty="easy",
         question="What is the total revenue across all orders? Round to 2 decimals.",
         ref="result = round(df['revenue'].sum(), 2)"),
    dict(id="S2", dataset="sales", difficulty="easy",
         question="How many orders were placed in the Central region?",
         ref="result = int((df['region'] == 'Central').sum())"),
    dict(id="S3", dataset="sales", difficulty="easy",
         question="What is the average quantity per order? Round to 2 decimals.",
         ref="result = round(df['quantity'].mean(), 2)"),
    dict(id="S4", dataset="sales", difficulty="medium",
         question="Which product has the highest total revenue?",
         ref="result = df.groupby('product')['revenue'].sum().idxmax()"),
    dict(id="S5", dataset="sales", difficulty="medium",
         question="What is the total revenue per category? Return a dictionary of category to total revenue, rounded to 2 decimals.",
         ref="result = df.groupby('category')['revenue'].sum().round(2).to_dict()"),
    dict(id="S6", dataset="sales", difficulty="medium", ordered=True,
         question="Which three regions have the highest average revenue per order? Return their names as a list ordered from highest to lowest.",
         ref="result = df.groupby('region')['revenue'].mean().sort_values(ascending=False).head(3).index.tolist()"),
    dict(id="S7", dataset="sales", difficulty="medium",
         question="What percentage of orders were made by Wholesale customers? Give a value between 0 and 100, rounded to 2 decimals.",
         ref="result = round((df['customer_type'] == 'Wholesale').mean() * 100, 2)"),
    dict(id="S8", dataset="sales", difficulty="hard",
         question="Pooling all years together, which calendar month number (1-12) has the highest total revenue?",
         ref="d = pd.to_datetime(df['date'])\nresult = int(df.groupby(d.dt.month)['revenue'].sum().idxmax())"),
    dict(id="S9", dataset="sales", difficulty="hard",
         question="What was the total revenue in the year 2024 for the Electronics category? Round to 2 decimals.",
         ref="d = pd.to_datetime(df['date'])\nresult = round(df.loc[(d.dt.year == 2024) & (df['category'] == 'Electronics'), 'revenue'].sum(), 2)"),
    dict(id="S10", dataset="sales", difficulty="hard",
         question="By what percentage did total revenue in January-June 2025 differ from total revenue in January-June 2024? Compute (H1 2025 - H1 2024) / H1 2024 * 100, rounded to 2 decimals.",
         ref="d = pd.to_datetime(df['date'])\nh24 = df.loc[(d.dt.year == 2024) & (d.dt.month <= 6), 'revenue'].sum()\nh25 = df.loc[(d.dt.year == 2025) & (d.dt.month <= 6), 'revenue'].sum()\nresult = round((h25 - h24) / h24 * 100, 2)"),
    # ---------------- titanic (real) ----------------
    dict(id="T1", dataset="titanic", difficulty="easy",
         question="How many passengers are in the dataset?",
         ref="result = int(len(df))"),
    dict(id="T2", dataset="titanic", difficulty="easy",
         question="What is the overall survival rate as a percentage between 0 and 100, rounded to 2 decimals?",
         ref="result = round(df['survived'].mean() * 100, 2)"),
    dict(id="T3", dataset="titanic", difficulty="easy",
         question="What is the average age of the passengers, ignoring missing values? Round to 2 decimals.",
         ref="result = round(df['age'].mean(), 2)"),
    dict(id="T4", dataset="titanic", difficulty="medium",
         question="What is the survival rate (0-100, rounded to 2 decimals) for each sex? Return a dictionary of sex to survival rate.",
         ref="result = (df.groupby('sex')['survived'].mean() * 100).round(2).to_dict()"),
    dict(id="T5", dataset="titanic", difficulty="medium",
         question="What is the median fare for each passenger class (pclass)? Return a dictionary of pclass to median fare, rounded to 2 decimals.",
         ref="result = df.groupby('pclass')['fare'].median().round(2).to_dict()"),
    dict(id="T6", dataset="titanic", difficulty="medium",
         question="How many passengers have a missing age value?",
         ref="result = int(df['age'].isna().sum())"),
    dict(id="T7", dataset="titanic", difficulty="medium",
         question="Which embarkation town (embark_town) had the most passengers?",
         ref="result = df['embark_town'].value_counts().idxmax()"),
    dict(id="T8", dataset="titanic", difficulty="hard",
         question="Among female passengers in first class (pclass 1), what percentage survived? Give a value between 0 and 100, rounded to 2 decimals.",
         ref="result = round(df.loc[(df['sex'] == 'female') & (df['pclass'] == 1), 'survived'].mean() * 100, 2)"),
    dict(id="T9", dataset="titanic", difficulty="hard",
         question="What is the average fare paid by passengers who survived minus the average fare paid by passengers who did not survive? Round to 2 decimals.",
         ref="g = df.groupby('survived')['fare'].mean()\nresult = round(g[1] - g[0], 2)"),
    dict(id="T10", dataset="titanic", difficulty="hard",
         question=("Create age groups: child (age < 13), teen (13 <= age < 20), adult (20 <= age < 60) and senior (age >= 60), "
                   "ignoring passengers with missing age. Return a dictionary of group to survival rate as a percentage between 0 and 100, rounded to 2 decimals."),
         ref=("d = df.dropna(subset=['age']).copy()\n"
              "d['grp'] = pd.cut(d['age'], bins=[-np.inf, 13, 20, 60, np.inf], right=False, labels=['child', 'teen', 'adult', 'senior'])\n"
              "result = (d.groupby('grp', observed=True)['survived'].mean() * 100).round(2).to_dict()")),
    # ---------------- students (synthetic, with missing values) ----------------
    dict(id="U1", dataset="students", difficulty="easy",
         question="How many students are in the Computer Science department?",
         ref="result = int((df['department'] == 'Computer Science').sum())"),
    dict(id="U2", dataset="students", difficulty="easy",
         question="What is the highest final exam score?",
         ref="result = float(df['final'].max())"),
    dict(id="U3", dataset="students", difficulty="easy",
         question="What is the average attendance percentage? Round to 2 decimals.",
         ref="result = round(df['attendance_pct'].mean(), 2)"),
    dict(id="U4", dataset="students", difficulty="medium",
         question="Which department has the highest average final exam score?",
         ref="result = df.groupby('department')['final'].mean().idxmax()"),
    dict(id="U5", dataset="students", difficulty="medium",
         question="What is the average GPA for each year of study? Return a dictionary of year to average GPA, rounded to 2 decimals.",
         ref="result = df.groupby('year')['gpa'].mean().round(2).to_dict()"),
    dict(id="U6", dataset="students", difficulty="medium",
         question="How many students have a missing value for study_hours_per_week?",
         ref="result = int(df['study_hours_per_week'].isna().sum())"),
    dict(id="U7", dataset="students", difficulty="medium",
         question="What is the Pearson correlation coefficient between study_hours_per_week and final, ignoring rows with missing values? Round to 3 decimals.",
         ref="d = df[['study_hours_per_week', 'final']].dropna()\nresult = round(d['study_hours_per_week'].corr(d['final']), 3)"),
    dict(id="U8", dataset="students", difficulty="hard",
         question="Among students with attendance_pct of at least 90, what percentage have a scholarship (scholarship equals 'Yes')? Give a value between 0 and 100, rounded to 2 decimals.",
         ref="d = df[df['attendance_pct'] >= 90]\nresult = round((d['scholarship'] == 'Yes').mean() * 100, 2)"),
    dict(id="U9", dataset="students", difficulty="hard",
         question="How many students improved from the midterm to the final by more than 10 points (final minus midterm greater than 10)?",
         ref="result = int(((df['final'] - df['midterm']) > 10).sum())"),
    dict(id="U10", dataset="students", difficulty="hard",
         question="Fill each missing study_hours_per_week value with the median study hours of that student's department, then report the overall mean of study_hours_per_week, rounded to 2 decimals.",
         ref="s = df['study_hours_per_week'].fillna(df.groupby('department')['study_hours_per_week'].transform('median'))\nresult = round(s.mean(), 2)"),
]


def dataset_path(name: str) -> Path:
    return ROOT / "data" / f"{name}.csv"


def build_truth(out: Path | None = None) -> list[dict]:
    """Run every reference snippet in the sandbox and store the ground truth."""
    from datapilot.executor import run_code
    rows = []
    for q in Q:
        r = run_code(q["ref"], dataset_path(q["dataset"]))
        if not r.ok or r.result is None:
            raise RuntimeError(f"Reference code for {q['id']} failed: {r.error}")
        rows.append({**q, "ordered": q.get("ordered", False), "truth": r.result})
    out = out or ROOT / "eval" / "questions_with_truth.json"
    out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    return rows


if __name__ == "__main__":
    rows = build_truth()
    for r in rows:
        print(r["id"], "->", str(r["truth"])[:90])
