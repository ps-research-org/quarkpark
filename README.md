# QuarkPark

Explore public particle collision data with a browser based event display and analysis tools.

## Project layout

- `data/sources/<source>/` holds source specific manifests, retrieval notes, and local data products. Large data files are ignored by Git.
- `src/quarkpark/` contains the Python API and data preparation code.
- `web/` contains the React, Vite, and Three.js client.
- `docs/` contains dataset documentation and architecture notes.

## Development

Requirements: Python 3.11+ and Node.js 20+.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd web && npm install && npm run dev
```

In another terminal, run the API with `uvicorn quarkpark.api:app --app-dir src --reload`. The Vite development server proxies `/api` requests to the API, so browser requests stay same-origin from the client's perspective.

Prepare the local CERN sample with `PYTHONPATH=src python -m quarkpark.pipeline`. The command writes a joined event index, compressed event JSON, and a dimuon mass histogram under `data/sources/cern/processed/dimuon-2010/`.

The event viewer has a play control that advances through the available display events. To install the exploratory anomaly-analysis dependencies, run `pip install -r requirements-analysis.txt`, then run `PYTHONPATH=src python -m quarkpark.anomaly`. This writes ranked statistical outlier candidates to the ignored processed-data folder.

The catalog-driven CLI can list, fetch, and analyze datasets. Install the project with `pip install -e .`, then install the CERN downloader with `pip install -r requirements-data.txt`. Run `quarkpark data list`, `quarkpark data fetch cern-cms-dimuon-2010-education`, or `quarkpark analyze cern-cms-dimuon-2010-education`. Leave off the dataset ID in `fetch` or `analyze` to choose interactively in a terminal.

To build the deployable image, run `docker build -t quarkpark .`. Railway can deploy the repository using the included Dockerfile. The container serves the built web client and API from one origin, avoiding production CORS configuration.

## Data

See [dataset sources and retrieval](docs/data-sources.md). Retrieved data stays local under `data/sources/` and is not committed.
