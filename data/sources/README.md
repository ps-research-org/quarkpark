# Data source registry

`catalog.json` is the machine-readable catalog of candidate public datasets and their use in QuarkPark. It records source metadata and priority. It does not automatically trigger downloads. Each provider gets its own directory below `data/sources/`, and source files stay under that provider's `raw/`, `interim/`, and `processed/` directories.

The CERN list is curated rather than exhaustive. Add a catalog entry only after checking the official record, available file formats, access route, license, and approximate data volume. Keep large source files out of Git.
