#!/usr/bin/env python
"""Round the BXSF band energies to shrink them, brotli-compress and upload to S3.

The file is otherwise unchanged: header, grid and line layout are kept as they are.
"""

import json
import re
import tempfile
from pathlib import Path

import brotli
import py7zr
from tqdm import tqdm

from mcxd_web_pipeline.config import CONFIG
from mcxd_web_pipeline.mc_mongo_injector import get_data_folder
from mcxd_web_pipeline.s3_utils import upload_file_to_s3

DATASET_DIR = (
    get_data_folder("mc3d") / "pbesol-v1" / "fermisurf" / "mc3d_3materials_20261209"
)
BXSF_FILE_NAME = "wjl.bxsf"
S3_PREFIX = "mc3d/pbesol-v1_fermisurf/dev"

# 1 meV: well below the SKEAF smearing (10 meV) and the ±50 meV Fermi shifts.
# Brotli size of AgN: 1.63 MB unrounded, 0.80 MB at 4 decimals, 0.66 MB at 3.
DECIMALS = 5
# Band energies are the only numbers written in exponent form (header values are not).
BAND_ENERGY = re.compile(r"-?\d+\.\d+e[+-]\d+")


def round_bxsf(text: str, decimals: int = DECIMALS) -> str:
    # "+ 0.0" turns -0.0 into 0.0, so no "-0.000" appears
    return BAND_ENERGY.sub(
        lambda m: f"{round(float(m.group()), decimals) + 0.0:.{decimals}f}", text
    )


def process_and_upload(archive_path, mc3d_id: str, quality: int = 11):
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        with py7zr.SevenZipFile(archive_path, mode="r") as z:
            z.extractall(path=tmpdir)
        bxsf_path = tmpdir / BXSF_FILE_NAME
        if not bxsf_path.exists():
            raise FileNotFoundError(f"{BXSF_FILE_NAME} not in {archive_path}")

        br_path = tmpdir / f"{mc3d_id}.bxsf.br"
        text = round_bxsf(bxsf_path.read_text())
        br_path.write_bytes(brotli.compress(text.encode(), quality=quality))
        upload_file_to_s3(
            str(br_path),
            CONFIG["s3"]["public_bucket"],
            f"{S3_PREFIX}/{mc3d_id}.bxsf",
            {"ContentType": "text/plain", "ContentEncoding": "br"},
        )


def convert_and_upload_all():
    """
    Round, compress and upload every BXSF listed in the dataset manifest.
    # check at https://rgw.cscs.ch/matcloud:mc-discover-mcxd-public/mc3d/pbesol-v1_fermisurf/dev/mc3d-10370.bxsf
    """
    manifest = json.loads((DATASET_DIR / "manifest.json").read_text())
    print(f"Uploading {len(manifest)} BXSF files from {DATASET_DIR} to {S3_PREFIX}")
    for entry in tqdm(manifest):
        process_and_upload(
            DATASET_DIR / entry["bxsf_file"], entry["mc3d_id"].split("/")[0]
        )
