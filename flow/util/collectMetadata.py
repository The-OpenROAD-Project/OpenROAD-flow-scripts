#!/usr/bin/env python3
"""Write a machine-readable summary of a flow run's results.

Reads every design run under <flow dir>/reports/<platform>/<design>/<variant>
and writes one JSON file:

    {
      "collector_version": 1,
      "designs": [
        {
          "platform": "asap7", "design": "gcd", "variant": "base",
          "metrics": {...} or null,
          "non_finite": ["finish__timing__setup__ws", ...],
          "logs": {"last_stage": "route", "first_error": "...", "crashed": false}
        }
      ],
      "skipped": [
        {"platform": ..., "design": ..., "variant": ..., "error": "..."}
      ]
    }

``metrics`` holds the contents of the run's metadata.json as written, or null
when the run wrote none. The one change is that a NaN or infinite top-level
value, which JSON cannot hold, is written as null, and its key is listed in
``non_finite`` (empty when there is none). The output is strict JSON.

``logs`` describes the stage logs under
<flow dir>/logs/<platform>/<design>/<variant>, in the order flow/Makefile runs
them: the stage of the last one, the first error line found reading them from
the last back, and whether the last one shows that a tool died on a signal.
Each is null (``crashed`` false) when there are no stage logs or nothing
matched.

A run whose metadata.json cannot be read, does not hold a JSON object, or
holds a non-finite value below the top level is listed under ``skipped``
instead.

``collector_version`` changes only when a field is removed or its meaning
changes; new fields are added without changing it.

Exits 0 once the file is written, including when there is no reports/
directory yet. A flow directory that does not exist, an unreadable reports/
tree or any other failure exits non-zero and leaves no output file behind,
removing one an earlier run wrote.
"""

import argparse
import contextlib
import json
import math
import os
import re
import sys
import tempfile
from collections import namedtuple

COLLECTOR_VERSION = 1
METADATA_FILENAME = "metadata.json"

# Stage log names start with the step number: 1_2_yosys.log, 5_1_grt.log.
STAGE_LOG = re.compile(r"^(\d+)_(?:(\d+)_)?.*\.log$")
# Keyed by (step, sub-step); a sub-step of None covers the step's other logs.
STAGES = {
    ("1", None): "synth",
    ("2", None): "floorplan",
    ("3", None): "place",
    ("4", None): "cts",
    ("5", "1"): "grt",
    ("5", None): "route",
    ("6", None): "finish",
}
# The OpenROAD form carries the tool's message ID; Yosys prints "ERROR: ".
ERROR_LINE = re.compile(
    r"\[(?:ERROR|CRITICAL|FATAL) [A-Z][A-Z0-9]*-\d+\].*|^ERROR: .*|^Error: .*"
)
# What a tool that died on a signal leaves in its log, as opposed to an error it
# reported itself.
CRASH_LINE = re.compile(r"Signal \d+ received|Segmentation fault|core dumped")
# The stage logs flow/Makefile writes, in the order it runs them. Sub-step
# numbers do not give that order: 6_report runs after 6_1_fill and before
# 6_1_merge and 6_drc.
LOG_ORDER = [
    "1_1_yosys_canonicalize",
    "1_2_yosys",
    "1_synth",
    "1_2_yosys_metrics",
    "1_3_floorplan_to_place",
    "2_1_floorplan",
    "2_2_floorplan_macro",
    "2_3_floorplan_tapcell",
    "2_4_floorplan_pdn",
    "3_1_place_gp_skip_io",
    "3_2_place_iop",
    "3_3_place_gp",
    "3_4_place_resized",
    "3_5_place_dp",
    "4_1_cts",
    "5_1_grt",
    "5_2_route",
    "5_3_fillcell",
    "6_1_fill",
    "6_report",
    "6_1_merge",
    "6_drc",
    "6_cdl",
    "6_lvs",
]
LOG_RANK = {name + ".log": rank for rank, name in enumerate(LOG_ORDER)}
# One 6_merge_<macro>.log per wrapped macro (WRAP_LEFS): flow/Makefile runs the
# merges after 6_report and before 6_1_merge.
MACRO_MERGE_LOG = "6_merge_"
MACRO_MERGE_RANK = LOG_RANK["6_report.log"] + 0.5
# formal_check.tcl runs kepler-formal inside another step, which goes on
# running after it: <step>_{lec,sec}.log and kepler-formal's own
# <step>_{lec,sec}_check.log rank just before the enclosing step's log.
FORMAL_CHECK_LOG = re.compile(r"^(.*)_(?:lec|sec)(?:_check)?\.log$")
FORMAL_CHECK_RANK = {
    "4_rsz": LOG_RANK["4_1_cts.log"] - 0.5,
    "6_final": LOG_RANK["6_report.log"] - 0.5,
}


def log_rank(name):
    """Where a stage log falls in the order flow/Makefile runs it."""
    if name in LOG_RANK:
        return LOG_RANK[name]
    if name.startswith(MACRO_MERGE_LOG):
        return MACRO_MERGE_RANK
    formal = FORMAL_CHECK_LOG.match(name)
    if formal and formal.group(1) in FORMAL_CHECK_RANK:
        return FORMAL_CHECK_RANK[formal.group(1)]
    sub = STAGE_LOG.match(name).group(2)
    return len(LOG_RANK) + int(sub or 0)


class Run(namedtuple("Run", "platform design variant")):
    """One design run, named by its reports/<platform>/<design>/<variant>."""

    def path(self, root):
        return os.path.join(root, self.platform, self.design, self.variant)

    def __str__(self):
        return " ".join(self)


class Skip(Exception):
    """A run whose metadata.json cannot be used."""


def stage_name(log_name):
    """The flow stage a stage log belongs to, e.g. 5_1_grt.log -> "grt"."""
    match = STAGE_LOG.match(log_name)
    if not match:
        return None
    step, sub = match.groups()
    return STAGES.get((step, sub), STAGES.get((step, None)))


def stage_logs(log_dir):
    """The run's stage logs, last run first; none when it has no log dir.

    Logs flow/Makefile writes follow LOG_ORDER, with the wrapped-macro merge
    logs between 6_report and 6_1_merge and the formal-check logs just before
    the step that runs them; any other stage log follows the known logs of its
    step, in sub-step order.
    """
    try:
        file_names = os.listdir(log_dir)
    except FileNotFoundError:
        return []
    keyed = []
    for name in file_names:
        match = STAGE_LOG.match(name)
        if match and os.path.isfile(os.path.join(log_dir, name)):
            keyed.append((int(match.group(1)), log_rank(name), name))
    return [name for _, _, name in sorted(keyed, reverse=True)]


def scan_log(path):
    """The first error line of a log and whether it shows a crash."""
    error_line = None
    crashed = False
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if error_line is None:
                match = ERROR_LINE.search(line)
                if match:
                    error_line = match.group(0).strip()
            if not crashed and CRASH_LINE.search(line):
                crashed = True
            if error_line is not None and crashed:
                break
    return error_line, crashed


def read_logs(log_dir):
    """The ``logs`` entry of a run."""
    logs = stage_logs(log_dir)
    summary = {"last_stage": None, "first_error": None, "crashed": False}
    if not logs:
        return summary
    summary["last_stage"] = stage_name(logs[0])
    for i, name in enumerate(logs):
        error_line, crashed = scan_log(os.path.join(log_dir, name))
        if i == 0:
            summary["crashed"] = crashed
        if error_line:
            summary["first_error"] = error_line
            break
    return summary


def is_non_finite(value):
    return isinstance(value, float) and not math.isfinite(value)


def holds_non_finite(value):
    if isinstance(value, dict):
        return any(holds_non_finite(v) for v in value.values())
    if isinstance(value, list):
        return any(holds_non_finite(v) for v in value)
    return is_non_finite(value)


def replace_non_finite(metrics):
    """Set each non-finite top-level value to None; return the keys changed.

    Raises Skip when a non-finite value is nested deeper.
    """
    keys = [k for k, v in metrics.items() if is_non_finite(v)]
    nested = [k for k, v in metrics.items() if k not in keys and holds_non_finite(v)]
    if nested:
        raise Skip(f"non-finite value nested under {', '.join(nested)}")
    for k in keys:
        metrics[k] = None
    return keys


def read_metrics(report_dir):
    """The run's metadata.json, or None when it wrote none."""
    metadata_file = os.path.join(report_dir, METADATA_FILENAME)
    if not os.path.lexists(metadata_file):
        return None
    try:
        with open(metadata_file, encoding="utf-8") as f:
            metrics = json.load(f)
    except (OSError, ValueError) as e:
        raise Skip(str(e)) from e
    if not isinstance(metrics, dict):
        raise Skip(f"{metadata_file} does not hold a JSON object")
    return metrics


def subdirs(path):
    """The directories directly under ``path``, sorted; links are not followed."""
    return sorted(
        n
        for n in os.listdir(path)
        if os.path.isdir(os.path.join(path, n))
        and not os.path.islink(os.path.join(path, n))
    )


def runs(reports):
    """Every run directory under ``reports``."""
    for platform in subdirs(reports):
        for design in subdirs(os.path.join(reports, platform)):
            for variant in subdirs(os.path.join(reports, platform, design)):
                yield Run(platform, design, variant)


def collect(flow_dir):
    """The summary of every run under ``flow_dir``, as a dict.

    A flow directory without reports/ has no runs. Raises NotADirectoryError
    when ``flow_dir`` is not a directory.
    """
    if not os.path.isdir(flow_dir):
        raise NotADirectoryError(f"{flow_dir} is not a directory")
    reports = os.path.join(flow_dir, "reports")
    designs = []
    skipped = []
    for run in runs(reports) if os.path.lexists(reports) else []:
        try:
            metrics = read_metrics(run.path(reports))
            non_finite = replace_non_finite(metrics) if metrics else []
        except Skip as e:
            print(f"[WARN] Skipping {run}: {e}")
            skipped.append({**run._asdict(), "error": str(e)})
            continue
        logs = read_logs(run.path(os.path.join(flow_dir, "logs")))
        designs.append(
            {
                **run._asdict(),
                "metrics": metrics,
                "non_finite": non_finite,
                "logs": logs,
            }
        )

    return {
        "collector_version": COLLECTOR_VERSION,
        "designs": designs,
        "skipped": skipped,
    }


def write_summary(flow_dir, output):
    """Collect ``flow_dir`` into ``output``; on failure, remove ``output``."""
    tmp = None
    try:
        summary = collect(flow_dir)
        output_dir = os.path.dirname(os.path.abspath(output))
        fd, tmp = tempfile.mkstemp(
            dir=output_dir, prefix=f".{os.path.basename(output)}.", suffix=".tmp"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, allow_nan=False)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, output)
    except BaseException:
        for path in (tmp, output):
            if path:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(path)
        raise
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Write a machine-readable summary of a flow run's results."
    )
    parser.add_argument(
        "--flowDir",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."),
        help="the flow directory holding reports/ and logs/ (default: this "
        "script's flow directory)",
    )
    parser.add_argument("--output", required=True, help="the JSON file to write")
    args = parser.parse_args(argv)

    try:
        summary = write_summary(args.flowDir, args.output)
    except OSError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    print(
        f"[INFO] Wrote {len(summary['designs'])} designs "
        f"({len(summary['skipped'])} skipped) to {args.output}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
