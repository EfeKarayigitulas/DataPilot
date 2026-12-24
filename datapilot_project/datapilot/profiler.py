"""Dataset profiling tool: gives the LLM a compact description of the data."""
from __future__ import annotations

import os

import pandas as pd


def load_table(path: str | os.PathLike) -> pd.DataFrame:
    p = str(path).lower()
    if p.endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(path)
    if p.endswith(".tsv"):
        return pd.read_csv(path, sep="\t")
    return pd.read_csv(path)


def profile_dataframe(df: pd.DataFrame, max_cols: int = 40, max_chars: int = 4500) -> str:
    lines = [f"Rows: {len(df)}, Columns: {df.shape[1]}", "Columns (name | dtype | non-null | unique | info):"]
    for col in list(df.columns)[:max_cols]:
        s = df[col]
        info = ""
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if s.notna().any():
                info = f"min={s.min():.4g}, max={s.max():.4g}, mean={s.mean():.4g}"
        else:
            vals = s.dropna().astype(str)
            if s.nunique() <= 12:
                top = s.value_counts().head(12)
                info = "values: " + ", ".join(f"{k!s} ({v})" for k, v in top.items())
            else:
                info = "examples: " + ", ".join(vals.head(3).tolist())
                if vals.str.match(r"^\d{4}-\d{2}-\d{2}").mean() > 0.9:
                    info += "  [looks like a date stored as text: parse with pd.to_datetime]"
        lines.append(f"- {col} | {s.dtype} | {int(s.notna().sum())} | {int(s.nunique())} | {info}")
    if df.shape[1] > max_cols:
        lines.append(f"... {df.shape[1] - max_cols} more columns not shown")
    lines.append("First 3 rows:")
    lines.append(df.head(3).to_string(max_cols=12, max_colwidth=20))
    return "\n".join(lines)[:max_chars]


def profile_file(path: str | os.PathLike) -> str:
    return profile_dataframe(load_table(path))
