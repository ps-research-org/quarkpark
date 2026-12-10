# Data sources and retrieval

## Layout

Put each provider under `data/sources/<provider>/`. Keep a source manifest and retrieval code alongside provider specific notes. Use `raw/` for original downloads, `interim/` for conversion outputs, and `processed/` for small web ready files. These directories are ignored by Git. Commit only manifests, scripts, schemas, and documentation.

## CERN Open Data

The first prototype can use CMS education and outreach samples:

- Record [303](https://opendata.cern.ch/record/cms-303) contains a CSV sample of 100,000 dimuon events in the 2–110 GeV invariant mass range. This is the simplest starting point for histogram analysis and a potential web demo.
- Record [72](https://opendata.cern.ch/record/72) and the CMS event display expose the `dimuon_0.ig` teaching sample, documented as a collection of 100 events. `.ig` files contain JSON suitable for event display. Confirm the precise downloadable file URL and schema from the record before building a parser.
- Record [31111](https://opendata.cern.ch/record/31111) is a 2011 Run A DoubleMu NanoAOD-like research ntuple. CERN documents direct download and XRootD access. This is a later analysis source and is substantially larger than the education sample.

Downloads do not need to be manual. CERN's `cernopendata-client` can list record file locations and download selected files. A reproducible fetch script should pin record IDs and file filters, save into `data/sources/cern/raw/`, log source URLs and checksums, and skip files already verified. For ROOT data, XRootD can stream selected files when local downloads are inconvenient. Do not fetch the multi-terabyte primary AOD dataset for the initial prototype.

The browser should not fetch CERN files directly. Cross origin rules, large payloads, and source availability make that brittle. Fetch and transform data in a Python script or backend job, then serve compact processed JSON from the same FastAPI app as the frontend. Vite proxies `/api` locally, while the Railway container serves the built React app and API on one origin. This avoids production CORS configuration.

Run the initial conversion with `PYTHONPATH=src python -m quarkpark.pipeline`. It reads the dimuon CSV and `.ig` sample and writes a histogram, a joined event index, and one gzip-compressed JSON document per display event to `data/sources/cern/processed/dimuon-2010/`. The `.ig` format is a ZIP archive whose event documents use Python-like tuple syntax and may contain `nan`, so the converter parses those literals and emits standard JSON arrays and null values. ZIP and TAR event archives are supported. Standalone gzip, bzip2, xz, and zstd streams are detected by their file signatures. Zstandard input needs the optional `zstandard` Python package.

An exploratory anomaly ranking is available with `pip install -r requirements-analysis.txt` followed by `PYTHONPATH=src python -m quarkpark.anomaly`. It uses Isolation Forest over dimuon mass, both muon transverse momenta and pseudorapidities, and wrapped azimuthal separation. The output ranks statistical outliers within this education sample for inspection. It does not classify detector malfunctions or establish new physics.

`data/sources/catalog.json` drives `quarkpark data list` and `quarkpark data fetch <dataset-id>`. Fetch filters are explicit in the catalog so the command downloads a deliberate file selection instead of every file in a record. `quarkpark analyze <dataset-id>` runs the analysis module registered for that dataset. Omitting the ID prompts for a dataset in an interactive terminal. Other dataset records remain selectable for fetching as configured, while analysis and event-display support are enabled only when a compatible processor exists.

The web interface also has per-dataset **Fetch** and **Fetch & Process** actions. Fetch downloads the selected catalog files; Fetch & Process then runs the dataset's registered pipeline. Both report background-job progress. A processing action is available only when `pipeline_module` is configured. Dataset sizes are shown before fetching because the catalog includes merged files ranging from roughly 2.24 GB to 246.6 GB; the browser sends requests to QuarkPark's API, not directly to CERN.

In Railway, downloaded and processed files are written to the service filesystem. That filesystem is not durable across service replacement unless a Railway volume is mounted for the raw and processed data directories. The catalog itself is copied into the image, so a future volume should not mask `/app/data/sources/catalog.json`.

Before treating the education CSV and `.ig` collection as a unified dataset, check their event identifiers and provenance. If they do not map one-to-one, keep the histogram and event display as separate sample views.

## Adding providers

Add a sibling directory such as `data/sources/atlas/` or `data/sources/custom/` when another suitable collection is found. Keep provider-specific retrieval and conversion isolated. Shared normalized outputs should follow schemas documented under `docs/schemas/`.
