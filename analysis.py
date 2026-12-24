"""All the data analysis: counting, grouping, averaging. No machine learning."""
from datetime import datetime
import pandas as pd

OPEN = ["Reported", "Assigned", "Reopened", "Cleaned"]

def enrich(reports, events):
    df = reports.set_index("id")
    first = events[events.status == "Reported"].groupby("report_id")["at"].min()
    cleaned = events[events.status == "Cleaned"].groupby("report_id")["at"].max()
    df["age_days"] = (datetime.now() - first).dt.days
    df["clean_days"] = (cleaned - first).dt.total_seconds() / 86400
    df.loc[~df.status.isin(["Cleaned", "Closed"]), "clean_days"] = None
    df["reopens"] = events[events.status == "Reopened"].groupby("report_id").size()
    df["reopens"] = df["reopens"].fillna(0).astype(int)
    # Priority: more supporters, older, and failed cleanings come first
    df["priority"] = 10 + 5 * df.supporters + 3 * df.age_days + 15 * df.reopens
    return df

def repeat_spots(df):
    g = df[df.status != "Rejected"].groupby(["area", "landmark"]).size().reset_index(name="reports")
    return g[g.reports >= 2].sort_values("reports", ascending=False)

CENTRES = {"Korangi": (24.837, 67.135), "Saddar": (24.855, 67.019), "Gulshan": (24.920, 67.095),
           "Lyari": (24.871, 66.996), "North Nazimabad": (24.942, 67.036), "Malir": (24.893, 67.197)}

def area_map(df):
    counts = df[df.status.isin(OPEN)].area.value_counts()
    return pd.DataFrame([{"lat": CENTRES[a][0], "lon": CENTRES[a][1], "size": 250 + 80 * n}
                         for a, n in counts.items()])
