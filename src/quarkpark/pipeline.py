"""Prepare CERN dimuon source files for the QuarkPark web application."""

from __future__ import annotations

import argparse
import ast
import bz2
import csv
import gzip
import io
import json
import lzma
import math
import re
import tarfile
import zipfile
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

DEFAULT_SOURCE = Path("data/sources/cern/raw/dimuon-2010")
DEFAULT_OUTPUT = Path("data/sources/cern/processed/dimuon-2010")
MASS_MIN = 2.0
MASS_MAX = 110.0
MASS_BIN_WIDTH = 1.0
EXPECTED_ADLER32 = {"dimuon.csv": "b47f7436", "dimuon_0.ig": "33d04cc9"}


def parse_event_payload(payload: bytes) -> dict:
    """Parse the Python-literal event records used inside CMS .ig files."""
    source = payload.decode("utf-8")
    source = re.sub(r"(?<![\w\"])(?:nan|NaN)(?![\w\"])", "None", source)
    value = ast.literal_eval(source)
    if not isinstance(value, dict):
        raise ValueError("Event payload root must be an object")
    return value


def serialize_value(value):
    """Convert tuples recursively so vector coordinates become JSON arrays."""
    if isinstance(value, tuple):
        return [serialize_value(item) for item in value]
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {key: serialize_value(item) for key, item in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def open_compressed(path: Path) -> BinaryIO:
    """Open a standalone compressed file by magic bytes, independent of suffix."""
    raw = path.open("rb")
    signature = raw.read(8)
    raw.seek(0)
    if signature.startswith(b"\x1f\x8b"):
        return gzip.GzipFile(fileobj=raw)
    if signature.startswith(b"BZh"):
        return bz2.BZ2File(raw)
    if signature.startswith(b"\xfd7zXZ\x00"):
        return lzma.LZMAFile(raw)
    if signature.startswith(b"\x28\xb5\x2f\xfd"):
        try:
            import zstandard
        except ImportError as error:
            raw.close()
            raise RuntimeError("Zstandard input requires `pip install zstandard`") from error
        return zstandard.ZstdDecompressor().stream_reader(raw)
    return raw


def iter_event_payloads(path: Path) -> Iterator[tuple[str, bytes]]:
    """Yield event members from ZIP/TAR archives or a standalone compressed file."""
    with path.open("rb") as probe:
        signature = probe.read(8)

    if signature.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if member.is_dir() or not member.filename.startswith("Events/"):
                    continue
                yield member.filename, archive.read(member)
        return

    if tarfile.is_tarfile(path):
        with tarfile.open(path, mode="r:*") as archive:
            for member in archive:
                if not member.isfile() or not member.name.startswith("Events/"):
                    continue
                stream = archive.extractfile(member)
                if stream is not None:
                    yield member.name, stream.read()
        return

    with open_compressed(path) as stream:
        yield path.name, stream.read()


def event_identity(name: str, event: dict) -> tuple[str, str]:
    match = re.search(r"Events/Run_(\d+)/Event_(\d+)$", name)
    if match:
        return match.group(1), match.group(2)
    event_record = event.get("Collections", {}).get("Event_V2", [])
    if event_record and len(event_record[0]) >= 2:
        return str(event_record[0][0]), str(event_record[0][1])
    raise ValueError(f"Could not determine run and event identifiers for {name}")


def verify_checksum(path: Path) -> None:
    checksum = 1
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            checksum = zlib.adler32(chunk, checksum)
    actual = f"{checksum & 0xffffffff:08x}"
    expected = EXPECTED_ADLER32.get(path.name)
    if expected is not None and actual != expected:
        raise ValueError(f"Checksum mismatch for {path.name}: expected {expected}, got {actual}")


def process(
    source_dir: Path,
    output_dir: Path,
    progress: Callable[[float, str], None] | None = None,
) -> dict:
    if progress:
        progress(0, "Checking source files")
    csv_path = source_dir / "dimuon.csv"
    display_path = source_dir / "dimuon_0.ig"
    if not csv_path.is_file() or not display_path.is_file():
        raise FileNotFoundError(f"Expected dimuon.csv and dimuon_0.ig in {source_dir}")
    verify_checksum(csv_path)
    verify_checksum(display_path)
    if progress:
        progress(8, "Checksums verified")

    event_dir = output_dir / "events"
    event_dir.mkdir(parents=True, exist_ok=True)
    display_events = {}
    for name, payload in iter_event_payloads(display_path):
        event = parse_event_payload(payload)
        run, number = event_identity(name, event)
        key = (run, number)
        display_events[key] = event
    if progress:
        progress(16, f"Read {len(display_events):,} display events")

    bin_count = int((MASS_MAX - MASS_MIN) / MASS_BIN_WIDTH)
    counts = [0] * bin_count
    matched = {}
    rows = 0
    # Count rows up front so the processing progress reflects the actual scan.
    with io.TextIOWrapper(open_compressed(csv_path), encoding="utf-8-sig", newline="") as count_source:
        total_rows = max(1, sum(1 for _ in count_source) - 1)
    with io.TextIOWrapper(open_compressed(csv_path), encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, skipinitialspace=True)
        reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
        for row in reader:
            rows += 1
            mass = float(row["M"])
            if MASS_MIN <= mass < MASS_MAX:
                counts[int((mass - MASS_MIN) / MASS_BIN_WIDTH)] += 1
            key = (row["Run"].strip(), row["Event"].strip())
            if key in display_events:
                matched[key] = {
                    "type": row["Type"],
                    "muons": [
                        {"energy": float(row[f"E{i}"]), "px": float(row[f"px{i}"]),
                         "py": float(row[f"py{i}"]), "pz": float(row[f"pz{i}"]),
                         "pt": float(row[f"pt{i}"]), "eta": float(row[f"eta{i}"]),
                         "phi": float(row[f"phi{i}"]), "charge": int(float(row[f"Q{i}"]))}
                        for i in (1, 2)
                    ],
                    "invariantMassGeV": mass,
                }
            if progress and rows % 10000 == 0:
                progress(16 + 70 * min(rows / total_rows, 1), f"Scanning CSV rows · {rows:,} / {total_rows:,}")

    index = []
    for (run, number), event in display_events.items():
        identity = f"run-{run}-event-{number}"
        event_file = event_dir / f"{identity}.json.gz"
        with gzip.open(event_file, "wt", encoding="utf-8", compresslevel=6) as output:
            json.dump(serialize_value(event), output, separators=(",", ":"), allow_nan=False)
        index.append({
            "id": identity,
            "run": int(run),
            "event": int(number),
            "eventData": f"events/{event_file.name}",
            "analysis": matched.get((run, number)),
        })
        if progress and len(index) % 10 == 0:
            progress(86 + 10 * len(index) / max(len(display_events), 1), f"Writing event files · {len(index):,} / {len(display_events):,}")

    histogram = {
        "source": "CERN Open Data record 303",
        "observable": "dimuon invariant mass",
        "unit": "GeV",
        "binWidth": MASS_BIN_WIDTH,
        "range": [MASS_MIN, MASS_MAX],
        "counts": counts,
        "rows": rows,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "mass-histogram.json").write_text(json.dumps(histogram, indent=2) + "\n")
    (output_dir / "events.json").write_text(json.dumps({"events": index}, indent=2) + "\n")
    if progress:
        progress(100, "Processing complete")
    return {"csvRows": rows, "displayEvents": len(display_events), "matchedEvents": len(matched)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    summary = process(args.source_dir, args.output_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
