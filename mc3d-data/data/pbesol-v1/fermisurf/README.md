# fermisurf

Source data: `mc3d_3materials_20261209/` (see its `README.md` and `manifest.json`).

## base.json

Generate it with `python scripts/gen.py`. It reads only `manifest.json`.

```json
"mc3d-10370": {
  "fermi_levels": [
    {
      "shift_eV": 0.0,
      "energy_eV": 11.903022,
      "bands": [7, 8, 9],
      "skeaf_workchains": [
        {
          "mf_path": "100_110",
          "skeaf_wc_uuid": "...",
          "bands": [{"band_number": 7, "frequency_arraydata_uuid": "..."}, ...]
        },
        ...
      ]
    },
    ... (one entry each for -0.05, 0.0, +0.05 eV)
  ]
}
```

- `energy_eV`: the Fermi energy SKEAF used at this shift. Draw the isosurface at this value.
  Do not use the `Fermi Energy` in the BXSF header: it differs by a few meV.
- `bands`: the BXSF band indices that cross this energy. Only these have a Fermi surface.
- `skeaf_workchains`: one per magnetic-field path. `frequency_arraydata_uuid` is the AiiDA
  `ArrayData` with the dHvA frequencies (`freq`, `theta`, `phi`, ...) for that band, served by
  the `mc3d-pbesol-v1-fermisurf` AiiDA REST API.

## BXSF files

`mcxd-web-pipeline mc3d run-fermisurf-bxsf` takes `wjl.bxsf` from each `bxsf.7z` in the manifest,
rounds the band energies to 3 decimals (1 meV) and leaves everything else unchanged. It then
brotli-compresses the file and uploads it to

    s3://mc-discover-mcxd-public/mc3d/pbesol-v1_fermisurf/dev/<mc3d-id>.bxsf

with `Content-Encoding: br`, so a browser `fetch` receives plain BXSF text.
