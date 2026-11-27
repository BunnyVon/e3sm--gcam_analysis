#!/usr/bin/env python3
"""Generate the five E3SM workflow JSON files from a short case list.

Recommended usage:
  1. Edit CASES, START_YEAR, and END_YEAR in generate_e3sm_workflow.sh.
  2. Run:
       ./generate_e3sm_workflow.sh

Direct usage is also supported:
  ./generate_e3sm_workflow_json.py \\
      --case "CONTROL=/path/to/control-case" \\
      --case "EXPERIMENT=/path/to/experiment-case" \\
      --start-year 2015 --end-year 2050 --force

Use --help to see optional configuration, component, and output settings.
"""

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path


DEFAULT_GRID_FILE = (
    "/global/cfs/cdirs/e3sm/feng809/code/e3sm--gcam_analysis/"
    "2025_DiVittorio_et_al_e3sm/eam_grid_file/"
    "ne30pg2_scrip_c20191218.nc"
)
DEFAULT_TIME_SERIES_TEMPLATE = (
    "/global/cfs/cdirs/e3sm/feng809/code/e3sm--gcam_analysis/workflow/"
    "e3sm_extract_time_series_h0.json"
)

ELM_TIME_SERIES_VARIABLES = [
    "DWT_CONV_CFLUX_GRC",
    "ER",
    "GPP",
    "HR",
    "LAND_UPTAKE",
    "LAND_USE_FLUX",
    "NBP",
    "NEE",
    "NEP",
    "NPP",
    "PFT_FIRE_CLOSS",
    "WOOD_HARVESTC",
    "WOODC_ALLOC",
    "WOODC_LOSS",
    "PBOT",
    "PCO2",
    "QBOT",
    "TBOT",
    "TOTECOSYSC",
    "TOTSOMC",
    "TOTLITC",
    "TOTVEGC",
    "TOTVEGC_ABG",
    "TSA",
    "WOODC",
    "PCT_LANDUNIT",
    "PCT_NAT_PFT",
]

EAM_TIME_SERIES_VARIABLES = [
    "CO2",
    "PRECC",
    "PRECL",
    "PRECSC",
    "PRECSL",
    "SFCO2",
    "SFCO2_FFF",
    "SFCO2_LND",
    "SFCO2_OCN",
    "TMCO2",
    "TMCO2_FFF",
    "TMCO2_LND",
    "TMCO2_OCN",
    "TREFHT",
]

SURFDATA_VARIABLES = [
    "PCT_NATVEG",
    "PCT_NAT_PFT",
    "HARVEST_SH1",
    "HARVEST_SH2",
    "HARVEST_SH3",
    "HARVEST_VH1",
    "HARVEST_VH2",
]

SPATIAL_ELM_VARIABLES = [
    variable
    for variable in ELM_TIME_SERIES_VARIABLES
    if variable not in {"PCT_LANDUNIT", "PCT_NAT_PFT"}
]

OUTPUT_FILENAMES = (
    "e3sm_extract_time_series_h0.json",
    "e3sm_extract_time_series_surfdata_iesm_dyn.json",
    "e3sm_extract_spatial_data_h0.json",
    "e3sm_plot_time_series.json",
    "e3sm_plot_spatial_data.json",
)

LABEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Generate all E3SM extraction and plotting JSON files. Cases can be "
            "supplied as repeated LABEL=SIMULATION_PATH arguments or in a JSON "
            "file passed with --config."
        )
    )
    parser.add_argument(
        "--config",
        type=Path,
        help=(
            "JSON object with global defaults and a cases list. Case keys are "
            "label, simulation_path, and optional h0_path, surfdata_path, "
            "start_year, and end_year."
        ),
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        metavar="LABEL=PATH",
        help=(
            "Case to process; repeat for each simulation. PATH can be a case "
            "root, run directory, or archive directory."
        ),
    )
    parser.add_argument("--start-year", type=int, default=None)
    parser.add_argument("--end-year", type=int, default=None)
    parser.add_argument(
        "--output-directory",
        default=None,
        help="Path written into the JSON files (default: ./output).",
    )
    parser.add_argument(
        "--workflow-directory",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory in which generated JSON files will be written.",
    )
    parser.add_argument("--max-processes", type=int, default=None)
    parser.add_argument("--grid-file", default=None)
    parser.add_argument(
        "--time-series-template",
        type=Path,
        default=Path(DEFAULT_TIME_SERIES_TEMPLATE),
        help=(
            "JSON template whose first block supplies the h0 time-series "
            "variable groups and extraction settings."
        ),
    )
    parser.add_argument(
        "--skip-surfdata",
        action="store_true",
        help="Do not generate surfdata extraction or plotting entries.",
    )
    parser.add_argument(
        "--spatial-components",
        choices=("elm", "eam", "both"),
        default="both",
        help="Spatial extraction and plot components to configure (default: both).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite generated JSON files if they already exist.",
    )
    return parser.parse_args()


def require_mapping(config, description):
    if not isinstance(config, dict):
        raise ValueError(f"{description} must be a JSON object")
    return config


def load_config(path):
    if path is None:
        return {}
    with path.open() as stream:
        return require_mapping(json.load(stream), f"{path}")


def parse_case_argument(value):
    if "=" not in value:
        raise ValueError(f"invalid --case {value!r}; expected LABEL=PATH")
    label, path = value.split("=", 1)
    if not label or not path:
        raise ValueError(f"invalid --case {value!r}; label and path are required")
    return {"label": label, "simulation_path": path}


def choose_data_path(raw_path, data_subdirectory):
    path = Path(raw_path).expanduser()
    if path.name in {"run", "archive"}:
        return path

    if data_subdirectory == "h0":
        candidates = (path / "archive", path / "run", path)
    else:
        candidates = (path / "run", path)

    for candidate in candidates:
        if data_subdirectory == "h0":
            if any(candidate.rglob("*.h0.*.nc")):
                return candidate
        elif (candidate / "surfdata_iESM_dyn.nc").is_file():
            return candidate

    return candidates[0]


def normalize_case(raw_case, defaults):
    case = dict(defaults)
    case.update(require_mapping(raw_case, "each case"))
    if "label" not in case:
        raise ValueError("each case requires a label")
    label = str(case["label"])
    if not LABEL_PATTERN.fullmatch(label):
        raise ValueError(
            f"invalid case label {label!r}; use letters, numbers, '.', '_', or '-'"
        )

    if "simulation_path" not in case and "h0_path" not in case:
        raise ValueError(f"case {label!r} requires simulation_path or h0_path")
    simulation_path = case.get("simulation_path")
    h0_path = case.get("h0_path", simulation_path)
    surfdata_path = case.get("surfdata_path")

    if surfdata_path is None:
        raw_h0_path = Path(h0_path).expanduser()
        if raw_h0_path.name == "archive":
            surfdata_path = raw_h0_path.parent / "run"
        elif raw_h0_path.name == "run":
            surfdata_path = raw_h0_path
        else:
            surfdata_path = choose_data_path(raw_h0_path, "surfdata")
    h0_path = choose_data_path(h0_path, "h0")
    h0_path = Path(h0_path)
    h0_filename_prefix = (
        h0_path.parent.name
        if h0_path.name in {"run", "archive"}
        else h0_path.name
    )

    start_year = int(case.get("start_year", defaults["start_year"]))
    end_year = int(case.get("end_year", defaults["end_year"]))
    if start_year > end_year:
        raise ValueError(
            f"case {label!r} has start_year {start_year} after end_year {end_year}"
        )

    return {
        "label": label,
        "h0_path": os.fspath(h0_path),
        "h0_filename_prefix": h0_filename_prefix,
        "surfdata_path": os.fspath(Path(surfdata_path).expanduser()),
        "start_year": start_year,
        "end_year": end_year,
    }


def output_path(output_directory, filename):
    return os.path.join(output_directory, filename)


def load_time_series_template(path):
    with path.open() as stream:
        template = json.load(stream)
    if not isinstance(template, list) or not template:
        raise ValueError(f"time-series template {path} must contain a JSON list")
    block = template[0]
    required = {
        "netcdf_substrings",
        "variables",
        "lat_lon_aggregation_types",
        "process_variables",
    }
    missing = sorted(required - set(block))
    if missing:
        raise ValueError(
            f"time-series template {path} is missing: {', '.join(missing)}"
        )
    return block


def case_netcdf_substrings(case, substrings):
    """Require files to belong to this case, excluding restart-source h0 files."""
    prefix = case["h0_filename_prefix"]
    return [[prefix] + group for group in copy.deepcopy(substrings)]


def build_workflows(cases, options):
    output_directory = options["output_directory"]
    h0_time_series = []
    surfdata_time_series = []
    spatial_extractions = []
    spatial_plots = []

    for case in cases:
        label = case["label"]
        start_year = case["start_year"]
        end_year = case["end_year"]
        h0_output_files = [
            output_path(output_directory, f"{label}_spatial_data_elm.nc"),
            output_path(output_directory, f"{label}_spatial_data_eam.nc"),
        ]
        spatial_components = (
            [0, 1] if options["spatial_components"] == "both" else
            [0] if options["spatial_components"] == "elm" else
            [1]
        )

        time_series_case = copy.deepcopy(options["time_series_template"])
        time_series_case["netcdf_substrings"] = case_netcdf_substrings(
            case, time_series_case["netcdf_substrings"]
        )
        time_series_case.update(
            {
                "simulation_path": case["h0_path"],
                "output_file": output_path(
                    output_directory, f"{label}_time_series.dat"
                ),
                "start_year": start_year,
                "end_year": end_year,
                "max_processes": options["max_processes"],
            }
        )
        h0_time_series.append(time_series_case)

        if not options["skip_surfdata"]:
            surfdata_time_series.append(
                {
                    "simulation_path": case["surfdata_path"],
                    "output_file": output_path(
                        output_directory,
                        f"{label}_time_series_surfdata_iESM_dyn.dat",
                    ),
                    "variables": SURFDATA_VARIABLES,
                    "start_year": start_year,
                    "end_year": end_year,
                }
            )

        spatial_extractions.append(
            {
                "simulation_path": case["h0_path"],
                "output_files": [h0_output_files[index] for index in spatial_components],
                "netcdf_substrings": [
                    case_netcdf_substrings(
                        case, [["elm.h0"], ["eam.h0"]]
                    )[index]
                    for index in spatial_components
                ],
                "variables": [
                    [SPATIAL_ELM_VARIABLES, EAM_TIME_SERIES_VARIABLES][index]
                    for index in spatial_components
                ],
                "start_years": start_year,
                "end_years": end_year,
                "max_processes": options["max_processes"],
            }
        )

        for index in spatial_components:
            component = ("elm", "eam")[index]
            plot = {
                "netcdf_files": h0_output_files[index],
                "plot_directory": output_path(
                    output_directory, f"spatial_plots_e3sm/{component}_{label}"
                ),
                "start_year": start_year,
                "end_year": end_year,
                "plot_type": "mean",
            }
            if component == "eam":
                plot["grid_file"] = options["grid_file"]
            spatial_plots.append(plot)

    time_series_plots = [
        {
            "output_files": [
                output_path(output_directory, f"{case['label']}_time_series.dat")
                for case in cases
            ],
            "output_labels": [case["label"] for case in cases],
            "plot_directory": output_path(
                output_directory, "time_series_plots_e3sm/individual"
            ),
            "y_label": {
                "ZCO2": "CO2 concentration (ppm)",
                "SFCO2": "CO2 surface flux (Pg C/month)",
                "CO2": "CO2 concentration (ppm)",
            },
            "monthly_aggregation_type": {"PRECIP": "sum", "NPP": "sum"},
            "use_latex": False,
            "start_year": min(case["start_year"] for case in cases),
            "end_year": max(case["end_year"] for case in cases),
        }
    ]
    if not options["skip_surfdata"]:
        time_series_plots.append(
            {
                "output_files": [
                    output_path(
                        output_directory,
                        f"{case['label']}_time_series_surfdata_iESM_dyn.dat",
                    )
                    for case in cases
                ],
                "output_labels": [case["label"] for case in cases],
                "plot_directory": output_path(
                    output_directory, "time_series_plots_e3sm/surfdata"
                ),
                "use_latex": False,
                "start_year": min(case["start_year"] for case in cases),
                "end_year": max(case["end_year"] for case in cases),
            }
        )

    return dict(
        zip(
            OUTPUT_FILENAMES,
            (
                h0_time_series,
                surfdata_time_series,
                spatial_extractions,
                time_series_plots,
                spatial_plots,
            ),
        )
    )


def main():
    args = parse_args()
    try:
        config = load_config(args.config)
        config_cases = config.get("cases", [])
        if not isinstance(config_cases, list):
            raise ValueError("config 'cases' must be a JSON list")
        raw_cases = config_cases + [parse_case_argument(value) for value in args.case]
        if not raw_cases:
            raise ValueError("at least one --case or config case is required")

        options = {
            "start_year": args.start_year
            if args.start_year is not None
            else config.get("start_year", 2015),
            "end_year": args.end_year
            if args.end_year is not None
            else config.get("end_year", 2050),
            "output_directory": args.output_directory
            if args.output_directory is not None
            else config.get("output_directory", "./output"),
            "max_processes": args.max_processes
            if args.max_processes is not None
            else config.get("max_processes", 8),
            "grid_file": args.grid_file
            if args.grid_file is not None
            else config.get("grid_file", DEFAULT_GRID_FILE),
            "spatial_components": config.get("spatial_components", args.spatial_components),
            "skip_surfdata": args.skip_surfdata or config.get("skip_surfdata", False),
            "time_series_template": load_time_series_template(
                args.time_series_template
            ),
        }
        if options["max_processes"] < 1:
            raise ValueError("max_processes must be at least 1")
        if options["spatial_components"] not in {"elm", "eam", "both"}:
            raise ValueError("spatial_components must be 'elm', 'eam', or 'both'")

        cases = [normalize_case(raw_case, options) for raw_case in raw_cases]
        labels = [case["label"] for case in cases]
        duplicate_labels = sorted({label for label in labels if labels.count(label) > 1})
        if duplicate_labels:
            raise ValueError(f"duplicate case label(s): {', '.join(duplicate_labels)}")

        workflows = build_workflows(cases, options)
        workflow_directory = args.workflow_directory.expanduser()
        workflow_directory.mkdir(parents=True, exist_ok=True)
        destinations = [
            workflow_directory / filename for filename in workflows
        ]
        existing = [path for path in destinations if path.exists()]
        if existing and not args.force:
            names = ", ".join(path.name for path in existing)
            raise FileExistsError(
                f"refusing to overwrite existing file(s): {names}; rerun with --force"
            )

        for path, contents in zip(destinations, workflows.values()):
            with path.open("w") as stream:
                json.dump(contents, stream, indent=4)
                stream.write("\n")
            print(path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
