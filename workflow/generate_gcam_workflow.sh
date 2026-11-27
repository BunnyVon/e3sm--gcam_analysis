#!/bin/bash
# Generate the GCAM workflow JSON files.
#
# How to use:
#   1. Edit CASES below. Each entry is:
#        "LABEL=/path/to/case"
#      or, to choose a specific XML snapshot:
#        "LABEL=/path/to/case|/path/to/GCAMDBOutput_file.xml"
#   2. Run this script from any directory:
#        /global/cfs/cdirs/e3sm/feng809/v3.E3SM-GCAM/e3sm--gcam_analysis/generate_gcam_workflow.sh
#
# The case path may be the case root, run directory, or archive directory.
# Without an explicit XML file, the generator selects the newest
# GCAMDBOutput*.xml in the case's run directory.
#
# Existing JSON files are replaced because the script passes --force.

set -euo pipefail

# User settings: edit these values for the GCAM outputs to evaluate.
OUTPUT_DIRECTORY="./output"
WORKFLOW_DIRECTORY="${WORKFLOW_DIRECTORY:-}"

CASES=(
    "TER_FDBK=/pscratch/sd/f/feng809/e3sm_scratch/pm-cpu/v3.LR.SSP245_ZATM_TER_FDBK_INI_2015_20261110_n30p2_f09_EC30"
    "TER_DEG_FDBK=/pscratch/sd/e/esinha/e3sm_scratch/v3.LR.SSP245_ZATM_TER_DEG_FDBK_INI_2015_20261117_n30p2_f09_EC30"
    "TER_DEG_FDBK_READ=/pscratch/sd/a/avdivitt/e3sm_scratch/v3.LR.SSP245_ZATM_TER_DEG_FDBK_READ_INI_2016_20261116_n30p2_f09_EC30"
    "CONTROL=/pscratch/sd/a/avdivitt/e3sm_scratch/v3.LR.SSP245_ZATM_CONTROL_INI_2016_20261104_n30p2_f09_EC30"
)

# Advanced settings: normally no changes are needed below this line.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKFLOW_DIRECTORY="${WORKFLOW_DIRECTORY:-${SCRIPT_DIR}}"
CASE_ARGUMENTS=()
for case in "${CASES[@]}"; do
    CASE_ARGUMENTS+=(--case "${case}")
done

python3 "${SCRIPT_DIR}/generate_gcam_workflow_json.py" \
    "${CASE_ARGUMENTS[@]}" \
    --output-directory "${OUTPUT_DIRECTORY}" \
    --workflow-directory "${WORKFLOW_DIRECTORY}" \
    --force

echo "Generated GCAM workflow JSON files in ${WORKFLOW_DIRECTORY}"
