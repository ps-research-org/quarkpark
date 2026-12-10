from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import os
import re
import json
import time

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="QuarkPark API", version="0.1.0")
project_root = Path(__file__).resolve().parents[2]
catalog_path = project_root / "data" / "sources" / "catalog.json"
default_data_root = project_root / "data" / "sources" / "cern" / "processed" / "dimuon-2010"
job_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="quarkpark-job")
jobs: dict[str, dict] = {}
jobs_lock = Lock()


def load_datasets() -> list[dict]:
    return json.loads(catalog_path.read_text(encoding="utf-8"))["datasets"]


def dataset_data_root(dataset_id: str) -> Path:
    dataset = next((item for item in load_datasets() if item["id"] == dataset_id), None)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset_id == "cern-cms-dimuon-2010-education" and os.getenv("QUARKPARK_DATA_DIR"):
        return Path(os.environ["QUARKPARK_DATA_DIR"])
    return project_root / dataset["processed_path"]


def read_json_file(path: Path, description: str) -> dict:
    if not path.is_file():
        raise HTTPException(status_code=503, detail=f"Processed {description} is not available")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/datasets")
def datasets() -> dict:
    results = []
    for item in load_datasets():
        root = dataset_data_root(item["id"])
        available = item.get("display_supported", False) and (root / "events.json").is_file()
        results.append({
            "id": item["id"],
            "title": item["title"],
            "experiment": item["experiment"],
            "year": item["year"],
            "energyTeV": item["energy_tev"],
            "displayAvailable": available,
            "fetchAvailable": bool(item.get("fetch_filters")),
            "pipelineAvailable": bool(item.get("pipeline_module")),
            "approximateSize": item.get("approximate_size", "Size unknown"),
            "fetchReason": None if item.get("fetch_filters") else "A file selection must be configured first.",
            "processReason": None if item.get("pipeline_module") else "A dataset-specific processing pipeline is not available yet.",
        })
    return {"datasets": results}


def _run_job(job_id: str, dataset: dict, action: str) -> None:
    def update(percent: float, message: str, stage: str | None = None) -> None:
        with jobs_lock:
            job = jobs[job_id]
            job["percent"] = max(job["percent"], min(100, round(percent, 1)))
            job["message"] = message
            if stage:
                job["stage"] = stage

    try:
        with jobs_lock:
            jobs[job_id]["status"] = "running"
            jobs[job_id]["stage"] = "fetch"
            jobs[job_id]["message"] = "Preparing download"

        # Import after the thread starts to keep API startup lightweight.
        from quarkpark.data_cli import fetch_dataset
        fetch_dataset(dataset, progress=lambda percent, message: update(percent if action == "fetch" else percent * 0.5, message, "fetch"))
        if action == "fetch-process":
            update(50, "Download complete · starting pipeline", "process")
            source = project_root / dataset["local_path"]
            output = project_root / dataset["processed_path"]
            from quarkpark.pipeline import process
            process(source, output, progress=lambda percent, message: update(50 + percent * 0.5, message, "process"))
        update(100, "Complete", "complete")
        with jobs_lock:
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["finishedAt"] = time.time()
    except BaseException as error:
        with jobs_lock:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["stage"] = "failed"
            jobs[job_id]["error"] = str(error)
            jobs[job_id]["message"] = "Job failed"
            jobs[job_id]["finishedAt"] = time.time()


def _start_job(dataset_id: str, action: str) -> dict:
    dataset = next((item for item in load_datasets() if item["id"] == dataset_id), None)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if not dataset.get("fetch_filters"):
        raise HTTPException(status_code=400, detail="No downloadable file selection is configured for this dataset")
    if action == "fetch-process" and not dataset.get("pipeline_module"):
        raise HTTPException(status_code=400, detail="No processing pipeline is configured for this dataset")
    with jobs_lock:
        if any(job["datasetId"] == dataset_id and job["status"] in {"queued", "running"} for job in jobs.values()):
            raise HTTPException(status_code=409, detail="A job is already running for this dataset")
        job_id = f"job-{int(time.time() * 1000)}-{len(jobs) + 1}"
        jobs[job_id] = {
            "id": job_id,
            "datasetId": dataset_id,
            "action": action,
            "status": "queued",
            "stage": "queued",
            "percent": 0,
            "message": "Queued",
            "createdAt": time.time(),
        }
    job_pool.submit(_run_job, job_id, dataset, action)
    return {"jobId": job_id}


@app.post("/api/datasets/{dataset_id}/fetch")
def start_fetch(dataset_id: str) -> dict:
    return _start_job(dataset_id, "fetch")


@app.post("/api/datasets/{dataset_id}/fetch-process")
def start_fetch_process(dataset_id: str) -> dict:
    return _start_job(dataset_id, "fetch-process")


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    with jobs_lock:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return dict(job)


@app.get("/api/events")
def events() -> dict:
    return read_json_file(default_data_root / "events.json", "event index")


@app.get("/api/datasets/{dataset_id}/events")
def dataset_events(dataset_id: str) -> dict:
    return read_json_file(dataset_data_root(dataset_id) / "events.json", "event index")


@app.get("/api/histogram")
def histogram() -> dict:
    return read_json_file(default_data_root / "mass-histogram.json", "histogram")


@app.get("/api/datasets/{dataset_id}/histogram")
def dataset_histogram(dataset_id: str) -> dict:
    return read_json_file(dataset_data_root(dataset_id) / "mass-histogram.json", "histogram")


@app.get("/api/events/{event_id}")
def event(event_id: str) -> Response:
    if not re.fullmatch(r"run-\d+-event-\d+", event_id):
        raise HTTPException(status_code=400, detail="Invalid event identifier")
    event_path = default_data_root / "events" / f"{event_id}.json.gz"
    if not event_path.is_file():
        raise HTTPException(status_code=404, detail="Event not found")
    return Response(event_path.read_bytes(), media_type="application/json", headers={"Content-Encoding": "gzip"})


@app.get("/api/datasets/{dataset_id}/events/{event_id}")
def dataset_event(dataset_id: str, event_id: str) -> Response:
    if not re.fullmatch(r"run-\d+-event-\d+", event_id):
        raise HTTPException(status_code=400, detail="Invalid event identifier")
    event_path = dataset_data_root(dataset_id) / "events" / f"{event_id}.json.gz"
    if not event_path.is_file():
        raise HTTPException(status_code=404, detail="Event not found")
    return Response(event_path.read_bytes(), media_type="application/json", headers={"Content-Encoding": "gzip"})


web_dist = project_root / "web" / "dist"
if web_dist.is_dir():
    assets = web_dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        requested = web_dist / path
        if path and requested.is_file() and requested.resolve().is_relative_to(web_dist.resolve()):
            return FileResponse(requested)
        return FileResponse(web_dist / "index.html")
