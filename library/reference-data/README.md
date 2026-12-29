# Fitting reference data

Published and measured fitting pressure-loss data, one JSON file per source, fitting and path. These are **evidence**
for selecting and checking references (`documentation/Reference-Selection-Criteria.md`), not library coefficients: the
network solver never reads them. Library coefficients stay in `library/approved` (`fitting-record.v1`).

Format: `python/samfoam/schema/reference-dataset.v1.schema.json` (SAM type tag
`SAM.Analytical.OpenFoam.ReferenceDataset`; no C# class yet). Each dataset holds:

- `source`, `lineage` (what it copies, whether it is independent), `licensing`;
- `fitting` (type, shape, path, fixed geometry, same names as `fitting-record.v1`);
- `convention` (gross, excess or local coefficient; total or static pressure; reference velocity);
- `extraction` (table, vector or raster digitizing, correlation; status; uncertainty);
- `variables` (name, unit, whether derived) and `series` of rows, with per-series `constants` (e.g. a chart's curve
  parameter).

New sources need no schema change: add a file with the variables the source has.

## Licensing: shared and local stores

| Store | Folder | Content |
| --- | --- | --- |
| shared | `library/reference-data/` (committed) | Every dataset's metadata. Values only where `licensing.redistribution` is `permitted`; otherwise `data_withheld: true` and no rows. |
| local | `library/reference-data/local/` (git-ignored) | Full values of any dataset, for the owner's own evaluation. Never commit it; copy it between machines by hand. |

`unknown` licences are treated as not permitted. A dataset moves to shared values only after the owner has confirmed
the terms (for example written permission from the manufacturer).

```bash
cd python && python -m pip install -e .[library]
python -c "from pathlib import Path; from samfoam import reference_data as rd; \
s = rd.load_store(Path('../library/reference-data')); \
l = rd.load_store(Path('../library/reference-data/local'), 'local') if Path('../library/reference-data/local').is_dir() else []; \
print(sum(len(rd.to_rows(d)) for d in rd.merge_local(s, l)), 'rows')"
```

## Source labels

| Label | Source |
| --- | --- |
| LS | Lindab Sweden datasheets (Swedish editions) |
| AP | ALNOR Poland catalogue |
| ITO | Ito (1960) bend correlation, evaluated by SAM |
| IDL | Idelchik, diagram 6-1 (secondary transcription) |
| RECK | Recknagel handbook (via Zmrhal & Schwarzer 2009) |
| SAB | Sabiniak (2022), Politechnika Łódzka |
| AERO | Aerotechnik design guide |
| ZMR | Zmrhal & Schwarzer (2009) CFD |
| ASH | ASHRAE Duct Fitting Database (quoted value) |
| TUE | van Druenen et al. (2022), TU/e and U Antwerp, measured |
