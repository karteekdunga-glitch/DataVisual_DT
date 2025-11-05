# scripts/analyze.py
from pathlib import Path
import pandas as pd

def main():
    csv_path = Path("data/kpd_data.csv")
    if not csv_path.exists():
        raise FileNotFoundError(f"{csv_path} not found. Run scripts/load.py first.")

    df = pd.read_csv(csv_path)
    if "week_of" not in df.columns:
        raise ValueError("Expected column 'week_of' missing from kpd_data.csv.")
    if "ot_hrs" not in df.columns:
        raise ValueError("Expected column 'ot_hrs' missing from kpd_data.csv.")
    if "ot_rate" not in df.columns:
        raise ValueError("Expected column 'ot_rate' missing from kpd_data.csv.")

    df["week_of"] = pd.to_datetime(df["week_of"])
    weekly = df.groupby(["officer_name", "week_of"], as_index=False)["ot_hrs"].sum()
    weekly["over_20"] = weekly["ot_hrs"] > 20
    weekly["over_40"] = weekly["ot_hrs"] > 40

    df["ot_pay"] = df["ot_hrs"] * df["ot_rate"]
    total_ot_budget = df["ot_pay"].sum()

    weekly.to_csv("data/weekly.csv", index=False)

    print("✅ OT ANALYSIS COMPLETE")
    print(f"Officers >20hr/week: {int(weekly['over_20'].sum())}")
    print(f"Officers >40hr/week: {int(weekly['over_40'].sum())}")
    print(f"Total OT Budget: ${total_ot_budget:,.2f}\n")
    print("Top OT Week:")
    print(weekly.nlargest(1, "ot_hrs")[["officer_name", "week_of", "ot_hrs"]])

if __name__ == "__main__":
    main()
