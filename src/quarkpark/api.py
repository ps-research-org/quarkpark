from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="QuarkPark API", version="0.1.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


web_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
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
