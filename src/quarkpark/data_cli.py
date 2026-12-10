"""Select, fetch, and analyze datasets registered in data/sources/catalog.json."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from collections.abc import Callable


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_catalog() -> list[dict]:
    path = project_root() / "data" / "sources" / "catalog.json"
    return json.loads(path.read_text(encoding="utf-8"))["datasets"]


def choose_dataset(dataset_id: str | None) -> dict:
    datasets = load_catalog()
    if dataset_id:
        for dataset in datasets:
            if dataset["id"] == dataset_id:
                return dataset
        raise SystemExit(f"Unknown dataset '{dataset_id}'. Run `quarkpark data list` to see choices.")

    if not sys.stdin.isatty():
        raise SystemExit("Choose a dataset ID. Run `quarkpark data list` to see choices.")
    print("Available datasets")
    for index, dataset in enumerate(datasets, start=1):
        print(f"{index}. {dataset['title']} [{dataset['id']}]")
    answer = input("Select a dataset number: ").strip()
    try:
        return datasets[int(answer) - 1]
    except (ValueError, IndexError):
        raise SystemExit("Please enter one of the listed dataset numbers.") from None


def list_datasets() -> None:
    for dataset in load_catalog():
        fetch_state = "fetchable" if dataset.get("fetch_filters") else "fetch plan needed"
        view_state = "viewer ready" if dataset.get("display_supported") else "viewer converter needed"
        analysis_state = "analysis ready" if dataset.get("analysis_module") else "analysis script needed"
        print(f"{dataset['id']}\n  {dataset['title']}\n  {fetch_state} · {view_state} · {analysis_state}")


def fetch_dataset(dataset: dict, progress: Callable[[float, str], None] | None = None) -> None:
    filters = dataset.get("fetch_filters", [])
    if not filters:
        raise SystemExit(f"No specific file selection is configured yet for {dataset['title']}.")
    if shutil.which("cernopendata-client") is None:
        raise SystemExit("Install the CERN download tool with `pip install -r requirements-data.txt`.")

    root = project_root()
    destination = root / dataset["local_path"]
    destination.mkdir(parents=True, exist_ok=True)
    missing = [name for name in filters if not (destination / name).is_file()]
    if not missing:
        print(f"Selected files are already present in {dataset['local_path']}")
        if progress:
            progress(100.0, "Selected files already present")
        return

    expected_sizes = {item["name"]: item["size_bytes"] for item in dataset.get("file_specs", [])}
    total_size = sum(expected_sizes.get(name, 0) for name in missing)
    with tempfile.TemporaryDirectory(prefix="quarkpark-cern-") as staging:
        command = [
            "cernopendata-client", "download-files",
            "--recid", str(dataset["record_id"]),
            "--filter-name", ",".join(missing),
            "--server", "https://opendata.cern.ch",
            "--verify",
        ]
        log_path = Path(staging) / "download.log"
        with log_path.open("w+b") as log:
            process = subprocess.Popen(command, cwd=staging, stdout=log, stderr=subprocess.STDOUT)
            download_dir = Path(staging) / str(dataset["record_id"])
            while process.poll() is None:
                downloaded = sum(
                    (download_dir / name).stat().st_size
                    for name in missing
                    if (download_dir / name).is_file()
                )
                percent = min(99.0, 100 * downloaded / total_size) if total_size else 0.0
                if progress:
                    progress(percent, f"Downloading CERN files · {downloaded / 1_000_000:.1f} / {total_size / 1_000_000:.1f} MB")
                time.sleep(0.4)
        if process.returncode:
            details = log_path.read_text(errors="replace")[-2000:]
            raise RuntimeError(f"CERN download failed. {details}")
        downloaded = Path(staging) / str(dataset["record_id"])
        for name in missing:
            source = downloaded / name
            if not source.is_file():
                raise FileNotFoundError(f"CERN downloader did not produce expected file {name}")
            shutil.move(str(source), destination / name)
    print(f"Fetched {len(missing)} file(s) into {dataset['local_path']}")
    if progress:
        progress(100.0, "Fetch complete")


def analyze_dataset(dataset: dict) -> None:
    module = dataset.get("analysis_module")
    if not module:
        raise SystemExit(f"No analysis script is configured yet for {dataset['title']}.")
    command = [sys.executable, "-m", module]
    subprocess.run(command, cwd=project_root(), env={**os.environ, "PYTHONPATH": str(project_root() / "src")}, check=True)
