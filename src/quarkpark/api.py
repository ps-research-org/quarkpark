from pathlib import Path
import os
import re
import json

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="QuarkPark API", version="0.1.0")
project_root = Path(__file__).resolve().parents[2]
catalog_path = project_root / "data" / "sources" / "catalog.json"
default_data_root = project_root / "data" / "sources" / "cern" / "processed" / "dimuon-2010"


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
        })
    return {"datasets": results}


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
