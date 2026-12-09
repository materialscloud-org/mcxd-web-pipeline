#!/usr/bin/env python3
"""Regenerate base.json from the supplied results export and the contributed AiiDA archives.

Splittings, band gaps and the U values yielding altermagnetism come from the results export: the
archives hold neither the full-Brillouin-zone calculations nor the initial Hubbard-U scan. The
magnetic energy difference and the workflow UUIDs come from the archives, so every provenance link
resolves in the published data.
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

import numpy as np
import spglib
from aiida import load_profile, orm
from aiida.orm.nodes.data.structure import get_formula
from aiida.storage.sqlite_zip.backend import SqliteZipBackend
from aiida.storage.sqlite_zip.migrator import get_schema_version_head, migrate
from aiida.storage.sqlite_zip.utils import read_version

ROOT = Path(__file__).resolve().parents[1]
CORE_BASE = ROOT.parent / "core" / "base.json"

SCREENING_GROUP = "screened_2D_altermagnets"
BANDS_GROUP = "refined_GSAM_PWBandsWorkChain"
SYMPREC = 1e-2  # Å; 1e-3 splits near-degenerate cases (e.g. mc2d-783, mc2d-1010) into lower groups


def open_archive(path, tmpdir):
    if read_version(path) != get_schema_version_head():
        migrated = Path(tmpdir) / path.name
        migrate(path, migrated, get_schema_version_head())
        path = migrated
    load_profile(SqliteZipBackend.create_profile(path), allow_switch=True)


def describe(structure):
    """Hill formula and space-group number from raw structure attributes.

    Works on HubbardStructureData too, which loads as a plain node without aiida-quantumespresso.
    Spin sublattices (kinds such as Fe1/Fe2) are merged, giving the crystallographic space group.
    """
    attrs = structure.base.attributes
    symbols = {kind["name"]: kind["symbols"][0] for kind in attrs.get("kinds")}
    elements = [symbols[site["kind_name"]] for site in attrs.get("sites")]
    cell = np.array(attrs.get("cell"))
    positions = np.array([site["position"] for site in attrs.get("sites")])
    fractional = np.linalg.solve(cell.T, positions.T).T
    numbers = [sorted(set(elements)).index(element) for element in elements]
    dataset = spglib.get_symmetry_dataset((cell, fractional, numbers), symprec=SYMPREC)
    return get_formula(elements), dataset.number


def by_formula(entries):
    result = {}
    for formula, entry in entries:
        if formula in result:
            raise ValueError(f"Two workflows share formula {formula}; cannot map them to MC2D IDs")
        result[formula] = entry
    return result


def energy_difference(workchain):
    """(E_NAM,min - E_AM,min) / N_mag in meV per magnetic atom, at the unrelaxed structure.

    Non-altermagnetic states are every computed configuration outside the workflow's
    altermagnet_or_compensated_ferrimagnet output, as in arXiv:2608.02925 Table 1.
    """
    outputs = workchain.base.links.get_outgoing()
    configs = outputs.get_node_by_label("all_structures_dict").get_dict().values()
    am_output = outputs.get_node_by_label("altermagnet_or_compensated_ferrimagnet_dict").get_dict().values()

    def key(config):
        return config["Total_energy_in_eV"], tuple(config["spin_config"])

    am_keys = {key(config) for config in am_output}
    am = min((c for c in configs if key(c) in am_keys), key=lambda c: c["Total_energy_in_eV"])
    nam = min((c for c in configs if key(c) not in am_keys), key=lambda c: c["Total_energy_in_eV"])
    n_magnetic = sum(spin != "n" for spin in am["spin_config"])
    return round((nam["Total_energy_in_eV"] - am["Total_energy_in_eV"]) / n_magnetic * 1000, 1)


def load_screening(path, tmpdir):
    """Map Hill formula -> screening workflow UUID, Hubbard U, energy difference and starting space group."""
    open_archive(path, tmpdir)
    entries = []
    for wc in orm.load_group(SCREENING_GROUP).nodes:
        inputs = wc.base.links.get_incoming()
        formula, space_group = describe(inputs.get_node_by_label("dataset"))
        (u_value,) = inputs.get_node_by_label("pw_scan__U_values").get_list()
        entries.append(
            (formula, {"uuid": wc.uuid, "U": u_value, "dE": energy_difference(wc), "space_group": space_group})
        )
    return by_formula(entries)


def load_bands(path, tmpdir):
    """Map Hill formula -> refined bands workflow UUID and refined space group."""
    open_archive(path, tmpdir)
    entries = []
    for wc in orm.load_group(BANDS_GROUP).nodes:
        formula, space_group = describe(wc.base.links.get_incoming().get_node_by_label("structure"))
        entries.append((formula, {"uuid": wc.uuid, "space_group": space_group}))
    return by_formula(entries)


def generate(source, screening, bands):
    rows = json.loads(source.read_text())
    if not isinstance(rows, list):
        raise ValueError("Source must be a list")
    core = json.loads(CORE_BASE.read_text())
    result = {}
    space_group_changes = []
    for row in rows:
        item = dict(row)
        key = item.pop("mc2d-ID")
        if not re.fullmatch(r"mc2d-[0-9]+", key):
            raise ValueError(f"Invalid ID: {key}")
        if key in result:
            raise ValueError(f"Duplicate ID: {key}")
        if key not in core:
            raise ValueError(f"{key} is not in the MC2D core dataset")
        formula = core[key]["general"]["formula_hill"]
        if formula not in screening or formula not in bands:
            raise ValueError(f"{key} ({formula}) has no workflow in the archives")
        # The formula match is only trusted if the archived U agrees with the reported one
        if round(screening[formula]["U"], 1) != item["self_consistent_hubbard_U_eV"]:
            raise ValueError(
                f"{key}: archived U {screening[formula]['U']} does not match reported "
                f"{item['self_consistent_hubbard_U_eV']}"
            )
        reported = item["space_group_number"]
        starting, refined = screening[formula]["space_group"], bands[formula]["space_group"]
        if reported not in (starting, refined):
            raise ValueError(
                f"{key}: reported space group {reported} matches neither the starting ({starting}) "
                f"nor the refined ({refined}) structure"
            )
        core_space_group = core[key]["general"]["space_group_number"]
        if reported != core_space_group:
            source = "starting" if reported == starting else "refined (symmetry lowered by relaxation)"
            space_group_changes.append(
                f"{key:10s} {formula:18s} core {core_space_group:3d} -> reported {reported:3d}  "
                f"[starting {starting}, refined {refined}; reported = {source}]"
            )
        # The export's competitor labels have no counterpart in the archive or the paper
        item.pop("competing_magnetic_state")
        for field, value in (
            ("altermagnets_workchain_uuid", screening[formula]["uuid"]),
            ("pw_bands_workchain_uuid", bands[formula]["uuid"]),
            ("delta_E_min_AM_NAM_meV_per_magnetic_atom", screening[formula]["dE"]),
        ):
            if item[field] != value:
                print(f"{key}: {field} {item[field]} -> {value} (from archive)")
            item[field] = value
        result[key] = item
    if space_group_changes:
        print(f"Space groups differing from MC2D core (spglib, symprec={SYMPREC}):")
        print("\n".join(space_group_changes))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "original_data/altermagnets_data.json")
    parser.add_argument(
        "--screening-archive", type=Path, default=ROOT / "original_data/screened_2D_altermagnets.aiida"
    )
    parser.add_argument(
        "--bands-archive", type=Path, default=ROOT / "original_data/refined_GSAM_PWBandsWorkChain.aiida"
    )
    parser.add_argument("--output", type=Path, default=ROOT / "base.json")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmpdir:
        screening = load_screening(args.screening_archive, tmpdir)
        bands = load_bands(args.bands_archive, tmpdir)
    result = generate(args.source, screening, bands)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"Generated {len(result)} records: {args.output}")
