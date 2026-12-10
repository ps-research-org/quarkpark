"""Rank unusual events in the educational CMS dimuon CSV sample."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

DEFAULT_INPUT = Path("data/sources/cern/raw/dimuon-2010/dimuon.csv")
DEFAULT_OUTPUT = Path("data/sources/cern/processed/dimuon-2010/anomaly-candidates.csv")
FEATURES = ("invariant_mass", "muon1_pt", "muon2_pt", "muon1_eta", "muon2_eta", "delta_phi")


def load_events(path: Path) -> tuple[list[dict[str, str]], np.ndarray]:
    events = []
    feature_rows = []
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source, skipinitialspace=True)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        for row in reader:
            phi_difference = float(row["phi1"]) - float(row["phi2"])
            delta_phi = math.atan2(math.sin(phi_difference), math.cos(phi_difference))
            events.append({
                "run": row["Run"].strip(),
                "event": row["Event"].strip(),
                "type": row["Type"].strip(),
            })
            feature_rows.append([
                float(row["M"]),
                float(row["pt1"]),
                float(row["pt2"]),
                float(row["eta1"]),
                float(row["eta2"]),
                delta_phi,
            ])
    return events, np.asarray(feature_rows, dtype=np.float64)


def score_events(input_path: Path, output_path: Path, contamination: float) -> int:
    events, values = load_events(input_path)
    scaled = StandardScaler().fit_transform(values)
    model = IsolationForest(
        contamination=contamination,
        n_estimators=300,
        random_state=42,
        n_jobs=-1,
    )
    labels = model.fit_predict(scaled)
    scores = -model.score_samples(scaled)
    candidates = [
        (index, float(scores[index]))
        for index, label in enumerate(labels)
        if label == -1
    ]
    candidates.sort(key=lambda candidate: candidate[1], reverse=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=["rank", "anomaly_score", "run", "event", "type", *FEATURES])
        writer.writeheader()
        for rank, (index, score) in enumerate(candidates, start=1):
            writer.writerow({
                "rank": rank,
                "anomaly_score": f"{score:.6f}",
                **events[index],
                **dict(zip(FEATURES, values[index], strict=True)),
            })
    return len(candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--contamination", type=float, default=0.01)
    args = parser.parse_args()
    if not 0 < args.contamination < 0.5:
        parser.error("--contamination must be between 0 and 0.5")
    count = score_events(args.input, args.output, args.contamination)
    print(f"Ranked {count} candidate outliers from {args.input}")
    print(f"Wrote results to {args.output}")
    print("These are statistical outliers in the selected sample, not confirmed discoveries.")


if __name__ == "__main__":
    main()
