#!/usr/bin/env python
"""Generate fermisurf ``base.json`` from the dataset ``manifest.json``.

Usage: python scripts/gen.py  (run from anywhere; paths are relative to this file)
"""

import json
from pathlib import Path

SECTION = Path(__file__).resolve().parent.parent
MANIFEST = SECTION / "mc3d_3materials_20261209" / "manifest.json"


def fermi_levels(runs):
    """One entry per Fermi shift; every SKEAF run at a shift must agree on E_F and bands."""
    levels = {}
    for r in runs:
        level = {
            "shift_eV": r["fermi_shift_eV"],
            "energy_eV": round(r["fermi_energy_used_by_skeaf_eV"], 6),
            "bands": r["bands_crossing_fermi"],
        }
        assert levels.setdefault(r["fermi_shift_eV"], level) == level, level
    return sorted(levels.values(), key=lambda lv: lv["shift_eV"])


def main():
    base = {
        entry["mc3d_id"].split("/")[0]: {"fermi_levels": fermi_levels(entry["skeaf_runs"])}
        for entry in json.loads(MANIFEST.read_text())
    }
    with open(SECTION / "base.json", "w") as fh:
        json.dump(base, fh, indent=2)
        fh.write("\n")
    print(f"Wrote {len(base)} entries to {SECTION / 'base.json'}")


if __name__ == "__main__":
    main()
