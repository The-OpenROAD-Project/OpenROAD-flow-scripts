#!/usr/bin/env python3

import hashlib
import os
import shlex
import shutil
from datetime import datetime, timedelta
from collections import defaultdict
from uuid import uuid4 as uuid
from subprocess import check_output, call, STDOUT

import argparse
import json
import re
from glob import glob


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generates metadata from OpenROAD flow"
    )
    parser.add_argument(
        "--design",
        "-d",
        required=True,
        help="Design Name for metrics",
    )
    parser.add_argument(
        "--flowVariant",
        "-v",
        required=False,
        default="base",
        help="FLOW_VARIANT for the design",
    )
    parser.add_argument(
        "--platform", "-p", required=False, default="nangate45", help="Design Platform"
    )
    parser.add_argument(
        "--comment",
        "-c",
        required=False,
        default="",
        help="Additional comments to embed",
    )
    parser.add_argument(
        "--output", "-o", required=False, default="metadata.json", help="Output file"
    )
    parser.add_argument("--hier", "-x", action="store_true", help="Hierarchical JSON")
    parser.add_argument("--logs", required=True, help="Path to logs")
    parser.add_argument("--reports", required=True, help="Path to reports")
    parser.add_argument("--results", required=True, help="Path to results")
    args = parser.parse_args()

    return args


# Set jsonTag to the match of pattern in file selected by occurrence (default -1,
# the last). If nothing matches, use defaultNotFound (default N/A). If count is
# True, store the number of matches instead.
def extractTagFromFile(
    jsonTag,
    jsonFile,
    pattern,
    file,
    count=False,
    occurrence=-1,
    defaultNotFound="N/A",
    t=float,
    required=True,
):
    if jsonTag in jsonFile:
        print("[WARN] Overwriting Tag", jsonTag)

    try:
        with open(file) as f:
            content = f.read()

        parsedMetrics = re.findall(pattern, content, re.M)

        patternNotFound = len(parsedMetrics) < abs(occurrence)
        if patternNotFound and not required:
            jsonFile[jsonTag] = defaultNotFound
            return

        if parsedMetrics:
            if count:
                jsonFile[jsonTag] = len(parsedMetrics)
            else:
                value = parsedMetrics[occurrence]
                value = value.strip()
                try:
                    jsonFile[jsonTag] = t(value)
                except BaseException:
                    jsonFile[jsonTag] = str(value)
        else:
            print(
                "[WARN] Tag {} not found in {}.".format(jsonTag, file),
                "Will use {}.".format(defaultNotFound),
            )
            jsonFile[jsonTag] = defaultNotFound
    except IOError:
        print("[ERROR] Failed to open file:", file)
        jsonFile[jsonTag] = "ERR"


def extractGnuTime(prefix, jsonFile, file):
    if not os.path.isfile(file):
        return
    extractTagFromFile(
        prefix + "__runtime__total",
        jsonFile,
        "^Elapsed time: (\\S+)\\[h:\\]min:sec.*",
        file,
    )
    extractTagFromFile(
        prefix + "__cpu__total",
        jsonFile,
        "^Elapsed time:.*CPU time: user (\\S+) .*",
        file,
    )
    extractTagFromFile(
        prefix + "__mem__peak", jsonFile, "^Elapsed time:.*Peak memory: (\\S+)KB.", file
    )


def read_sdc(file_name):
    clkList = []

    try:
        with open(file_name, "r") as sdcFile:
            lines = sdcFile.readlines()
    except OSError as e:
        print(f"[WARN] Failed to open file: {file_name} ({e})")
        return clkList

    for line in lines:
        if len(line.split()) < 2:
            continue
        if line.split()[0] == "create_clock":
            clk_idx = line.split().index("-name")
            clkName = line.split()[clk_idx + 1]
            period_idx = line.split().index("-period")
            period = line.split()[period_idx + 1]

            clk = "%s: %s" % (clkName, period)
            clkList.append(clk)

    clkList.sort()
    return clkList


def git_head_commit(git_exe, folder):
    """Resolve the HEAD commit SHA of `folder`'s git working tree, or
    return a descriptive fallback string. Accepts a pre-resolved
    `git_exe` path so callers don't pay a `shutil.which` lookup per
    invocation. Prints a [WARN] for the not-a-git-repo case (the
    git-missing case is expected to be warned about by the caller)."""
    if git_exe is None:
        return "git not on PATH"
    if not os.path.isdir(folder):
        return "N/A"
    with open(os.devnull, "w") as devnull:
        if call([git_exe, "branch"], stderr=STDOUT, stdout=devnull, cwd=folder) != 0:
            print("[WARN] not a git repo:", folder)
            return "not a git repo"
    return (
        check_output([git_exe, "rev-parse", "HEAD"], cwd=folder).decode("utf-8").strip()
    )


def file_sha1(path):
    """SHA-1 of `path`, or "N/A" if absent or empty. Empty counts as
    absent so Bazel's touched placeholder files (e.g. the canonicalize
    RTLIL under SYNTH_USE_SYN or SYNTH_NETLIST_FILES) hash the same as
    a make run that never wrote the file. Read in chunks so large
    netlists don't blow the heap."""
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return "N/A"
    hasher = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(16 * 1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def merge_jsons(root_path, output, files):
    paths = sorted(glob(os.path.join(root_path, files)))
    for path in paths:
        with open(path, "r") as file:
            data = json.load(file)
        output.update(data)


def openroad_binary():
    """The binary OPENROAD_EXE runs: its last word.

    OPENROAD_EXE is a command, and a wrapper such as gdb, valgrind or perf
    comes first in it. The version is asked of the binary alone: through
    the wrapper, gdb's banner would be read as the version, and perf
    record would overwrite perf.data with a profile of the query."""
    return shlex.split(os.environ.get("OPENROAD_EXE", "openroad"))[-1]


# Stage logs and metric prefixes; without 1_2_yosys.log (SYNTH_USE_SYN=1),
# 1_synth.log maps to "synth" instead of "synth_odb".
STAGE_LOG_FILES = (
    ("synth_canonicalize", "1_1_yosys_canonicalize.log"),
    ("synth", "1_2_yosys.log"),
    ("synth_odb", "1_synth.log"),
    ("floorplan", "2_1_floorplan.log"),
    ("floorplan_macro", "2_2_floorplan_macro.log"),
    ("floorplan_tap", "2_3_floorplan_tapcell.log"),
    ("floorplan_pdn", "2_4_floorplan_pdn.log"),
    ("globalplace_skip_io", "3_1_place_gp_skip_io.log"),
    ("globalplace_io", "3_2_place_iop.log"),
    ("globalplace", "3_3_place_gp.log"),
    ("placeopt", "3_4_place_resized.log"),
    ("detailedplace", "3_5_place_dp.log"),
    ("cts", "4_1_cts.log"),
    ("globalroute", "5_1_grt.log"),
    ("detailedroute", "5_2_route.log"),
    ("fillcell", "5_3_fillcell.log"),
    ("finish_fill", "6_1_fill.log"),
    ("finish", "6_report.log"),
    ("finish_merge", "6_1_merge.log"),
)


def extract_metrics(
    cwd, platform, design, flow_variant, output, hier_json, logPath, rptPath, resultPath
):
    baseRegEx = "^{}\n^-*\n^{}"

    metrics_dict = defaultdict(dict)
    metrics_dict["run__flow__generate_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    metrics_dict["run__flow__metrics_version"] = "Metrics_2.1.2"
    cmdOutput = check_output([openroad_binary(), "-version"])
    cmdFields = [x.decode("utf-8") for x in cmdOutput.split()]
    metrics_dict["run__flow__openroad_version"] = str(cmdFields[0])
    if len(cmdFields) > 1:
        metrics_dict["run__flow__openroad_commit"] = str(cmdFields[1])
    else:
        metrics_dict["run__flow__openroad_commit"] = "N/A"
    git_exe = shutil.which("git")
    if git_exe is None:
        print("[WARN] git not on PATH; commit metadata will be N/A")
    metrics_dict["run__flow__scripts_commit"] = git_head_commit(git_exe, cwd)
    metrics_dict["run__flow__uuid"] = str(uuid())
    metrics_dict["run__flow__design"] = design
    metrics_dict["run__flow__platform"] = platform
    platformDir = os.environ.get("PLATFORM_DIR")
    if platformDir is None:
        print("[INFO]", "PLATFORM_DIR env variable not set")
        metrics_dict["run__flow__platform_commit"] = "N/A"
    else:
        metrics_dict["run__flow__platform_commit"] = git_head_commit(
            git_exe, platformDir
        )
    metrics_dict["run__flow__variant"] = flow_variant

    merge_jsons(logPath, metrics_dict, "1_*.json")

    # Hash pre-ABC RTLIL and post-synth Verilog to catch Bazel vs Make yosys drift.
    metrics_dict["synth__canonical_netlist__hash"] = file_sha1(
        resultPath + "/1_1_yosys_canonicalize.rtlil"
    )
    metrics_dict["synth__netlist__hash"] = file_sha1(resultPath + "/1_2_yosys.v")

    # Fall back to 1_synth.sdc on synthesis-only runs where 2_floorplan.sdc is absent.
    sdc_file = resultPath + "/2_floorplan.sdc"
    if not os.path.isfile(sdc_file):
        sdc_file = resultPath + "/1_synth.sdc"
    clk_list = read_sdc(sdc_file)
    metrics_dict["constraints__clocks__count"] = len(clk_list)
    metrics_dict["constraints__clocks__details"] = clk_list

    merge_jsons(logPath, metrics_dict, "2_*.json")
    merge_jsons(logPath, metrics_dict, "3_*.json")
    merge_jsons(logPath, metrics_dict, "4_*.json")
    merge_jsons(logPath, metrics_dict, "5_*.json")

    # Skip absent logs on synthesis-only runs to avoid writing "ERR" metrics.
    if os.path.isfile(logPath + "/5_1_grt.log"):
        extractTagFromFile(
            "globalroute__timing__clock__slack",
            metrics_dict,
            "^\\[INFO FLW-....\\] Clock .* slack (\\S+)",
            logPath + "/5_1_grt.log",
        )

    merge_jsons(logPath, metrics_dict, "6_*.json")
    if os.path.isfile(rptPath + "/6_finish.rpt"):
        extractTagFromFile(
            "finish__timing__wns_percent_delay",
            metrics_dict,
            baseRegEx.format("finish slack div critical path delay", "(\\S+)"),
            rptPath + "/6_finish.rpt",
        )

    has_yosys_log = os.path.isfile(os.path.join(logPath, "1_2_yosys.log"))
    for prefix, log_name in STAGE_LOG_FILES:
        if log_name == "1_synth.log" and not has_yosys_log:
            prefix = "synth"
        extractGnuTime(prefix, metrics_dict, os.path.join(logPath, log_name))

    failed = False
    total = timedelta()
    elapsed_seconds = {}
    for key in metrics_dict:
        if key.endswith("__runtime__total"):
            try:
                t = datetime.strptime(metrics_dict[key], "%H:%M:%S.%f")
            except ValueError:
                try:
                    t = datetime.strptime(metrics_dict[key], "%M:%S.%f")
                except ValueError:
                    try:
                        t = datetime.strptime(metrics_dict[key], "%H:%M:%S")
                    except ValueError:
                        try:
                            t = datetime.strptime(metrics_dict[key], "%M:%S")
                        except ValueError:
                            failed = True
                            break

            delta = timedelta(
                hours=t.hour,
                minutes=t.minute,
                seconds=t.second,
                microseconds=t.microsecond,
            )
            total += delta

            stage = key[: -len("__runtime__total")]
            elapsed_seconds[stage + "__elapsed_seconds"] = delta.total_seconds()

    if failed:
        metrics_dict["total_time"] = "ERR"
        metrics_dict["total_elapsed_seconds"] = "ERR"
    else:
        metrics_dict["total_time"] = str(total)
        metrics_dict["total_elapsed_seconds"] = total.total_seconds()

    metrics_dict.update(elapsed_seconds)

    metrics_dict = {
        key.replace(":", "__"): value for key, value in metrics_dict.items()
    }

    if hier_json:
        hier_dict = defaultdict(dict)
        for metric in metrics_dict:
            key_list = metric.split("__", 1)
            if len(key_list) == 2:
                hier_dict[key_list[0]][key_list[1]] = metrics_dict[metric]
        metrics_dict = hier_dict

    with open(output, "w") as resultSpecfile:
        json.dump(metrics_dict, resultSpecfile, indent=2, sort_keys=True)


if __name__ == "__main__":
    args = parse_args()

    extract_metrics(
        os.path.join(os.path.dirname(os.path.realpath(__file__)), "../"),
        args.platform,
        args.design,
        args.flowVariant,
        args.output,
        args.hier,
        args.logs,
        args.reports,
        args.results,
    )
