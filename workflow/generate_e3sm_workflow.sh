#!/bin/bash
# Generate the E3SM workflow JSON files.
#
# How to use:
#   1. Edit CASES, START_YEAR, and END_YEAR below.
#   2. Run this script from any directory:
#        /global/cfs/cdirs/e3sm/feng809/v3.E3SM-GCAM/e3sm--gcam_analysis/generate_e3sm_workflow.sh
#
# Each case is "PLOT_LABEL=SIMULATION_PATH". The simulation path may point to
# the case root, its run directory, or its archive directory. Labels are used
# in generated data filenames and plot legends.
#
# Existing JSON files are replaced because the script passes --force. Back up
# the current files first if they contain settings that are not yet encoded in
# the user-editable values below.

set -euo pipefail

# User settings: edit these values for the model outputs to evaluate.
START_YEAR=2015
END_YEAR=2050
OUTPUT_DIRECTORY="./output"
MAX_PROCESSES=8
WORKFLOW_DIRECTORY="${WORKFLOW_DIRECTORY:-}"
TIME_SERIES_TEMPLATE="/global/cfs/cdirs/e3sm/feng809/code/e3sm--gcam_analysis/workflow/e3sm_extract_time_series_h0.json"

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

python3 "${SCRIPT_DIR}/generate_e3sm_workflow_json.py" \
    "${CASE_ARGUMENTS[@]}" \
    --start-year "${START_YEAR}" \
    --end-year "${END_YEAR}" \
    --output-directory "${OUTPUT_DIRECTORY}" \
    --max-processes "${MAX_PROCESSES}" \
    --time-series-template "${TIME_SERIES_TEMPLATE}" \
    --workflow-directory "${WORKFLOW_DIRECTORY}" \
    --force

echo "Generated E3SM workflow JSON files in ${WORKFLOW_DIRECTORY}"
