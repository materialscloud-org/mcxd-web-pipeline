# Fermi surfaces and dHvA frequencies for 3 MC3D materials

| MC3D id | Formula | Space group | Bands at E_F | MF paths |
|---|---|---|---|---|
| mc3d-32486/pbesol-v1 | Rh4Sn4 | 198 | 25–28 | 100→110, 110→010, 110→111, 111→001, 110→101 |
| mc3d-20680/pbesol-v1 | Ga8N4V12 | 213 | 137–142 | 100→110, 110→111, 111→001, 110→101 |
| mc3d-10370/pbesol-v1 | AgN | 216 | 7–9 | 100→110, 110→010, 110→111, 111→001, 110→101 |

Each material has SKEAF runs at three Fermi levels: E_F − 50 meV, E_F, E_F + 50 meV.
That gives 15 + 12 + 15 = 42 runs in total. Space group 213 has fourfold axes, so it has
no 110→010 path.

## Files

- `fermisurf_mc3d_3materials.aiida`: AiiDA archive (aiida-core ≥ 2.6). Import it with
  `verdi archive import fermisurf_mc3d_3materials.aiida`. It holds the structures, the
  Wannier-interpolation (`WannierjlCalculation`) nodes and every `SkeafWorkChain`, with full
  provenance. Each of these nodes has the extra `mc3d_id`, e.g. `"mc3d-10370/pbesol-v1"`.
- `manifest.json`: the index. Read this first. For each material it gives the node UUIDs, the
  Fermi energies, and one entry per SKEAF run (Fermi shift × magnetic-field path) with the
  start and end angles and the UUIDs of the frequency arrays.
- `bxsf/<mc3d>_<formula>/bxsf.7z`: the Wannier-interpolated band energies on a k-grid in
  XCrySDen BXSF format, 7z-compressed. Use these to draw the Fermi surface. They are not in
  the AiiDA archive: AiiDA only records the remote path of the stash.

## Fermi surface

Take the isosurface of the BXSF bands at `fermi_energy_used_by_skeaf_eV` from the matching
`skeaf_runs` entry in `manifest.json`. That value is the unshifted E_F plus −0.05, 0 or +0.05 eV.
Use exactly this value so the surface matches the dHvA frequencies. It is computed from the
same BXSF with cold smearing at 0.01 eV, so it differs by a few meV from the Fermi energy
written in the BXSF header.

The band numbers ("Band 7/8/9") are band indices in the BXSF file. Only the bands listed in
`bands_crossing_fermi` have a Fermi surface.

## dHvA frequencies (SKEAF)

For each run and each band, `bands.<bandN>.frequency_arraydata_uuid` points to an `ArrayData` with these arrays:

| array | meaning |
|---|---|
| `freq` | extremal-orbit dHvA frequency, in kT |
| `theta`, `phi` | magnetic-field direction for each orbit (degrees) |
| `mstar` | effective mass |
| `curv` | curvature factor |
| `type` | orbit type (min/max) |
| `numorbcopy` | number of copies of the orbit |

There is one row per extremal orbit, so one field angle can appear several times (several
orbits). The rotation runs from `mf_start` to `mf_end` in `num_rotation` steps. For the plot,
use (theta, phi) on the x-axis as the rotation index, `freq` on the y-axis, and colour by band.

```python
from aiida import load_profile, orm
load_profile()
a = orm.load_node("<frequency_arraydata_uuid>")
freq, theta, phi = a.get_array("freq"), a.get_array("theta"), a.get_array("phi")
```

You can also read the archive in place, without importing it:
`load_profile(SqliteZipBackend.create_profile("fermisurf_mc3d_3materials.aiida"), allow_switch=True)`
(`from aiida.storage.sqlite_zip.backend import SqliteZipBackend`).

The raw SKEAF output files (`results_freqvsangle.out`, `results_orbitoutlines_invAng.out`, …)
are in the `retrieved` folder of each SKEAF calculation, also in the archive.
