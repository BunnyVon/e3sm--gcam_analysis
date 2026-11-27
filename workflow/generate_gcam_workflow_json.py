#!/usr/bin/env python3
"""Generate the four GCAM workflow JSON files from a short case list.

Recommended usage:
  1. Edit CASES in generate_gcam_workflow.sh.
  2. Run:
       ./generate_gcam_workflow.sh

Direct usage is also supported:
  ./generate_gcam_workflow_json.py \\
      --case "CONTROL=/path/to/control-case" \\
      --case "EXPERIMENT=/path/to/experiment-case|/path/to/chosen.xml" \\
      --force

When an XML path is omitted, the newest GCAMDBOutput*.xml in the case run
directory is selected. Use --help for all options.
"""

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path


DEFAULT_TEMPLATE_DIRECTORY = Path(
    "/global/cfs/cdirs/e3sm/feng809/code/e3sm--gcam_analysis/workflow"
)
OUTPUT_FILENAMES = (
    "gcam_extract_csv_from_xml_or_project_files.json",
    "gcam_process_extracted_data.json",
    "gcam_compile_ehc_scalars.json",
    "gcam_plot_time_series.json",
)
LABEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate all GCAM extraction, processing, and plotting JSON files."
    )
    parser.add_argument(
        "--case",
        action="append",
        required=True,
        metavar="LABEL=CASE_PATH[|XML_FILE]",
        help="Case to process; repeat for each simulation.",
    )
    parser.add_argument(
        "--output-directory",
        default="./output",
        help="Path written into generated JSON files (default: ./output).",
    )
    parser.add_argument(
        "--workflow-directory",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory in which generated JSON files will be written.",
    )
    parser.add_argument(
        "--template-directory",
        type=Path,
        default=DEFAULT_TEMPLATE_DIRECTORY,
        help="Directory containing the canonical gcam_*.json templates.",
    )
    parser.add_argument(
        "--query-file",
        type=Path,
        default=DEFAULT_TEMPLATE_DIRECTORY / "e3sm_gcam_queries.xml",
        help="GCAM query XML file used by the extraction script.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite generated JSON files if they already exist.",
    )
    return parser.parse_args()


def parse_case_argument(value):
    if "=" not in value:
        raise ValueError(f"invalid --case {value!r}; expected LABEL=PATH")
    label, source = value.split("=", 1)
    case_path_text, separator, xml_path_text = source.partition("|")
    if not label or not case_path_text:
        raise ValueError(f"invalid --case {value!r}; label and case path are required")
    if not LABEL_PATTERN.fullmatch(label):
        raise ValueError(
            f"invalid case label {label!r}; use letters, numbers, '.', '_', or '-'"
        )

    case_path = Path(case_path_text).expanduser()
    if case_path.name == "archive":
        run_directory = case_path.parent / "run"
    elif case_path.name == "run":
        run_directory = case_path
    else:
        run_directory = case_path / "run"

    if separator:
        xml_path = Path(xml_path_text).expanduser()
        if not xml_path_text:
            raise ValueError(f"invalid --case {value!r}; XML path after '|' is empty")
    else:
        xml_files = list(run_directory.glob("GCAMDBOutput*.xml"))
        if not xml_files:
            raise ValueError(
                f"no GCAMDBOutput*.xml files found for case {label!r} in "
                f"{run_directory}"
            )
        xml_path = max(xml_files, key=lambda path: (path.stat().st_mtime, path.name))

    if not xml_path.is_file():
        raise FileNotFoundError(f"GCAM XML file not found for case {label!r}: {xml_path}")
    if not run_directory.is_dir():
        raise FileNotFoundError(
            f"run directory not found for case {label!r}: {run_directory}"
        )
    return {
        "label": label,
        "run_directory": os.fspath(run_directory),
        "xml_file": os.fspath(xml_path),
    }


def load_templates(template_directory):
    templates = {}
    for filename in OUTPUT_FILENAMES:
        path = template_directory / filename
        with path.open() as stream:
            data = json.load(stream)
        if not isinstance(data, list):
            raise ValueError(f"template {path} must contain a JSON list")
        templates[filename] = data
    return templates


def replace_output_prefix(value, output_directory):
    if isinstance(value, str):
        if value == "./output":
            return output_directory
        if value.startswith("./output/"):
            return os.path.join(output_directory, value[len("./output/"):])
        return value
    if isinstance(value, list):
        return [replace_output_prefix(item, output_directory) for item in value]
    if isinstance(value, dict):
        return {
            key: replace_output_prefix(item, output_directory)
            for key, item in value.items()
        }
    return value


def replace_scenario_lists(item, scenarios):
    if "scenarios" not in item:
        return
    old_scenarios = item["scenarios"]
    if not isinstance(old_scenarios, list):
        raise ValueError("template 'scenarios' values must be lists")
    if len(old_scenarios) == 1:
        item["scenarios"] = [scenarios[0]]
    else:
        item["scenarios"] = scenarios


def build_workflows(templates, cases, output_directory, query_file):
    scenarios = [case["label"] for case in cases]
    project_files = [
        os.path.join(output_directory, f"{case['label']}.dat") for case in cases
    ]
    workflows = copy.deepcopy(templates)

    extraction = workflows[OUTPUT_FILENAMES[0]]
    for index, item in enumerate(extraction):
        item.update(
            {
                "queryFile": os.fspath(query_file),
                "scenarios": scenarios,
                "projectFiles": project_files,
            }
        )
        if index == 0:
            item["xmlFiles"] = [case["xml_file"] for case in cases]
            item["createProjectFiles"] = True
        else:
            item.pop("xmlFiles", None)
            item.pop("createProjectFiles", None)

    compile_ehc = workflows[OUTPUT_FILENAMES[2]]
    if len(compile_ehc) != 1:
        raise ValueError("GCAM EHC template must contain exactly one block")
    compile_ehc[0].update(
        {
            "input_directories": [case["run_directory"] for case in cases],
            "scenarios": scenarios,
        }
    )

    for item in workflows[OUTPUT_FILENAMES[3]]:
        replace_scenario_lists(item, scenarios)

    return replace_output_prefix(workflows, output_directory)


def main():
    args = parse_args()
    try:
        if not args.query_file.is_file():
            raise FileNotFoundError(f"query file not found: {args.query_file}")
        cases = [parse_case_argument(value) for value in args.case]
        labels = [case["label"] for case in cases]
        duplicates = sorted({label for label in labels if labels.count(label) > 1})
        if duplicates:
            raise ValueError(f"duplicate case label(s): {', '.join(duplicates)}")

        workflows = build_workflows(
            load_templates(args.template_directory),
            cases,
            args.output_directory,
            args.query_file,
        )
        workflow_directory = args.workflow_directory.expanduser()
        workflow_directory.mkdir(parents=True, exist_ok=True)
        destinations = [workflow_directory / filename for filename in OUTPUT_FILENAMES]
        existing = [path for path in destinations if path.exists()]
        if existing and not args.force:
            names = ", ".join(path.name for path in existing)
            raise FileExistsError(
                f"refusing to overwrite existing file(s): {names}; rerun with --force"
            )

        for path in destinations:
            with path.open("w") as stream:
                json.dump(workflows[path.name], stream, indent=4)
                stream.write("\n")
            print(path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
