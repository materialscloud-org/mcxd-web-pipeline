# fermisurf

Source data: `mc3d_3materials_20261209/` (see its `README.md` and `manifest.json`).

## base.json

Generate it with `python scripts/gen.py`. It reads only `manifest.json`.

```json
"mc3d-10370": {
  "fermi_levels": [
    {"shift_eV": -0.05, "energy_eV": 11.853021, "bands": [7, 8, 9]},
    {"shift_eV": 0.0,   "energy_eV": 11.903022, "bands": [7, 8, 9]},
    {"shift_eV": 0.05,  "energy_eV": 11.953023, "bands": [7, 8, 9]}
  ]
}
```

- `energy_eV`: the Fermi energy SKEAF used at this shift. Draw the isosurface at this value.
  Do not use the `Fermi Energy` in the BXSF header: it differs by a few meV.
- `bands`: the BXSF band indices that cross this energy. Only these have a Fermi surface.

## BXSF files

`mcxd-web-pipeline mc3d run-fermisurf-bxsf` takes `wjl.bxsf` from each `bxsf.7z` in the manifest,
rounds the band energies to 3 decimals (1 meV) and leaves everything else unchanged. It then
brotli-compresses the file and uploads it to

    s3://mc-discover-mcxd-public/mc3d/pbesol-v1_fermisurf/dev/<mc3d-id>.bxsf

with `Content-Encoding: br`, so a browser `fetch` receives plain BXSF text.
