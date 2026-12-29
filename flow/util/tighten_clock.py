#!/usr/bin/env python3
"""Tighten clock periods to a setup slack target and update the source SDC.

Reads setup timing metrics from a completed ORFS stage, discovers the source SDC
lines that control each selected primary clock via OpenROAD probes, computes a
shorter candidate period targeting a percentage of the new period, rechecks all
clocks in OpenROAD against the edited source SDC, writes a schema-2 report, and
optionally updates the source SDC in place (--apply).
"""

import argparse
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import errno
import gzip
import hashlib
import json
import math
import os
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tempfile
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = 2
SENTINEL_SLACK_LIMIT = 1e29
DEFAULT_SLACK_PERCENT = -5.0
DEFAULT_MIN_STEP_PERCENT = 1.0
PERIOD_GUARD = 1e-4
PERIOD_SIG_FIGS = 4
OTHER_NUM_SIG_FIGS = 9
PROBE_SCALE = 0.9
PROBE_SCALE_2 = 0.85
REL_TOL = 1e-6
FIXED_LIMIT_SENSITIVITY_THRESHOLD = 0.05
FIXED_LIMIT_WARNING = (
    "The slack did not follow the period. "
    "A fixed limit sets the worst path. "
    "Look at that path before you tighten again."
)
ORFS_MAKE_ENV_KEYS = (
    "PLATFORM_DIR",
    "LIB_FILES",
    "CORNERS",
    "LAYER_PARASITICS_FILE",
    "WIRE_LOAD_MODEL",
    "LIB_MODEL",
)


@dataclass(frozen=True)
class StageFiles:
    metric_prefix: str
    json_name: str
    rpt_name: str
    odb_name: str
    sdc_name: str
    spef_name: Optional[str] = None


STAGE_FILES: Dict[str, StageFiles] = {
    "finish": StageFiles(
        metric_prefix="finish",
        json_name="6_report.json",
        rpt_name="6_finish.rpt",
        odb_name="6_final.odb",
        sdc_name="6_final.sdc",
        spef_name="6_final.spef",
    ),
    "globalroute": StageFiles(
        metric_prefix="globalroute",
        json_name="5_1_grt.json",
        rpt_name="5_global_route.rpt",
        odb_name="5_1_grt.odb",
        sdc_name="5_1_grt.sdc",
    ),
    "cts": StageFiles(
        metric_prefix="cts",
        json_name="4_1_cts.json",
        rpt_name="4_cts_final.rpt",
        odb_name="4_cts.odb",
        sdc_name="4_cts.sdc",
    ),
    "detailedplace": StageFiles(
        metric_prefix="detailedplace",
        json_name="3_5_place_dp.json",
        rpt_name="3_detailed_place.rpt",
        odb_name="3_place.odb",
        sdc_name="3_place.sdc",
    ),
}


@dataclass(frozen=True)
class ClockInfo:
    name: str
    period: Optional[float]
    is_generated: bool = False
    is_virtual: bool = False
    source_pin: Optional[str] = None
    master_clock: Optional[str] = None
    period_scale: Optional[float] = None


@dataclass(frozen=True)
class MeasuredClock:
    name: str
    period: float
    waveform: Tuple[float, ...] = ()
    is_virtual: bool = False
    is_generated: bool = False
    is_propagated: bool = False
    slack: Optional[float] = None


@dataclass(frozen=True)
class ProbeSnapshot:
    path: str
    error: Optional[str]
    clocks: Optional[Dict[str, Tuple[float, Tuple[float, ...]]]] = None


@dataclass(frozen=True)
class MeasureResult:
    time_unit: Optional[str]
    clocks: Dict[str, MeasuredClock]
    probes: List[ProbeSnapshot] = field(default_factory=list)


@dataclass(frozen=True)
class NumberSpan:
    start: int
    end: int
    value: float


@dataclass(frozen=True)
class SdcCandidate:
    line: int
    kind: str  # "set" or "create_clock"
    period_span: NumberSpan
    waveform_spans: Tuple[NumberSpan, ...] = ()


@dataclass(frozen=True)
class SpanEdit:
    start: int
    end: int
    replacement: str


@dataclass(frozen=True)
class EvaluatedProbe:
    candidate: SdcCandidate
    moved_factors: Dict[str, float]
    waveform_ratios: Dict[str, Tuple[float, ...]]
    error: Optional[str] = None
    error_clocks: Optional[Tuple[str, ...]] = None


@dataclass
class ClockReport:
    clock: str
    moved_clocks: List[str] = field(default_factory=list)
    source_lines: List[int] = field(default_factory=list)
    status: str = "pending"
    original_period: Optional[float] = None
    measured_slack: Optional[float] = None
    target_slack: Optional[float] = None
    candidate_period: Optional[float] = None
    rechecked_slack: Optional[float] = None
    slack_sensitivity: Optional[float] = None
    final_period: Optional[float] = None
    reason: str = ""


@dataclass
class TightenReport:
    schema: int = SCHEMA_VERSION
    stage: str = "finish"
    slack_percent: float = DEFAULT_SLACK_PERCENT
    min_step_percent: float = DEFAULT_MIN_STEP_PERCENT
    source_sdc: str = ""
    source_sdc_sha256: str = ""
    output_sdc: Optional[str] = None
    applied: bool = False
    clocks: List[ClockReport] = field(default_factory=list)


class OpenRoadError(RuntimeError):
    """Raised when an OpenROAD measurement subprocess fails."""


def parse_finite_float(value) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in {
            "n/a",
            "err",
            "unconstrained",
            "inf",
            "-inf",
            "nan",
        }:
            return None
        try:
            num = float(stripped)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(num) or abs(num) >= SENTINEL_SLACK_LIMIT:
        return None
    return num


def _clean_period(value: float) -> float:
    """Normalize OpenSTA float32 period noise (~6e-8) to 7 significant digits."""
    return float(f"{value:.7g}")


def _stale_tol(period: float) -> float:
    return 1e-4 + 1e-4 * abs(period)


def _within_stale_tol(a: float, b: float, ref_period: float) -> bool:
    return abs(a - b) <= _stale_tol(ref_period)


def _join_tcl_lines(text: str) -> List[str]:
    statements: List[str] = []
    buf = ""
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not buf and (not stripped or stripped.startswith("#")):
            continue
        if stripped.endswith("\\"):
            buf += raw_line.rstrip()[:-1] + " "
            continue
        buf += raw_line
        statements.append(buf.strip())
        buf = ""
    if buf.strip():
        statements.append(buf.strip())
    return statements


def _tokenize_tcl_command(line: str) -> List[str]:
    tokens: List[str] = []
    i = 0
    n = len(line)
    while i < n:
        while i < n and line[i].isspace():
            i += 1
        if i >= n:
            break
        if line[i] == "#" and not tokens:
            break
        if line[i] in '{["':
            open_ch = line[i]
            close_ch = {"{": "}", "[": "]", '"': '"'}[open_ch]
            depth = 1
            start = i
            i += 1
            while i < n and depth > 0:
                ch = line[i]
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if open_ch == '"':
                    if ch == '"':
                        depth = 0
                else:
                    if ch == open_ch:
                        depth += 1
                    elif ch == close_ch:
                        depth -= 1
                i += 1
            tokens.append(line[start:i])
        else:
            start = i
            while i < n and not line[i].isspace():
                if line[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                i += 1
            tokens.append(line[start:i])
    return tokens


def _strip_tcl_wrapping(token: str) -> str:
    if len(token) >= 2 and (
        (token[0] == "{" and token[-1] == "}") or (token[0] == '"' and token[-1] == '"')
    ):
        return token[1:-1]
    return token


def _sdc_object_name(source_token: str) -> Optional[str]:
    # write_sdc wraps references such as -master_clock [get_clocks {main}].
    match = re.fullmatch(r"\[get_(?:ports|pins|clocks)\s+(.+)\]", source_token)
    if match:
        source_token = match.group(1).strip()
    cleaned = _strip_tcl_wrapping(source_token)
    if cleaned and not cleaned.startswith("-"):
        return cleaned
    return None


def parse_sdc_clocks(sdc_path: str) -> Dict[str, ClockInfo]:
    with open(sdc_path, "r", encoding="utf-8") as f:
        text = f.read()

    clocks: Dict[str, ClockInfo] = {}
    pending_sources: Dict[str, str] = {}
    for stmt in _join_tcl_lines(text):
        if not stmt.startswith(("create_clock", "create_generated_clock")):
            continue
        tokens = _tokenize_tcl_command(stmt)
        if not tokens:
            continue
        cmd = tokens[0]
        if cmd not in {"create_clock", "create_generated_clock"}:
            continue
        is_generated = cmd == "create_generated_clock"
        name: Optional[str] = None
        period: Optional[float] = None
        master_clock: Optional[str] = None
        gen_source: Optional[str] = None
        divide_by: Optional[float] = None
        multiply_by: Optional[float] = None
        positional: List[str] = []
        i = 1
        while i < len(tokens):
            tok = tokens[i]
            if tok == "-name" and i + 1 < len(tokens):
                name = _strip_tcl_wrapping(tokens[i + 1])
                i += 2
            elif tok == "-period" and i + 1 < len(tokens):
                period = parse_finite_float(_strip_tcl_wrapping(tokens[i + 1]))
                i += 2
            elif tok == "-master_clock" and i + 1 < len(tokens):
                master_clock = _sdc_object_name(tokens[i + 1])
                i += 2
            elif tok == "-source" and i + 1 < len(tokens):
                gen_source = _sdc_object_name(tokens[i + 1])
                i += 2
            elif tok == "-divide_by" and i + 1 < len(tokens):
                divide_by = parse_finite_float(_strip_tcl_wrapping(tokens[i + 1]))
                i += 2
            elif tok == "-multiply_by" and i + 1 < len(tokens):
                multiply_by = parse_finite_float(_strip_tcl_wrapping(tokens[i + 1]))
                i += 2
            elif tok in {
                "-waveform",
                "-duty_cycle",
                "-edges",
                "-edge_shift",
                "-comment",
            } and i + 1 < len(tokens):
                i += 2
            elif tok in {"-add", "-invert", "-combinational"}:
                i += 1
            else:
                positional.append(tok)
                i += 1
        src_pin = _sdc_object_name(positional[0]) if positional else None
        if name is None and src_pin:
            name = src_pin
        if not name:
            continue

        period_scale: Optional[float] = None
        if is_generated:
            if divide_by is not None and divide_by > 0 and multiply_by is None:
                period_scale = divide_by
            elif multiply_by is not None and multiply_by > 0 and divide_by is None:
                period_scale = 1.0 / multiply_by
            elif (
                divide_by is not None
                and divide_by > 0
                and multiply_by is not None
                and multiply_by > 0
            ):
                period_scale = divide_by / multiply_by
            if master_clock is None and gen_source is not None:
                pending_sources[name] = gen_source

        clocks[name] = ClockInfo(
            name=name,
            period=period,
            is_generated=is_generated,
            is_virtual=(not is_generated and len(positional) == 0),
            source_pin=src_pin,
            master_clock=master_clock,
            period_scale=period_scale,
        )

    pin_to_clocks: Dict[str, List[str]] = {}
    for clk_name, info in clocks.items():
        if info.source_pin:
            pin_to_clocks.setdefault(info.source_pin, []).append(clk_name)
    for gen_name, src_pin in pending_sources.items():
        candidates = [c for c in pin_to_clocks.get(src_pin, []) if c != gen_name]
        if len(candidates) == 1:
            info = clocks[gen_name]
            clocks[gen_name] = ClockInfo(
                name=info.name,
                period=info.period,
                is_generated=info.is_generated,
                is_virtual=info.is_virtual,
                source_pin=info.source_pin,
                master_clock=candidates[0],
                period_scale=info.period_scale,
            )
    return clocks


def find_derived_generated_clocks(
    target_clocks: Sequence[str], clocks: Dict[str, ClockInfo]
) -> List[Tuple[str, Optional[float]]]:
    """Return generated clocks transitively derived from target_clocks with their
    cumulative period_scale (P_gen / P_target) when known."""
    derived: Dict[str, Optional[float]] = {}
    scales: Dict[str, Optional[float]] = {c: 1.0 for c in target_clocks}
    changed = True
    while changed:
        changed = False
        for name, info in clocks.items():
            if not info.is_generated or name in scales:
                continue
            if info.master_clock and info.master_clock in scales:
                parent_scale = scales[info.master_clock]
                step_scale = info.period_scale
                if step_scale is None:
                    parent_info = clocks.get(info.master_clock)
                    if (
                        info.period is not None
                        and info.period > 0
                        and parent_info is not None
                        and parent_info.period is not None
                        and parent_info.period > 0
                    ):
                        step_scale = info.period / parent_info.period
                total_scale = (
                    parent_scale * step_scale
                    if parent_scale is not None and step_scale is not None
                    else None
                )
                scales[name] = total_scale
                derived[name] = total_scale
                changed = True
    return sorted(derived.items())


def parse_clock_setup_report(
    rpt_path: str,
) -> Dict[str, Tuple[Optional[float], Optional[float], bool]]:
    """Parse `report_clock_setup_slack` lines from a stage report file.

    Returns mapping: clock_name -> (period, setup_ws_or_None, is_unconstrained).
    """
    with open(rpt_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    results: Dict[str, Tuple[Optional[float], Optional[float], bool]] = {}
    in_section = False
    line_re = re.compile(r"^(\S+)\s+period\s*=\s*(\S+)\s+setup_ws\s*=\s*(\S+)\s*$")
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("===="):
            in_section = False
            continue
        if stripped.endswith("report_clock_setup_slack"):
            in_section = True
            continue
        if not in_section or stripped.startswith("----") or not stripped:
            continue
        match = line_re.match(stripped)
        if match:
            clk_name, period_str, slack_str = match.groups()
            period = parse_finite_float(period_str)
            if slack_str.lower() == "unconstrained":
                results[clk_name] = (period, None, True)
            else:
                results[clk_name] = (period, parse_finite_float(slack_str), False)
    return results


def _load_json_dict(path: Optional[str]) -> Dict[str, object]:
    if not path or not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        return {}
    return data


def _extract_clocks_from_metadata(metrics: Dict[str, object]) -> Dict[str, ClockInfo]:
    clocks: Dict[str, ClockInfo] = {}
    details = metrics.get("constraints__clocks__details")
    if isinstance(details, list):
        for entry in details:
            if not isinstance(entry, str) or ":" not in entry:
                continue
            name, period_str = entry.rsplit(":", 1)
            name = name.strip()
            period = parse_finite_float(period_str)
            if name:
                clocks[name] = ClockInfo(name=name, period=period)
    return clocks


def _populate_generated_clock_periods(
    clocks: Dict[str, ClockInfo],
) -> Dict[str, ClockInfo]:
    """Fill missing generated-clock periods from known master periods and scales."""
    resolved = dict(clocks)
    masters = [
        name
        for name, info in resolved.items()
        if not info.is_generated and info.period is not None and info.period > 0.0
    ]
    for master in masters:
        master_period = resolved[master].period
        if master_period is None:
            continue
        for gen_name, scale in find_derived_generated_clocks([master], resolved):
            if scale is not None and resolved[gen_name].period is None:
                resolved[gen_name] = replace(
                    resolved[gen_name], period=master_period * scale
                )
    return resolved


def _periods_match(
    clocks: Dict[str, ClockInfo], periods: Dict[str, Optional[float]]
) -> bool:
    if clocks and any(name not in clocks for name in periods):
        return False
    return all(
        period is not None
        and _within_stale_tol(period, clocks[name].period, clocks[name].period)
        for name, period in periods.items()
        if name in clocks and clocks[name].period is not None
    )


def resolve_clock_setup_slack(
    clock_name: str,
    stage_prefix: str,
    metrics: Dict[str, object],
    report_clocks: Dict[str, Tuple[Optional[float], Optional[float], bool]],
    known_clocks: Sequence[str],
    rpt_label: Optional[str] = None,
) -> Tuple[Optional[float], Optional[str], Optional[str], bool]:
    """Return (slack, metric_source, error_reason, is_unconstrained) for setup slack
    applying to clock_name."""
    per_clock_keys = [
        f"{stage_prefix}__timing__setup__ws__clock:{clock_name}",
        f"{stage_prefix}__timing__setup__ws__clock__{clock_name}",
        f"timing__setup__ws__clock:{clock_name}",
        f"timing__setup__ws__clock__{clock_name}",
    ]
    for key in per_clock_keys:
        if key in metrics:
            val = parse_finite_float(metrics[key])
            if val is not None:
                return val, key, None, False
            return (
                None,
                key,
                f"setup slack metric '{key}' is unavailable or unconstrained ({metrics[key]!r})",
                str(metrics[key]).strip().lower() == "unconstrained",
            )

    if clock_name in report_clocks:
        _, rpt_slack, is_unconstrained = report_clocks[clock_name]
        source = f"{rpt_label or 'report'}:report_clock_setup_slack:{clock_name}"
        if is_unconstrained or rpt_slack is None:
            return (
                None,
                source,
                f"clock '{clock_name}' is unconstrained (no setup timing paths)",
                is_unconstrained,
            )
        return rpt_slack, source, None, False

    design_wide_keys = [
        f"{stage_prefix}__timing__setup__ws",
        "timing__setup__ws",
    ]
    known_set = set(known_clocks)
    for key in design_wide_keys:
        if key in metrics:
            val = parse_finite_float(metrics[key])
            if val is None:
                return (
                    None,
                    key,
                    f"setup slack metric '{key}' is unavailable or unconstrained ({metrics[key]!r})",
                    False,
                )
            if known_set == {clock_name}:
                return val, key, None, False
            if len(known_set) > 1:
                clks_desc = ", ".join(sorted(known_set))
                return (
                    None,
                    key,
                    f"design-wide setup metric '{key}' cannot establish setup slack for "
                    f"clock '{clock_name}' in a multi-clock design ({clks_desc}) without "
                    f"a per-clock setup slack metric",
                    False,
                )
            return (
                None,
                key,
                f"cannot verify that design-wide setup metric '{key}' applies solely to "
                f"clock '{clock_name}'",
                False,
            )

    hold_keys = [
        f"{stage_prefix}__timing__hold__ws",
        "timing__hold__ws",
    ]
    fmax_keys = [
        f"{stage_prefix}__timing__fmax__clock:{clock_name}",
        f"{stage_prefix}__timing__fmax__clock__{clock_name}",
        f"{stage_prefix}__timing__fmax",
    ]
    has_hold = any(k in metrics for k in hold_keys)
    has_fmax = any(k in metrics for k in fmax_keys)
    if has_hold and not has_fmax:
        return (
            None,
            None,
            f"setup slack metric for clock '{clock_name}' is missing (only hold slack is available)",
            False,
        )
    if has_fmax:
        return (
            None,
            None,
            f"setup slack metric for clock '{clock_name}' is missing "
            f"(fmax/min-period metrics do not cover all paths affected by the clock)",
            False,
        )
    return (
        None,
        None,
        f"no setup timing slack metrics found for clock '{clock_name}' at stage '{stage_prefix}'",
        False,
    )


def _iter_tcl_statements(text: str) -> List[Tuple[int, int, int]]:
    """Return (start_offset, end_offset, start_line) for each top-level Tcl statement."""
    statements: List[Tuple[int, int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        while i < n and text[i] in " \t\r\n;":
            i += 1
        if i >= n:
            break
        if text[i] == "#":
            while i < n and text[i] != "\n":
                i += 1
            continue
        stmt_start = i
        stmt_line = 1 + text.count("\n", 0, stmt_start)
        brace_depth = 0
        bracket_depth = 0
        in_quote = False
        while i < n:
            ch = text[i]
            if ch == "\\" and i + 1 < n:
                if text[i + 1] == "\r" and i + 2 < n and text[i + 2] == "\n":
                    i += 3
                else:
                    i += 2
                continue
            if in_quote:
                if ch == '"':
                    in_quote = False
                i += 1
                continue
            if ch == "{":
                brace_depth += 1
                i += 1
                continue
            if ch == "}":
                if brace_depth > 0:
                    brace_depth -= 1
                i += 1
                continue
            if brace_depth == 0:
                if ch == "[":
                    bracket_depth += 1
                    i += 1
                    continue
                if ch == "]":
                    if bracket_depth > 0:
                        bracket_depth -= 1
                    i += 1
                    continue
                if ch == '"' and bracket_depth == 0:
                    in_quote = True
                    i += 1
                    continue
                if bracket_depth == 0 and ch in "\n;":
                    break
            i += 1
        stmt_end = i
        statements.append((stmt_start, stmt_end, stmt_line))
        if i < n and text[i] in "\n;":
            i += 1
    return statements


def _is_line_continuation(text: str, pos: int, limit: int) -> int:
    """If text[pos:] is a backslash-newline continuation, return its length; else 0."""
    if pos + 1 < limit and text[pos] == "\\":
        if text[pos + 1] == "\n":
            return 2
        if text[pos + 1] == "\r" and pos + 2 < limit and text[pos + 2] == "\n":
            return 3
    return 0


def _tokenize_with_spans(text: str, start: int, end: int) -> List[Tuple[int, int, str]]:
    """Tokenize a Tcl statement slice, returning (abs_start, abs_end, raw_token)."""
    tokens: List[Tuple[int, int, str]] = []
    i = start
    while i < end:
        while i < end:
            cont = _is_line_continuation(text, i, end)
            if cont:
                i += cont
                continue
            if text[i] in " \t\r\n":
                i += 1
                continue
            break
        if i >= end:
            break
        tok_start = i
        if text[i] in '{["':
            open_ch = text[i]
            close_ch = {"{": "}", "[": "]", '"': '"'}[open_ch]
            depth = 1
            i += 1
            while i < end and depth > 0:
                ch = text[i]
                if ch == "\\" and i + 1 < end:
                    i += 2
                    continue
                if open_ch == '"':
                    if ch == '"':
                        depth = 0
                else:
                    if ch == open_ch:
                        depth += 1
                    elif ch == close_ch:
                        depth -= 1
                i += 1
            tokens.append((tok_start, i, text[tok_start:i]))
        else:
            while i < end:
                if _is_line_continuation(text, i, end) or text[i] in " \t\r\n":
                    break
                if text[i] == "\\" and i + 1 < end:
                    i += 2
                    continue
                i += 1
            tokens.append((tok_start, i, text[tok_start:i]))
    return tokens


def _extract_number_span(
    text: str, tok_start: int, tok_end: int
) -> Optional[NumberSpan]:
    """Parse a plain or brace/quote-wrapped numeric token and return its inner span."""
    s = tok_start
    e = tok_end
    if e - s >= 2 and (
        (text[s] == "{" and text[e - 1] == "}")
        or (text[s] == '"' and text[e - 1] == '"')
    ):
        s += 1
        e -= 1
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    if s >= e:
        return None
    raw = text[s:e]
    val = parse_finite_float(raw)
    if val is None:
        return None
    return NumberSpan(start=s, end=e, value=val)


def _extract_waveform_spans(
    text: str, tok_start: int, tok_end: int
) -> Tuple[NumberSpan, ...]:
    """Extract numeric spans from a literal -waveform {...} or \"...\" list."""
    if tok_end - tok_start < 2 or text[tok_start] not in '{"':
        return ()
    inner_start = tok_start + 1
    inner_end = tok_end - 1
    items = _tokenize_with_spans(text, inner_start, inner_end)
    if len(items) < 2:
        return ()
    spans: List[NumberSpan] = []
    for s, e, _ in items:
        num_span = _extract_number_span(text, s, e)
        if num_span is None:
            return ()
        spans.append(num_span)
    return tuple(spans)


def find_sdc_candidates(text: str) -> List[SdcCandidate]:
    """Find all candidate set and create_clock -period statements in source SDC text."""
    candidates: List[SdcCandidate] = []
    for stmt_start, stmt_end, stmt_line in _iter_tcl_statements(text):
        tokens = _tokenize_with_spans(text, stmt_start, stmt_end)
        if not tokens:
            continue
        cmd = tokens[0][2]
        if cmd == "set" and len(tokens) == 3:
            num_span = _extract_number_span(text, tokens[2][0], tokens[2][1])
            if num_span is not None and num_span.value > 0.0:
                candidates.append(
                    SdcCandidate(line=stmt_line, kind="set", period_span=num_span)
                )
        elif cmd == "create_clock":
            period_span: Optional[NumberSpan] = None
            waveform_spans: Tuple[NumberSpan, ...] = ()
            i = 1
            while i < len(tokens):
                tok = tokens[i][2]
                if tok == "-period" and i + 1 < len(tokens):
                    cand_span = _extract_number_span(
                        text, tokens[i + 1][0], tokens[i + 1][1]
                    )
                    if cand_span is not None and cand_span.value > 0.0:
                        period_span = cand_span
                    i += 2
                elif tok == "-waveform" and i + 1 < len(tokens):
                    waveform_spans = _extract_waveform_spans(
                        text, tokens[i + 1][0], tokens[i + 1][1]
                    )
                    i += 2
                elif tok in {"-name", "-comment"} and i + 1 < len(tokens):
                    i += 2
                else:
                    i += 1
            if period_span is not None:
                candidates.append(
                    SdcCandidate(
                        line=stmt_line,
                        kind="create_clock",
                        period_span=period_span,
                        waveform_spans=waveform_spans,
                    )
                )
    return candidates


def round_up_sig_figs(value: float, sig_figs: int = PERIOD_SIG_FIGS) -> float:
    """Round a positive finite float up to sig_figs significant digits."""
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"value must be finite and positive, got {value}")
    d = Decimal(str(value))
    exp = d.adjusted() - (sig_figs - 1)
    quantum = Decimal(1).scaleb(exp)
    return float(d.quantize(quantum, rounding=ROUND_CEILING))


def format_sdc_number(value: float, sig_figs: Optional[int] = None) -> str:
    """Format a number for Tcl/SDC always including a decimal point."""
    if not math.isfinite(value):
        raise ValueError(f"cannot format non-finite number: {value}")
    if value == 0.0:
        return "0.0"
    d = Decimal(str(value))
    if sig_figs is not None:
        exp = d.adjusted() - (sig_figs - 1)
        quantum = Decimal(1).scaleb(exp)
        d = d.quantize(quantum, rounding=ROUND_HALF_UP)
    normalized = d.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0")
        if text.endswith("."):
            text += "0"
    else:
        text += ".0"
    if text == "-0.0":
        return "0.0"
    return text


def build_probe_edits(
    candidate: SdcCandidate, factor: float = PROBE_SCALE
) -> List[SpanEdit]:
    edits = [
        SpanEdit(
            start=candidate.period_span.start,
            end=candidate.period_span.end,
            replacement=format_sdc_number(
                candidate.period_span.value * factor, OTHER_NUM_SIG_FIGS
            ),
        )
    ]
    for wf_span in candidate.waveform_spans:
        edits.append(
            SpanEdit(
                start=wf_span.start,
                end=wf_span.end,
                replacement=format_sdc_number(
                    wf_span.value * factor, OTHER_NUM_SIG_FIGS
                ),
            )
        )
    return edits


def build_candidate_edits(
    candidates: Sequence[SdcCandidate],
    original_period: float,
    new_period: float,
) -> List[SpanEdit]:
    edits: List[SpanEdit] = []
    for idx, cand in enumerate(candidates):
        old_val = cand.period_span.value
        if idx == 0 and math.isclose(
            old_val, original_period, rel_tol=REL_TOL, abs_tol=0.0
        ):
            edits.append(
                SpanEdit(
                    start=cand.period_span.start,
                    end=cand.period_span.end,
                    replacement=format_sdc_number(new_period),
                )
            )
            scale = new_period / old_val
        else:
            scale = new_period / original_period
            edits.append(
                SpanEdit(
                    start=cand.period_span.start,
                    end=cand.period_span.end,
                    replacement=format_sdc_number(old_val * scale, OTHER_NUM_SIG_FIGS),
                )
            )
        for wf_span in cand.waveform_spans:
            edits.append(
                SpanEdit(
                    start=wf_span.start,
                    end=wf_span.end,
                    replacement=format_sdc_number(
                        wf_span.value * scale, OTHER_NUM_SIG_FIGS
                    ),
                )
            )
    return edits


def _validate_edits_shorten_periods(
    candidates: Sequence[SdcCandidate], edits: Sequence[SpanEdit]
) -> Optional[str]:
    """Return an error reason if any edited period number is not strictly shorter."""
    repl_by_span = {(e.start, e.end): e.replacement for e in edits}
    for cand in candidates:
        key = (cand.period_span.start, cand.period_span.end)
        replacement = repl_by_span.get(key)
        if replacement is None:
            return f"missing period edit for source SDC line {cand.line}"
        new_val = parse_finite_float(replacement)
        if new_val is None or new_val <= 0.0:
            return (
                f"edited period on line {cand.line} ({replacement!r}) is not positive"
            )
        if new_val >= cand.period_span.value:
            return (
                f"candidate period on line {cand.line} ({replacement}) is not shorter "
                f"than original source value ({cand.period_span.value:.12g})"
            )
    return None


def apply_span_edits(text: str, edits: Sequence[SpanEdit]) -> str:
    """Apply non-overlapping character span replacements preserving all other bytes."""
    ordered = sorted(edits, key=lambda e: (e.start, e.end), reverse=True)
    for idx in range(len(ordered) - 1):
        if ordered[idx].start < ordered[idx + 1].end:
            raise ValueError("overlapping source SDC edits")
    out = text
    for edit in ordered:
        out = out[: edit.start] + edit.replacement + out[edit.end :]
    return out


def compute_candidate_period(
    original_period: float,
    clock_slacks: Sequence[Tuple[str, float, float]],
    slack_percent: float = DEFAULT_SLACK_PERCENT,
    min_step_percent: float = DEFAULT_MIN_STEP_PERCENT,
    min_period: Optional[float] = None,
) -> Tuple[Optional[float], Optional[str]]:
    """Compute candidate period using the new-period slack target formula (Section 5.3)."""
    if not math.isfinite(original_period) or original_period <= 0.0:
        return None, f"original clock period ({original_period:g}) is not positive"
    if not math.isfinite(slack_percent) or not (-100.0 < slack_percent < 100.0):
        raise ValueError(
            "slack_percent must be finite and strictly between -100 and 100"
        )
    if not math.isfinite(min_step_percent) or not (0.0 <= min_step_percent < 100.0):
        raise ValueError("min_step_percent must be finite and in [0, 100)")
    if min_period is not None and (not math.isfinite(min_period) or min_period <= 0.0):
        raise ValueError("min_period must be finite and > 0")

    if not clock_slacks:
        return None, "no moved clock has constrained setup timing paths"

    t = slack_percent / 100.0
    ratios: List[float] = []
    worst_below: Optional[Tuple[float, str, float, float]] = None
    for name, period_i, slack_i in clock_slacks:
        if not math.isfinite(period_i) or period_i <= 0.0:
            return None, f"clock '{name}' period ({period_i:g}) is not positive"
        slack_ratio = slack_i / period_i
        if slack_ratio <= t:
            if worst_below is None or slack_ratio < worst_below[0]:
                worst_below = (slack_ratio, name, period_i, slack_i)
        else:
            ratios.append((1.0 - slack_ratio) / (1.0 - t))

    if worst_below is not None:
        _, name, period_i, slack_i = worst_below
        target_i = t * period_i
        return (
            None,
            f"measured setup slack ({slack_i:g}) for clock '{name}' is at or below "
            f"target ({target_i:g}, {slack_percent:g}% of period {period_i:g})",
        )

    r = max(ratios)
    p_raw = original_period * r * (1.0 + PERIOD_GUARD)
    candidate = round_up_sig_figs(p_raw, PERIOD_SIG_FIGS) if p_raw > 0.0 else p_raw
    if min_period is not None and candidate < min_period:
        candidate = min_period

    serialized = parse_finite_float(format_sdc_number(candidate))
    if serialized is None or serialized <= 0.0:
        return None, f"candidate period ({candidate:.12g}) is not positive"
    if min_period is not None and serialized < min_period:
        return (
            None,
            f"formatted candidate period ({serialized:.12g}) is below "
            f"minimum period ({min_period:.12g})",
        )
    candidate = serialized

    if candidate >= original_period:
        return (
            None,
            f"candidate period ({candidate:.12g}) is not shorter than "
            f"original period ({original_period:.12g})",
        )
    reduction_pct = (1.0 - candidate / original_period) * 100.0
    if min_step_percent > 0.0 and reduction_pct + 1e-10 < min_step_percent:
        return (
            None,
            f"period reduction ({reduction_pct:.2f}%) is below minimum step "
            f"({min_step_percent:g}%)",
        )
    return candidate, None


def _has_orfs_make_env(env: Dict[str, str]) -> bool:
    return bool(env.get("PLATFORM_DIR")) and all(k in env for k in ORFS_MAKE_ENV_KEYS)


def _tail_log(text: str, max_lines: int = 20) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return "(no output)"
    return "\n".join(lines[-max_lines:])


def _infer_time_unit_from_libs(lib_files: Sequence[str]) -> Optional[str]:
    candidates = list(lib_files)
    env_libs = os.environ.get("LIB_FILES", "")
    if not candidates and env_libs:
        candidates = shlex.split(env_libs)
    unit_re = re.compile(r'time_unit\s*:\s*"1([a-zA-Z]+)"')
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        try:
            opener = gzip.open if path.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="ignore") as f:
                for _ in range(80):
                    line = f.readline()
                    if not line:
                        break
                    match = unit_re.search(line)
                    if match:
                        return match.group(1)
        except OSError:
            continue
    return None


def run_openroad_measure(
    *,
    odb_path: str,
    sdc_path: str,
    spef_path: Optional[str],
    lib_files: Sequence[str],
    probe_sdcs: Sequence[str],
    openroad_exe: str,
) -> MeasureResult:
    util_dir = os.path.dirname(os.path.realpath(__file__))
    flow_dir = os.path.realpath(os.path.join(util_dir, ".."))
    scripts_dir = os.environ.get("SCRIPTS_DIR") or os.path.join(flow_dir, "scripts")
    tcl_script = os.path.join(util_dir, "tighten_clock.tcl")

    with tempfile.TemporaryDirectory(prefix="orfs_tighten_measure_") as tmp_dir:
        result_json = os.path.join(tmp_dir, "measure_result.json")
        env = dict(os.environ)
        env["SCRIPTS_DIR"] = scripts_dir
        env["UTILS_DIR"] = util_dir
        env["TIGHTEN_CLOCK_ODB"] = os.path.realpath(odb_path)
        env["TIGHTEN_CLOCK_SDC"] = os.path.realpath(sdc_path)
        env["TIGHTEN_CLOCK_SPEF"] = os.path.realpath(spef_path) if spef_path else ""
        env["TIGHTEN_CLOCK_LIBS"] = "\n".join(os.path.realpath(p) for p in lib_files)
        env["TIGHTEN_CLOCK_PROBES"] = "\n".join(os.path.realpath(p) for p in probe_sdcs)
        env["TIGHTEN_CLOCK_RESULT_JSON"] = result_json
        if not env.get("REPORTS_DIR"):
            env["REPORTS_DIR"] = tmp_dir
        if not env.get("RESULTS_DIR"):
            env["RESULTS_DIR"] = os.path.dirname(os.path.realpath(odb_path))
        if _has_orfs_make_env(env) and not env.get("WORK_HOME"):
            env["WORK_HOME"] = env.get("FLOW_HOME") or flow_dir

        exe_tokens = shlex.split(openroad_exe)
        cmd = [
            *exe_tokens,
            "-no_init",
            "-no_splash",
        ]
        num_cores = (env.get("NUM_CORES") or "").strip()
        if (
            num_cores
            and "-threads" not in exe_tokens
            and (num_cores == "max" or (num_cores.isdigit() and int(num_cores) > 0))
        ):
            cmd.extend(["-threads", num_cores])
        cmd.extend(["-exit", tcl_script])
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        except OSError as exc:
            raise OpenRoadError(f"OpenROAD launch failed: {exc}") from exc
        if proc.returncode != 0:
            tail = _tail_log(f"{proc.stdout}\n{proc.stderr}")
            raise OpenRoadError(
                f"OpenROAD measurement failed (exit {proc.returncode}):\n{tail}"
            )
        if not os.path.isfile(result_json):
            tail = _tail_log(f"{proc.stdout}\n{proc.stderr}")
            raise OpenRoadError(
                f"OpenROAD measurement did not write result file:\n{tail}"
            )
        with open(result_json, "r", encoding="utf-8") as f:
            data = json.load(f)

    time_unit = data.get("time_unit") or None
    clocks: Dict[str, MeasuredClock] = {}
    for name, raw in (data.get("clocks") or {}).items():
        period = parse_finite_float(raw.get("period"))
        if period is None:
            continue
        waveform = tuple(
            v
            for v in (parse_finite_float(e) for e in (raw.get("waveform") or []))
            if v is not None
        )
        clocks[name] = MeasuredClock(
            name=name,
            period=period,
            waveform=waveform,
            is_virtual=bool(raw.get("is_virtual", False)),
            is_generated=bool(raw.get("is_generated", False)),
            is_propagated=bool(raw.get("is_propagated", False)),
            slack=parse_finite_float(raw.get("slack")),
        )

    probes: List[ProbeSnapshot] = []
    for raw_probe in data.get("probes") or []:
        probe_clks = None
        if raw_probe.get("clocks") is not None:
            probe_clks = {}
            for cname, cdata in raw_probe["clocks"].items():
                p = parse_finite_float(cdata.get("period"))
                if p is None:
                    continue
                wf = tuple(
                    v
                    for v in (
                        parse_finite_float(e) for e in (cdata.get("waveform") or [])
                    )
                    if v is not None
                )
                probe_clks[cname] = (p, wf)
        probes.append(
            ProbeSnapshot(
                path=str(raw_probe.get("path", "")),
                error=raw_probe.get("error"),
                clocks=probe_clks,
            )
        )
    return MeasureResult(time_unit=time_unit, clocks=clocks, probes=probes)


def _output_leaf_path(dest_path: str) -> str:
    """Resolve parent directory symlinks without following a symlink at the leaf."""
    parent_raw, name = os.path.split(dest_path)
    if not name or name in (".", ".."):
        raise ValueError(f"invalid output file path: {dest_path}")
    parent = os.path.realpath(parent_raw or ".")
    return os.path.join(parent, name)


def _open_pinned_dir(path: Optional[str], *, create: bool = False) -> Optional[int]:
    """Open the resolved parent directory of a validated leaf path."""
    if not path:
        return None
    parent = os.path.dirname(path) or "."
    if create:
        os.makedirs(parent, exist_ok=True)
    elif not os.path.isdir(parent):
        return None
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if create:
        return os.open(parent, flags)
    try:
        return os.open(parent, flags)
    except OSError:
        return None


def _remove_output_leaf(path: Optional[str], *, dir_fd: Optional[int] = None) -> None:
    if not path:
        return
    if dir_fd is not None:
        try:
            os.unlink(os.path.basename(path), dir_fd=dir_fd)
        except FileNotFoundError:
            pass
        return
    if os.path.lexists(path):
        os.remove(path)


def _atomic_write_bytes(
    dest_path: str,
    payload: bytes,
    *,
    preserve_mode: bool = False,
    dir_fd: Optional[int] = None,
) -> None:
    if dir_fd is not None:
        name = os.path.basename(dest_path)
        if not name or name in (".", ".."):
            raise ValueError(f"invalid output file path: {dest_path}")
        mode = None
        if preserve_mode:
            st = os.lstat(name, dir_fd=dir_fd)
            if not stat.S_ISLNK(st.st_mode):
                mode = stat.S_IMODE(st.st_mode)
        create_mode = 0o600 if mode is not None else 0o666
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        tmp_name = None
        try:
            fd = None
            for _ in range(64):
                candidate = f".tighten_tmp_{os.getpid()}_{secrets.token_hex(8)}"
                try:
                    fd = os.open(candidate, flags, create_mode, dir_fd=dir_fd)
                    tmp_name = candidate
                    break
                except FileExistsError:
                    continue
                except FileNotFoundError as exc:
                    raise FileNotFoundError(
                        errno.ENOENT,
                        f"output directory was removed during the run: {dest_path}",
                        dest_path,
                    ) from exc
            if fd is None or tmp_name is None:
                raise FileExistsError(
                    f"could not create unique temporary file for {dest_path}"
                )
            try:
                tf = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with tf:
                tf.write(payload)
                tf.flush()
                os.fsync(tf.fileno())
                if mode is not None:
                    os.fchmod(tf.fileno(), mode)
            try:
                os.replace(tmp_name, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            except FileNotFoundError as exc:
                raise FileNotFoundError(
                    errno.ENOENT,
                    f"output directory was removed during the run: {dest_path}",
                    dest_path,
                ) from exc
            tmp_name = None
        finally:
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except FileNotFoundError:
                    pass
        return

    target = _output_leaf_path(dest_path)
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    mode = (
        stat.S_IMODE(os.lstat(target).st_mode)
        if preserve_mode and not os.path.islink(target)
        else None
    )
    create_mode = 0o600 if mode is not None else 0o666
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    tmp_dir = parent or "."
    tmp_path = None
    try:
        fd = None
        for _ in range(64):
            candidate = os.path.join(
                tmp_dir, f".tighten_tmp_{os.getpid()}_{secrets.token_hex(8)}"
            )
            try:
                fd = os.open(candidate, flags, create_mode)
                tmp_path = candidate
                break
            except FileExistsError:
                continue
        if fd is None or tmp_path is None:
            raise FileExistsError(
                f"could not create unique temporary file in {tmp_dir}"
            )
        try:
            tf = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with tf:
            tf.write(payload)
            tf.flush()
            os.fsync(tf.fileno())
        if mode is not None:
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path and os.path.lexists(tmp_path):
            os.remove(tmp_path)


def _sha256_file(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _atomic_replace_verified_source(
    source_sdc: str,
    expected_target: str,
    expected_sha256: str,
    payload: bytes,
) -> None:
    """Atomically replace resolved source_sdc only if its target and hash still match."""
    target = os.path.realpath(source_sdc)
    if target != expected_target or _sha256_file(target) != expected_sha256:
        raise RuntimeError(
            f"source SDC '{source_sdc}' changed during the run; refusing to overwrite"
        )
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    mode = stat.S_IMODE(os.stat(target).st_mode)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=parent or ".", prefix=".tighten_tmp_", delete=False
        ) as tf:
            tmp_path = tf.name
            tf.write(payload)
            tf.flush()
            os.fsync(tf.fileno())
        os.chmod(tmp_path, mode)
        if (
            os.path.realpath(source_sdc) != expected_target
            or _sha256_file(expected_target) != expected_sha256
        ):
            raise RuntimeError(
                f"source SDC '{source_sdc}' changed during the run; refusing to overwrite"
            )
        os.replace(tmp_path, expected_target)
        tmp_path = None
    finally:
        if tmp_path and os.path.lexists(tmp_path):
            os.remove(tmp_path)


def _save_report_json(
    path: Optional[str],
    report: TightenReport,
    *,
    dir_fd: Optional[int] = None,
) -> None:
    if not path:
        return
    data = json.dumps(asdict(report), indent=2) + "\n"
    _atomic_write_bytes(path, data.encode("utf-8"), dir_fd=dir_fd)


def _clear_outputs(
    outputs: Sequence[Optional[str]],
    inputs: Sequence[Optional[str]],
    *,
    create_dirs: bool = False,
) -> Tuple[List[Optional[str]], List[Optional[int]]]:
    protected = [path for path in inputs if path]
    pinned: List[Optional[str]] = []
    for path in outputs:
        if not path:
            pinned.append(None)
            continue
        leaf = _output_leaf_path(path)
        for other in protected:
            other_real = os.path.realpath(other)
            if (
                os.path.realpath(path) == other_real
                or leaf == other_real
                or (
                    os.path.exists(path)
                    and os.path.exists(other)
                    and os.path.samefile(path, other)
                )
            ):
                raise ValueError(f"output path {path} conflicts with {other}")
        protected.append(leaf)
        pinned.append(leaf)

    protected_parents: List[Tuple[int, int, str, str]] = []
    for other in inputs:
        if not other:
            continue
        other_real = os.path.realpath(other)
        other_dir, other_name = os.path.split(other_real)
        if other_dir and os.path.isdir(other_dir):
            try:
                st = os.stat(other_dir)
                protected_parents.append((st.st_dev, st.st_ino, other_name, other))
            except OSError:
                pass

    dir_fds: List[Optional[int]] = []
    try:
        for orig_path, leaf in zip(outputs, pinned):
            if not leaf:
                dir_fds.append(None)
                continue
            dir_fd = _open_pinned_dir(leaf, create=create_dirs)
            dir_fds.append(dir_fd)
            if dir_fd is not None:
                dir_st = os.fstat(dir_fd)
                leaf_name = os.path.basename(leaf)
                for p_dev, p_ino, p_name, p_orig in protected_parents:
                    if (
                        dir_st.st_dev == p_dev
                        and dir_st.st_ino == p_ino
                        and leaf_name == p_name
                    ):
                        raise ValueError(
                            f"output path {orig_path} conflicts with {p_orig}"
                        )
        for leaf, dir_fd in zip(pinned, dir_fds):
            if leaf and (dir_fd is not None or not create_dirs):
                if dir_fd is not None:
                    _remove_output_leaf(leaf, dir_fd=dir_fd)
    except BaseException:
        for fd in dir_fds:
            if fd is not None:
                os.close(fd)
        raise
    return pinned, dir_fds


def _check_stale_baseline(
    baseline: MeasureResult,
    checkpoint_clocks: Dict[str, ClockInfo],
    stage_prefix: str,
    metrics: Dict[str, object],
    report_clocks: Dict[str, Tuple[Optional[float], Optional[float], bool]],
    known_clocks: Sequence[str],
    rpt_label: Optional[str],
) -> Optional[str]:
    """Return a mismatch reason if source SDC does not match the completed run."""
    base_names = set(baseline.clocks.keys())
    ckpt_names = set(checkpoint_clocks.keys())
    if not ckpt_names or base_names != ckpt_names:
        return (
            "source SDC does not match the run "
            f"(source clocks: {', '.join(sorted(base_names)) or 'none'}; "
            f"checkpoint clocks: {', '.join(sorted(ckpt_names)) or 'none'})"
        )

    for name, bclk in sorted(baseline.clocks.items()):
        cinfo = checkpoint_clocks.get(name)
        if cinfo is None or cinfo.period is None:
            return (
                f"source SDC does not match the run "
                f"(cannot verify checkpoint period for clock '{name}')"
            )
        if not _within_stale_tol(bclk.period, cinfo.period, bclk.period):
            return (
                f"source SDC does not match the run "
                f"(clock '{name}' source period {_clean_period(bclk.period):g} "
                f"differs from checkpoint period {cinfo.period:g})"
            )

    for name, bclk in sorted(baseline.clocks.items()):
        metric_slack, _, err, unconstrained = resolve_clock_setup_slack(
            name,
            stage_prefix,
            metrics,
            report_clocks,
            known_clocks,
            rpt_label=rpt_label,
        )
        if metric_slack is not None:
            if bclk.slack is None:
                return (
                    f"source SDC does not match the run "
                    f"(clock '{name}' is unconstrained with source SDC but had "
                    f"stage slack {metric_slack:g})"
                )
            if not _within_stale_tol(bclk.slack, metric_slack, bclk.period):
                return (
                    f"source SDC does not match the run "
                    f"(clock '{name}' baseline slack {bclk.slack:g} "
                    f"differs from stage metric {metric_slack:g})"
                )
        elif bclk.slack is not None:
            if unconstrained:
                return (
                    f"source SDC does not match the run "
                    f"(clock '{name}' is constrained with source SDC, slack {bclk.slack:g}, "
                    f"but was unconstrained in stage metrics)"
                )
            return (
                f"source SDC does not match the run "
                f"(clock '{name}' is constrained with source SDC, slack {bclk.slack:g}, "
                f"but has no stage setup slack metric)"
            )
    return None


def _evaluate_probes(
    baseline: MeasureResult,
    probed_candidates: Sequence[SdcCandidate],
    probe_snapshots: Sequence[ProbeSnapshot],
    secondary_snapshots: Optional[Sequence[Optional[ProbeSnapshot]]] = None,
) -> List[EvaluatedProbe]:
    """Filter probes by Section 5.2 step 2 and record which clocks moved."""
    ref_periods = [
        clk.period
        for clk in baseline.clocks.values()
        if not clk.is_generated and clk.period > 0.0
    ]
    evaluated: List[EvaluatedProbe] = []
    base_names = set(baseline.clocks.keys())
    sec_list: Sequence[Optional[ProbeSnapshot]] = (
        secondary_snapshots
        if secondary_snapshots is not None
        else [None] * len(probed_candidates)
    )

    for cand, snap, snap2 in zip(probed_candidates, probe_snapshots, sec_list):
        if not any(
            math.isclose(cand.period_span.value, p, rel_tol=REL_TOL, abs_tol=0.0)
            for p in ref_periods
        ):
            continue
        if snap.error or snap.clocks is None:
            evaluated.append(
                EvaluatedProbe(
                    candidate=cand,
                    moved_factors={},
                    waveform_ratios={},
                    error=snap.error or "probe read returned no clocks",
                )
            )
            continue
        if set(snap.clocks.keys()) != base_names:
            evaluated.append(
                EvaluatedProbe(
                    candidate=cand,
                    moved_factors={},
                    waveform_ratios={},
                    error="probe changed the set of clocks",
                )
            )
            continue
        if snap2 is not None:
            primary_moved = tuple(
                sorted(
                    cname
                    for cname, bclk in baseline.clocks.items()
                    if bclk.period > 0.0
                    and snap.clocks[cname][0] > 0.0
                    and not math.isclose(
                        snap.clocks[cname][0] / bclk.period,
                        1.0,
                        rel_tol=REL_TOL,
                        abs_tol=0.0,
                    )
                )
            )
            if snap2.error or snap2.clocks is None:
                evaluated.append(
                    EvaluatedProbe(
                        candidate=cand,
                        moved_factors={},
                        waveform_ratios={},
                        error=snap2.error or "secondary probe read returned no clocks",
                        error_clocks=primary_moved,
                    )
                )
                continue
            if set(snap2.clocks.keys()) != base_names:
                evaluated.append(
                    EvaluatedProbe(
                        candidate=cand,
                        moved_factors={},
                        waveform_ratios={},
                        error="secondary probe changed the set of clocks",
                        error_clocks=primary_moved,
                    )
                )
                continue
        moved: Dict[str, float] = {}
        wf_ratios: Dict[str, Tuple[float, ...]] = {}
        waveform_err: Optional[str] = None
        for cname, bclk in baseline.clocks.items():
            p_probe, wf_probe = snap.clocks[cname]
            if bclk.period <= 0.0 or p_probe <= 0.0:
                continue
            factor = p_probe / bclk.period
            if not math.isclose(factor, 1.0, rel_tol=REL_TOL, abs_tol=0.0):
                moved[cname] = factor
                ratios = tuple(edge / p_probe for edge in wf_probe)
                wf_ratios[cname] = ratios
                if waveform_err is None:
                    if len(wf_probe) != len(bclk.waveform):
                        waveform_err = (
                            f"waveform edge count changed for clock '{cname}'"
                        )
                    elif snap2 is not None:
                        p_probe2, wf_probe2 = snap2.clocks[cname]
                        if p_probe2 <= 0.0 or not math.isclose(
                            p_probe2 / bclk.period,
                            PROBE_SCALE_2,
                            rel_tol=REL_TOL,
                            abs_tol=0.0,
                        ):
                            waveform_err = (
                                f"clock '{cname}' did not scale proportionally "
                                f"on secondary probe"
                            )
                        elif len(wf_probe2) != len(wf_probe):
                            waveform_err = (
                                f"waveform edge count changed for clock '{cname}'"
                            )
                        elif any(
                            not math.isclose(
                                r1, e2 / p_probe2, rel_tol=REL_TOL, abs_tol=1e-9
                            )
                            for r1, e2 in zip(ratios, wf_probe2)
                        ):
                            waveform_err = (
                                f"waveform of clock '{cname}' did not scale "
                                f"proportionally with its period"
                            )
                    elif any(
                        not math.isclose(
                            r1,
                            b_edge / bclk.period,
                            rel_tol=REL_TOL,
                            abs_tol=1e-9,
                        )
                        for r1, b_edge in zip(ratios, bclk.waveform)
                    ):
                        waveform_err = (
                            f"waveform of clock '{cname}' did not scale "
                            f"proportionally with its period"
                        )
        if waveform_err is not None:
            evaluated.append(
                EvaluatedProbe(
                    candidate=cand,
                    moved_factors={},
                    waveform_ratios={},
                    error=waveform_err,
                    error_clocks=tuple(sorted(moved.keys())),
                )
            )
            continue
        evaluated.append(
            EvaluatedProbe(
                candidate=cand,
                moved_factors=moved,
                waveform_ratios=wf_ratios,
                error=None,
            )
        )
    return evaluated


def _select_single_candidate_for_clock(
    clock_name: str, evaluated_probes: Sequence[EvaluatedProbe]
) -> Tuple[Optional[EvaluatedProbe], List[int], Optional[str]]:
    """Apply Section 5.2 step 4 and step 7 for one clock."""
    matching = [ep for ep in evaluated_probes if clock_name in ep.moved_factors]
    lines = sorted({ep.candidate.line for ep in matching})
    set_matches = [ep for ep in matching if ep.candidate.kind == "set"]
    period_matches = [ep for ep in matching if ep.candidate.kind == "create_clock"]

    if len(set_matches) == 1 and len(period_matches) == 0:
        chosen = set_matches[0]
    elif len(set_matches) == 0 and len(period_matches) == 1:
        chosen = period_matches[0]
    elif not matching:
        clock_failed = [
            ep
            for ep in evaluated_probes
            if ep.error
            and ep.error_clocks is not None
            and clock_name in ep.error_clocks
        ]
        if clock_failed:
            fail_lines = sorted({ep.candidate.line for ep in clock_failed})
            details = "; ".join(
                f"line {ep.candidate.line}: {ep.error}" for ep in clock_failed
            )
            return (
                None,
                fail_lines,
                f"no source SDC candidate line sets the period of clock '{clock_name}' "
                f"(probe failures: {details})",
            )
        unattributed = [
            ep for ep in evaluated_probes if ep.error and ep.error_clocks is None
        ]
        if unattributed:
            details = "; ".join(
                f"line {ep.candidate.line}: {ep.error}" for ep in unattributed
            )
            return (
                None,
                [],
                f"no source SDC candidate line sets the period of clock '{clock_name}' "
                f"(probe failures: {details})",
            )
        return (
            None,
            [],
            f"no source SDC candidate line sets the period of clock '{clock_name}'",
        )
    else:
        line_desc = ", ".join(str(n) for n in lines)
        return (
            None,
            lines,
            f"multiple source SDC lines move clock '{clock_name}' (lines {line_desc})",
        )

    factors = list(chosen.moved_factors.values())
    ref_factor = factors[0]
    if any(
        not math.isclose(f, ref_factor, rel_tol=REL_TOL, abs_tol=0.0) for f in factors
    ):
        return (
            None,
            [chosen.candidate.line],
            f"source SDC line {chosen.candidate.line} moves clocks by different "
            f"factors ({', '.join(f'{k}:{v:.6g}' for k, v in sorted(chosen.moved_factors.items()))})",
        )
    if not math.isclose(ref_factor, PROBE_SCALE, rel_tol=REL_TOL, abs_tol=0.0):
        return (
            None,
            [chosen.candidate.line],
            f"source SDC line {chosen.candidate.line} moves clock '{clock_name}' "
            f"non-proportionally (factor {ref_factor:.6g} != {PROBE_SCALE:g})",
        )
    return chosen, [chosen.candidate.line], None


def _find_companion_clocks(target_clock: str, baseline: MeasureResult) -> List[str]:
    """Section 5.2 step 5 companion virtual clock rule for create_clock -period."""
    target_period = baseline.clocks[target_clock].period
    primary = [
        name
        for name, info in baseline.clocks.items()
        if not info.is_virtual and not info.is_generated
    ]
    virtual = [
        name
        for name, info in baseline.clocks.items()
        if info.is_virtual and not info.is_generated
    ]
    allowed_names = {f"vclk_{target_clock}"}
    if len(primary) == 1 and len(virtual) == 1:
        allowed_names.update({"vclk", f"v{target_clock}"})
    return sorted(
        name
        for name in virtual
        if name in allowed_names
        and math.isclose(
            baseline.clocks[name].period, target_period, rel_tol=REL_TOL, abs_tol=0.0
        )
    )


def _select_edits_for_clock(
    target_clock: str,
    explicit_linked: Sequence[str],
    baseline: MeasureResult,
    evaluated_probes: Sequence[EvaluatedProbe],
) -> Tuple[
    List[SdcCandidate],
    List[str],
    Dict[str, Tuple[float, ...]],
    List[int],
    Optional[str],
]:
    """Select candidate lines and moved clocks for target_clock (Section 5.2 steps 4-7)."""
    chosen, lines, err = _select_single_candidate_for_clock(
        target_clock, evaluated_probes
    )
    if err or chosen is None:
        return [], [target_clock], {}, lines, err

    selected_probes: List[EvaluatedProbe] = [chosen]
    moved_set: Set[str] = set(chosen.moved_factors.keys())
    wf_ratios: Dict[str, Tuple[float, ...]] = dict(chosen.waveform_ratios)
    target_period = baseline.clocks[target_clock].period

    extra_clocks: List[str] = []
    if explicit_linked:
        for lk in explicit_linked:
            if lk == target_clock:
                continue
            lk_period = baseline.clocks[lk].period
            if not math.isclose(lk_period, target_period, rel_tol=REL_TOL, abs_tol=0.0):
                return (
                    [],
                    sorted(moved_set),
                    {},
                    sorted({p.candidate.line for p in selected_probes}),
                    f"linked clock '{lk}' period ({_clean_period(lk_period):g}) "
                    f"does not match target clock '{target_clock}' period "
                    f"({_clean_period(target_period):g})",
                )
            extra_clocks.append(lk)
    elif chosen.candidate.kind == "create_clock":
        extra_clocks = _find_companion_clocks(target_clock, baseline)

    seen_spans = {
        (chosen.candidate.period_span.start, chosen.candidate.period_span.end)
    }
    for extra in extra_clocks:
        if extra in moved_set:
            continue
        extra_probe, extra_lines, extra_err = _select_single_candidate_for_clock(
            extra, evaluated_probes
        )
        if extra_err or extra_probe is None:
            all_lines = sorted(
                {p.candidate.line for p in selected_probes} | set(extra_lines)
            )
            return [], sorted(moved_set), {}, all_lines, extra_err
        span_key = (
            extra_probe.candidate.period_span.start,
            extra_probe.candidate.period_span.end,
        )
        if span_key in seen_spans:
            continue
        overlap = moved_set & set(extra_probe.moved_factors.keys())
        if overlap:
            all_lines = sorted(
                {p.candidate.line for p in selected_probes}
                | {extra_probe.candidate.line}
            )
            return (
                [],
                sorted(moved_set),
                {},
                all_lines,
                f"source SDC lines {', '.join(str(n) for n in all_lines)} "
                f"overlap on clocks {', '.join(sorted(overlap))}",
            )
        seen_spans.add(span_key)
        selected_probes.append(extra_probe)
        moved_set.update(extra_probe.moved_factors.keys())
        wf_ratios.update(extra_probe.waveform_ratios)

    source_lines = sorted({p.candidate.line for p in selected_probes})
    candidates = [p.candidate for p in selected_probes]
    return candidates, sorted(moved_set), wf_ratios, source_lines, None


def _verify_trial_clocks(
    prev_meas: MeasureResult,
    trial_meas: MeasureResult,
    moved_clocks: Sequence[str],
    expected_scale: float,
    probe_wf_ratios: Dict[str, Tuple[float, ...]],
) -> Optional[str]:
    """Verify Section 5.4 step 4 clock and waveform invariants."""
    if set(trial_meas.clocks.keys()) != set(prev_meas.clocks.keys()):
        return "trial SDC changed the set of clocks"
    moved_set = set(moved_clocks)
    for cname, tclk in sorted(trial_meas.clocks.items()):
        pclk = prev_meas.clocks[cname]
        if cname in moved_set:
            if tclk.period >= pclk.period:
                return (
                    f"moved clock '{cname}' period ({tclk.period:.12g}) "
                    f"is not shorter than previous period ({pclk.period:.12g})"
                )
            expected_p = pclk.period * expected_scale
            if not math.isclose(tclk.period, expected_p, rel_tol=REL_TOL, abs_tol=0.0):
                return (
                    f"moved clock '{cname}' period ({tclk.period:.12g}) "
                    f"did not match expected {expected_p:.12g}"
                )
            expected_ratios = probe_wf_ratios.get(cname, ())
            if len(tclk.waveform) != len(expected_ratios):
                return f"moved clock '{cname}' waveform edge count changed"
            for edge, ratio in zip(tclk.waveform, expected_ratios):
                actual_ratio = edge / tclk.period
                if not math.isclose(actual_ratio, ratio, rel_tol=REL_TOL, abs_tol=1e-9):
                    return (
                        f"moved clock '{cname}' waveform ratio ({actual_ratio:.6g}) "
                        f"did not match probe ratio ({ratio:.6g})"
                    )
        else:
            if not math.isclose(tclk.period, pclk.period, rel_tol=REL_TOL, abs_tol=0.0):
                return (
                    f"unmoved clock '{cname}' period changed from "
                    f"{_clean_period(pclk.period):g} to {_clean_period(tclk.period):g}"
                )
            if len(tclk.waveform) != len(pclk.waveform):
                return f"unmoved clock '{cname}' waveform changed"
            for new_e, old_e in zip(tclk.waveform, pclk.waveform):
                if not math.isclose(
                    new_e, old_e, rel_tol=REL_TOL, abs_tol=1e-9 * max(pclk.period, 1.0)
                ):
                    return f"unmoved clock '{cname}' waveform changed"
    return None


def _verify_trial_slacks(
    prev_meas: MeasureResult,
    trial_meas: MeasureResult,
    t: float,
) -> Optional[str]:
    """Verify Section 5.4 step 5 setup slack limits on every constrained clock."""
    failures: List[str] = []
    for cname, tclk in sorted(trial_meas.clocks.items()):
        before_c = prev_meas.clocks[cname].slack
        if tclk.slack is None:
            if before_c is not None:
                failures.append(
                    f"clock '{cname}' lost setup timing measurement "
                    f"(was {before_c:g})"
                )
            continue
        p_c = tclk.period
        limit_c = min(before_c, t * p_c) if before_c is not None else t * p_c
        if tclk.slack < limit_c - REL_TOL * p_c:
            failures.append(
                f"clock '{cname}' (slack {tclk.slack:g} < limit {limit_c:g})"
            )
    if failures:
        return (
            "recheck failed setup timing on "
            + "; ".join(failures)
            + "; try TIGHTEN_LINKED_CLOCKS or a higher TIGHTEN_MIN_PERIOD"
        )
    return None


def _fast_path_check_clock(
    clock_name: str,
    linked_list: Sequence[str],
    clocks: Dict[str, ClockInfo],
    stage_prefix: str,
    metrics: Dict[str, object],
    report_clocks: Dict[str, Tuple[Optional[float], Optional[float], bool]],
    known_clocks: Sequence[str],
    rpt_label: Optional[str],
    slack_percent: float,
    min_step_percent: float,
    min_period: Optional[float],
) -> Tuple[Optional[ClockReport], bool]:
    """Return (kept ClockReport or None, is_missing_metric) from stage metrics."""
    t = slack_percent / 100.0
    info = clocks[clock_name]
    original_period = info.period
    if original_period is None or original_period <= 0.0:
        return (
            ClockReport(
                clock=clock_name,
                moved_clocks=[clock_name, *linked_list],
                status="kept",
                original_period=original_period,
                final_period=original_period,
                reason=f"original period for clock '{clock_name}' could not be determined",
            ),
            False,
        )

    for lk in linked_list:
        lk_period = clocks[lk].period
        if lk_period is not None and not _within_stale_tol(
            lk_period, original_period, original_period
        ):
            return (
                ClockReport(
                    clock=clock_name,
                    moved_clocks=[clock_name, *linked_list],
                    status="kept",
                    original_period=original_period,
                    target_slack=t * original_period,
                    final_period=original_period,
                    reason=(
                        f"linked clock '{lk}' period ({lk_period:g}) does not match "
                        f"target clock '{clock_name}' period ({original_period:g})"
                    ),
                ),
                False,
            )

    has_unresolved_gen = any(
        c.is_generated and c.master_clock not in clocks for c in clocks.values()
    )
    check_targets = [clock_name, *linked_list]
    checked_slacks: List[Tuple[str, float, float]] = []
    for target in check_targets:
        derived = find_derived_generated_clocks([target], clocks)
        for name, scale in [(target, 1.0), *derived]:
            slack, _, err, unconstrained = resolve_clock_setup_slack(
                name,
                stage_prefix,
                metrics,
                report_clocks,
                known_clocks,
                rpt_label=rpt_label,
            )
            if unconstrained:
                continue
            if err or slack is None:
                return (
                    ClockReport(
                        clock=clock_name,
                        moved_clocks=[clock_name, *linked_list],
                        status="kept",
                        original_period=original_period,
                        target_slack=t * original_period,
                        final_period=original_period,
                        reason=err or f"missing setup slack for clock '{name}'",
                    ),
                    True,
                )
            p_i = clocks[name].period
            if p_i is None and scale is not None:
                p_i = original_period * scale
            if p_i is not None and p_i > 0.0:
                checked_slacks.append((name, p_i, slack))

    if not checked_slacks:
        if has_unresolved_gen:
            return None, False
        return (
            ClockReport(
                clock=clock_name,
                moved_clocks=[clock_name, *linked_list],
                status="kept",
                original_period=original_period,
                target_slack=t * original_period,
                final_period=original_period,
                reason=f"clock '{clock_name}' is unconstrained (no setup timing paths)",
            ),
            False,
        )

    worst_slack = min(s for _, _, s in checked_slacks)
    cand, reason = compute_candidate_period(
        original_period=original_period,
        clock_slacks=checked_slacks,
        slack_percent=slack_percent,
        min_step_percent=min_step_percent,
        min_period=min_period,
    )
    if cand is None:
        return (
            ClockReport(
                clock=clock_name,
                moved_clocks=[clock_name, *linked_list],
                status="kept",
                original_period=original_period,
                measured_slack=worst_slack,
                target_slack=t * original_period,
                candidate_period=None,
                final_period=original_period,
                reason=reason or "clock cannot be tightened",
            ),
            False,
        )
    return None, False


def _resolve_inputs(
    *,
    logs_dir: Optional[str],
    reports_dir: Optional[str],
    results_dir: Optional[str],
    stage: str,
    metrics_path: Optional[str],
    report_path: Optional[str],
    sdc_path: Optional[str],
    odb_path: Optional[str],
    spef_path: Optional[str],
    source_sdc: Optional[str],
    output_sdc: Optional[str],
) -> Tuple[
    Optional[str],
    Optional[str],
    str,
    str,
    Optional[str],
    str,
    Optional[str],
    Optional[str],
]:
    stage_info = STAGE_FILES.get(stage)
    stage_json = (
        os.path.join(logs_dir, stage_info.json_name)
        if logs_dir and stage_info
        else None
    )
    resolved_metrics = metrics_path
    if not resolved_metrics:
        if stage_json and os.path.isfile(stage_json):
            resolved_metrics = stage_json
        elif reports_dir:
            metadata = os.path.join(reports_dir, "metadata.json")
            if os.path.isfile(metadata):
                resolved_metrics = metadata
    resolved_rpt = report_path or (
        os.path.join(reports_dir, stage_info.rpt_name)
        if reports_dir and stage_info
        else None
    )
    resolved_odb = odb_path or (
        os.path.join(results_dir, stage_info.odb_name)
        if results_dir and stage_info
        else ""
    )
    resolved_sdc = sdc_path
    if not resolved_sdc and odb_path:
        stem, _ = os.path.splitext(odb_path)
        candidate = f"{stem}.sdc"
        if os.path.isfile(candidate):
            resolved_sdc = candidate
    if not resolved_sdc and results_dir and stage_info:
        resolved_sdc = os.path.join(results_dir, stage_info.sdc_name)
    resolved_sdc = resolved_sdc or ""

    resolved_spef = spef_path
    candidate_spef = (
        os.path.join(results_dir, stage_info.spef_name)
        if results_dir and stage_info and stage_info.spef_name
        else None
    )
    if (
        not resolved_spef
        and not _has_orfs_make_env(os.environ)
        and candidate_spef
        and os.path.isfile(candidate_spef)
    ):
        resolved_spef = candidate_spef

    resolved_source_sdc = source_sdc or os.environ.get("SDC_FILE") or ""
    resolved_output_sdc = output_sdc or (
        os.path.join(results_dir, "tightened_clks.sdc") if results_dir else None
    )
    return (
        resolved_metrics,
        resolved_rpt,
        resolved_odb,
        resolved_sdc,
        resolved_spef,
        resolved_source_sdc,
        resolved_output_sdc,
        candidate_spef,
    )


def run_workflow(
    *,
    logs_dir: Optional[str] = None,
    reports_dir: Optional[str] = None,
    results_dir: Optional[str] = None,
    stage: str = "finish",
    metrics_path: Optional[str] = None,
    report_path: Optional[str] = None,
    sdc_path: Optional[str] = None,
    odb_path: Optional[str] = None,
    spef_path: Optional[str] = None,
    source_sdc: Optional[str] = None,
    lib_files: Sequence[str] = (),
    clock: Optional[str] = None,
    linked_clocks: Sequence[str] = (),
    slack_percent: float = DEFAULT_SLACK_PERCENT,
    min_step_percent: float = DEFAULT_MIN_STEP_PERCENT,
    min_period: Optional[float] = None,
    output_sdc: Optional[str] = None,
    report_json: Optional[str] = None,
    apply_changes: bool = False,
    openroad_exe: Optional[str] = None,
    measure_runner: Callable[..., MeasureResult] = run_openroad_measure,
) -> Tuple[TightenReport, Optional[str]]:
    """Run the clock-tightening workflow and return (TightenReport, time_unit)."""
    (
        resolved_metrics,
        resolved_rpt,
        resolved_odb,
        resolved_sdc,
        resolved_spef,
        resolved_source_sdc,
        resolved_output_sdc,
        candidate_spef,
    ) = _resolve_inputs(
        logs_dir=logs_dir,
        reports_dir=reports_dir,
        results_dir=results_dir,
        stage=stage,
        metrics_path=metrics_path,
        report_path=report_path,
        sdc_path=sdc_path,
        odb_path=odb_path,
        spef_path=spef_path,
        source_sdc=source_sdc,
        output_sdc=output_sdc,
    )

    extra_protected: List[Optional[str]] = []
    if stage not in STAGE_FILES:
        for sf in STAGE_FILES.values():
            if logs_dir:
                extra_protected.append(os.path.join(logs_dir, sf.json_name))
            if reports_dir:
                extra_protected.append(os.path.join(reports_dir, sf.rpt_name))
            if results_dir:
                extra_protected.append(os.path.join(results_dir, sf.odb_name))
                extra_protected.append(os.path.join(results_dir, sf.sdc_name))
                if sf.spef_name:
                    extra_protected.append(os.path.join(results_dir, sf.spef_name))

    protected_inputs = (
        resolved_odb,
        resolved_sdc,
        resolved_source_sdc,
        spef_path,
        candidate_spef,
        resolved_metrics,
        resolved_rpt,
        *lib_files,
        *extra_protected,
    )
    (pinned_output_sdc, report_json), (out_dir_fd, rep_dir_fd) = _clear_outputs(
        (resolved_output_sdc, report_json),
        protected_inputs,
        create_dirs=False,
    )
    try:
        if stage not in STAGE_FILES:
            raise ValueError(
                f"unsupported stage '{stage}'; expected one of {', '.join(STAGE_FILES)}"
            )
        if not math.isfinite(slack_percent) or not (-100.0 < slack_percent < 100.0):
            raise ValueError(
                f"slack_percent ({slack_percent}) must be finite and strictly between -100 and 100"
            )
        if not math.isfinite(min_step_percent) or not (0.0 <= min_step_percent < 100.0):
            raise ValueError(
                f"min_step_percent ({min_step_percent}) must be finite and in [0, 100)"
            )
        if min_period is not None and (
            not math.isfinite(min_period) or min_period <= 0.0
        ):
            raise ValueError(f"min_period ({min_period}) must be finite and > 0")
        if (linked_clocks or min_period is not None) and not clock:
            raise ValueError(
                "TIGHTEN_LINKED_CLOCKS and TIGHTEN_MIN_PERIOD require TIGHTEN_CLOCK (--clock)"
            )

        stage_info = STAGE_FILES[stage]

        if not resolved_source_sdc or not os.path.isfile(resolved_source_sdc):
            name = resolved_source_sdc or "<unspecified --source-sdc / SDC_FILE>"
            raise ValueError(
                f"source SDC file not found: {name}; pass --source-sdc or set SDC_FILE "
                f"(after running stage '{stage}')"
            )
        if not resolved_odb or not os.path.isfile(resolved_odb):
            name = resolved_odb or stage_info.odb_name
            raise ValueError(
                f"checkpoint ODB file not found: {name}; run stage '{stage}' first"
            )
        if not resolved_sdc or not os.path.isfile(resolved_sdc):
            name = resolved_sdc or stage_info.sdc_name
            raise ValueError(
                f"checkpoint SDC file not found: {name}; run stage '{stage}' first"
            )

        has_metrics_file = bool(resolved_metrics and os.path.isfile(resolved_metrics))
        has_report_file = bool(resolved_rpt and os.path.isfile(resolved_rpt))
        if metrics_path and not os.path.isfile(metrics_path):
            raise ValueError(
                f"metrics file not found: {metrics_path}; run stage '{stage}' first"
            )
        if not has_metrics_file and not has_report_file:
            expected_metrics = (
                os.path.join(logs_dir, stage_info.json_name)
                if logs_dir
                else stage_info.json_name
            )
            raise ValueError(
                f"metrics file not found: {expected_metrics}; run stage '{stage}' first"
            )

        initial_source_target = os.path.realpath(resolved_source_sdc)
        with open(initial_source_target, "rb") as f:
            source_bytes = f.read()
        initial_sha256 = hashlib.sha256(source_bytes).hexdigest()
        source_text = source_bytes.decode("utf-8")

        metrics = _load_json_dict(resolved_metrics) if has_metrics_file else {}
        report_clocks: Dict[str, Tuple[Optional[float], Optional[float], bool]] = {}
        if has_report_file and resolved_rpt:
            report_clocks = parse_clock_setup_report(resolved_rpt)

        checkpoint_clocks = _populate_generated_clock_periods(
            parse_sdc_clocks(resolved_sdc)
        )
        if not checkpoint_clocks:
            raise ValueError(
                f"no clocks found in checkpoint SDC '{resolved_sdc}'; "
                f"run stage '{stage}' first"
            )
        clocks: Dict[str, ClockInfo] = dict(checkpoint_clocks)
        metadata_periods = {
            name: info.period
            for name, info in _extract_clocks_from_metadata(metrics).items()
        }
        report_periods = {name: row[0] for name, row in report_clocks.items()}
        metadata_matches = _periods_match(clocks, metadata_periods)
        report_matches = _periods_match(clocks, report_periods)
        if not report_matches:
            report_clocks = {}
            report_periods = {}
        elif has_metrics_file:
            report_clocks = {name: row for name, row in report_clocks.items() if row[2]}
        verified_periods: Dict[str, Optional[float]] = {}
        if metadata_matches:
            verified_periods.update(metadata_periods)
        if report_matches:
            verified_periods.update(report_periods)
        for name, period in verified_periods.items():
            if name in clocks and clocks[name].period is None and period is not None:
                clocks[name] = replace(clocks[name], period=period)

        all_clock_names = sorted(clocks)
        primary_clocks = sorted(
            name
            for name, info in clocks.items()
            if not info.is_virtual and not info.is_generated
        )

        if clock is not None and clock not in clocks:
            raise ValueError(
                f"unknown clock '{clock}'; available clocks: "
                f"{', '.join(all_clock_names) or 'none'}"
            )
        for lk in linked_clocks:
            if lk not in clocks:
                raise ValueError(
                    f"unknown linked clock '{lk}'; available clocks: "
                    f"{', '.join(all_clock_names) or 'none'}"
                )
        if clock is None and not primary_clocks:
            raise ValueError(
                f"no primary clocks found; available clocks: "
                f"{', '.join(all_clock_names) or 'none'}"
            )

        if (pinned_output_sdc and out_dir_fd is None) or (
            report_json and rep_dir_fd is None
        ):
            for fd in (out_dir_fd, rep_dir_fd):
                if fd is not None:
                    os.close(fd)
            out_dir_fd = None
            rep_dir_fd = None
            (pinned_output_sdc, report_json), (out_dir_fd, rep_dir_fd) = _clear_outputs(
                (resolved_output_sdc, report_json),
                protected_inputs,
                create_dirs=True,
            )

        return _run_workflow_body(
            stage=stage,
            stage_info=stage_info,
            has_metrics_file=has_metrics_file,
            resolved_rpt=resolved_rpt,
            resolved_odb=resolved_odb,
            resolved_sdc=resolved_sdc,
            resolved_spef=resolved_spef,
            resolved_source_sdc=resolved_source_sdc,
            initial_source_target=initial_source_target,
            initial_sha256=initial_sha256,
            source_text=source_text,
            metrics=metrics,
            report_clocks=report_clocks,
            checkpoint_clocks=checkpoint_clocks,
            clocks=clocks,
            metadata_matches=metadata_matches,
            report_matches=report_matches,
            all_clock_names=all_clock_names,
            primary_clocks=primary_clocks,
            pinned_output_sdc=pinned_output_sdc,
            report_json=report_json,
            out_dir_fd=out_dir_fd,
            rep_dir_fd=rep_dir_fd,
            lib_files=lib_files,
            clock=clock,
            linked_clocks=linked_clocks,
            slack_percent=slack_percent,
            min_step_percent=min_step_percent,
            min_period=min_period,
            apply_changes=apply_changes,
            openroad_exe=openroad_exe,
            measure_runner=measure_runner,
        )
    finally:
        for fd in (out_dir_fd, rep_dir_fd):
            if fd is not None:
                os.close(fd)


def _run_workflow_body(
    *,
    stage: str,
    stage_info: StageFiles,
    has_metrics_file: bool,
    resolved_rpt: Optional[str],
    resolved_odb: str,
    resolved_sdc: str,
    resolved_spef: Optional[str],
    resolved_source_sdc: str,
    initial_source_target: str,
    initial_sha256: str,
    source_text: str,
    metrics: Dict[str, object],
    report_clocks: Dict[str, Tuple[Optional[float], Optional[float], bool]],
    checkpoint_clocks: Dict[str, ClockInfo],
    clocks: Dict[str, ClockInfo],
    metadata_matches: bool,
    report_matches: bool,
    all_clock_names: List[str],
    primary_clocks: List[str],
    pinned_output_sdc: Optional[str],
    report_json: Optional[str],
    out_dir_fd: Optional[int],
    rep_dir_fd: Optional[int],
    lib_files: Sequence[str],
    clock: Optional[str],
    linked_clocks: Sequence[str],
    slack_percent: float,
    min_step_percent: float,
    min_period: Optional[float],
    apply_changes: bool,
    openroad_exe: Optional[str],
    measure_runner: Callable[..., MeasureResult],
) -> Tuple[TightenReport, Optional[str]]:
    t = slack_percent / 100.0
    time_unit = _infer_time_unit_from_libs(lib_files)
    report = TightenReport(
        schema=SCHEMA_VERSION,
        stage=stage,
        slack_percent=float(slack_percent),
        min_step_percent=float(min_step_percent),
        source_sdc=resolved_source_sdc,
        source_sdc_sha256=initial_sha256,
        output_sdc=None,
        applied=False,
    )

    # Selected clock is generated or virtual -> kept, naming primary clocks.
    if clock is not None:
        cinfo = clocks[clock]
        if cinfo.is_generated or cinfo.is_virtual:
            kind_label = "generated" if cinfo.is_generated else "virtual"
            prim_desc = ", ".join(primary_clocks) if primary_clocks else "none"
            report.clocks = [
                ClockReport(
                    clock=clock,
                    moved_clocks=[clock],
                    status="kept",
                    original_period=cinfo.period,
                    target_slack=(
                        t * cinfo.period if cinfo.period is not None else None
                    ),
                    final_period=cinfo.period,
                    reason=(
                        f"clock '{clock}' is a {kind_label} clock; "
                        f"primary clocks: {prim_desc}"
                    ),
                )
            ]
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)
            return report, time_unit
        selected_clocks = [clock]
    else:
        selected_clocks = list(primary_clocks)

    linked_list = [c for c in dict.fromkeys(linked_clocks) if c != clock]

    if not metadata_matches or (not has_metrics_file and not report_matches):
        report.clocks = [
            ClockReport(
                clock=name,
                moved_clocks=[name, *linked_list] if name == clock else [name],
                status="kept",
                original_period=clocks[name].period,
                target_slack=(
                    t * clocks[name].period if clocks[name].period is not None else None
                ),
                final_period=clocks[name].period,
                reason="timing metrics and checkpoint SDC have different clock periods",
            )
            for name in selected_clocks
        ]
        _save_report_json(report_json, report, dir_fd=rep_dir_fd)
        return report, time_unit

    # Fast path: check stage metrics before starting OpenROAD.
    rpt_label = os.path.basename(resolved_rpt) if resolved_rpt else None
    fast_results: Dict[str, Optional[ClockReport]] = {}
    fast_missing_metric: Set[str] = set()
    for name in selected_clocks:
        fast_entry, is_missing_metric = _fast_path_check_clock(
            clock_name=name,
            linked_list=linked_list if name == clock else (),
            clocks=clocks,
            stage_prefix=stage_info.metric_prefix,
            metrics=metrics,
            report_clocks=report_clocks,
            known_clocks=all_clock_names,
            rpt_label=rpt_label,
            slack_percent=slack_percent,
            min_step_percent=min_step_percent,
            min_period=min_period if name == clock else None,
        )
        fast_results[name] = fast_entry
        if is_missing_metric:
            fast_missing_metric.add(name)

    if all(fast_results[name] is not None for name in selected_clocks):
        report.clocks = [fast_results[name] for name in selected_clocks]  # type: ignore[misc]
        _save_report_json(report_json, report, dir_fd=rep_dir_fd)
        return report, time_unit

    # Write initial pending report before starting baseline OpenROAD (Section 5.5).
    report.clocks = [
        ClockReport(
            clock=name,
            moved_clocks=[name, *linked_list] if name == clock else [name],
            status="pending",
            original_period=clocks[name].period,
            target_slack=(
                t * clocks[name].period if clocks[name].period is not None else None
            ),
            final_period=None,
            reason="",
        )
        for name in selected_clocks
    ]
    _save_report_json(report_json, report, dir_fd=rep_dir_fd)

    all_candidates = find_sdc_candidates(source_text)
    ckpt_ref_periods = [
        info.period
        for info in clocks.values()
        if not info.is_generated and info.period is not None and info.period > 0.0
    ]
    if ckpt_ref_periods:
        probed_candidates = [
            cand
            for cand in all_candidates
            if any(
                _within_stale_tol(cand.period_span.value, p, p)
                for p in ckpt_ref_periods
            )
        ]
    else:
        probed_candidates = list(all_candidates)

    exe = openroad_exe or os.environ.get("OPENROAD_EXE") or "openroad"

    with tempfile.TemporaryDirectory(prefix="orfs_tighten_sdcs_") as sdc_tmp:
        probe_paths: List[str] = []
        include_ckpt_probe = measure_runner is run_openroad_measure and any(
            info.period is None for info in checkpoint_clocks.values()
        )
        if include_ckpt_probe:
            probe_paths.append(resolved_sdc)
        probe_slots: List[Tuple[int, Optional[int]]] = []
        ckpt_offset = 1 if include_ckpt_probe else 0
        for idx, cand in enumerate(probed_candidates):
            primary_idx = len(probe_paths) - ckpt_offset
            probe_text = apply_span_edits(source_text, build_probe_edits(cand))
            probe_file = os.path.join(sdc_tmp, f"probe_{idx}.sdc")
            with open(probe_file, "wb") as pf:
                pf.write(probe_text.encode("utf-8"))
            probe_paths.append(probe_file)
            secondary_idx: Optional[int] = None
            raw_tok = source_text[cand.period_span.start : cand.period_span.end]
            if "." not in raw_tok and "e" not in raw_tok.lower():
                secondary_idx = len(probe_paths) - ckpt_offset
                probe_text2 = apply_span_edits(
                    source_text, build_probe_edits(cand, factor=PROBE_SCALE_2)
                )
                probe_file2 = os.path.join(sdc_tmp, f"probe_{idx}_b.sdc")
                with open(probe_file2, "wb") as pf:
                    pf.write(probe_text2.encode("utf-8"))
                probe_paths.append(probe_file2)
            probe_slots.append((primary_idx, secondary_idx))

        try:
            baseline = measure_runner(
                odb_path=resolved_odb,
                sdc_path=resolved_source_sdc,
                spef_path=resolved_spef,
                lib_files=list(lib_files),
                probe_sdcs=probe_paths,
                openroad_exe=exe,
            )
        except (OpenRoadError, OSError, RuntimeError, ValueError) as exc:
            report.clocks[0].status = "failed"
            report.clocks[0].final_period = report.clocks[0].original_period
            report.clocks[0].reason = str(exc)
            report.output_sdc = None
            report.applied = False
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)
            raise OpenRoadError(str(exc)) from exc

        if baseline.time_unit:
            time_unit = baseline.time_unit

        candidate_probes = baseline.probes
        if include_ckpt_probe and baseline.probes:
            ckpt_probe = baseline.probes[0]
            candidate_probes = baseline.probes[1:]
            if ckpt_probe.error is None and ckpt_probe.clocks is not None:
                for name, info in list(checkpoint_clocks.items()):
                    if info.period is None and name in ckpt_probe.clocks:
                        ckpt_p, _ = ckpt_probe.clocks[name]
                        if ckpt_p > 0.0:
                            checkpoint_clocks[name] = replace(info, period=ckpt_p)

        stale_reason = _check_stale_baseline(
            baseline=baseline,
            checkpoint_clocks=checkpoint_clocks,
            stage_prefix=stage_info.metric_prefix,
            metrics=metrics,
            report_clocks=report_clocks,
            known_clocks=all_clock_names,
            rpt_label=rpt_label,
        )
        if stale_reason is not None:
            for entry in report.clocks:
                bclk = baseline.clocks.get(entry.clock)
                p_orig = bclk.period if bclk is not None else entry.original_period
                entry.status = "kept"
                entry.original_period = p_orig
                entry.target_slack = t * p_orig if p_orig is not None else None
                entry.final_period = p_orig
                entry.reason = stale_reason
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)
            return report, time_unit

        primary_probes = [
            candidate_probes[p_idx]
            for p_idx, _ in probe_slots
            if p_idx < len(candidate_probes)
        ]
        secondary_probes: List[Optional[ProbeSnapshot]] = [
            (
                candidate_probes[s_idx]
                if s_idx is not None and s_idx < len(candidate_probes)
                else None
            )
            for _, s_idx in probe_slots
        ]
        evaluated_probes = _evaluate_probes(
            baseline,
            probed_candidates,
            primary_probes,
            secondary_snapshots=secondary_probes,
        )

        current_meas = baseline
        accepted_edits: List[SpanEdit] = []
        accepted_spans: Set[Tuple[int, int]] = set()
        moved_by_earlier: Dict[
            str, Tuple[str, ClockReport, MeasuredClock, MeasuredClock]
        ] = {}

        for idx, clk_name in enumerate(selected_clocks):
            entry = report.clocks[idx]
            if clk_name in moved_by_earlier:
                leader, leader_entry, before_clk, after_clk = moved_by_earlier[clk_name]
                p_orig = before_clk.period
                p_final = after_clk.period
                entry.moved_clocks = list(leader_entry.moved_clocks)
                entry.source_lines = list(leader_entry.source_lines)
                entry.status = "tightened"
                entry.original_period = p_orig
                entry.measured_slack = leader_entry.measured_slack
                entry.target_slack = t * p_final
                entry.candidate_period = p_final
                entry.rechecked_slack = leader_entry.rechecked_slack
                entry.slack_sensitivity = leader_entry.slack_sensitivity
                entry.final_period = p_final
                reason = f"tightened together with clock '{leader}'"
                if (
                    entry.slack_sensitivity is not None
                    and entry.slack_sensitivity < FIXED_LIMIT_SENSITIVITY_THRESHOLD
                ):
                    reason = f"{reason}. {FIXED_LIMIT_WARNING}"
                entry.reason = reason
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            if clk_name in fast_missing_metric and fast_results[clk_name] is not None:
                kept_fast = fast_results[clk_name]
                assert kept_fast is not None
                report.clocks[idx] = kept_fast
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            if clk_name not in current_meas.clocks:
                entry.status = "kept"
                entry.final_period = entry.original_period
                entry.reason = (
                    f"clock '{clk_name}' was not found in OpenROAD baseline measurement"
                )
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            cur_clk = current_meas.clocks[clk_name]
            orig_period = cur_clk.period
            entry.original_period = orig_period
            entry.target_slack = t * orig_period

            # Discover source SDC edit and moved clocks for this primary clock.
            candidates, moved_clocks, probe_wf_ratios, source_lines, sel_err = (
                _select_edits_for_clock(
                    target_clock=clk_name,
                    explicit_linked=linked_list if clk_name == clock else (),
                    baseline=baseline,
                    evaluated_probes=evaluated_probes,
                )
            )
            entry.moved_clocks = moved_clocks
            entry.source_lines = source_lines

            if sel_err is not None:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = sel_err
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            missing_reason: Optional[str] = None
            for m in moved_clocks:
                if m in fast_missing_metric:
                    missing_entry = fast_results[m]
                    missing_reason = (
                        missing_entry.reason
                        if missing_entry is not None
                        else f"no setup timing slack metrics found for clock '{m}'"
                    )
                    break
                else:
                    m_slack, _, m_err, m_unconstrained = resolve_clock_setup_slack(
                        m,
                        stage_info.metric_prefix,
                        metrics,
                        report_clocks,
                        all_clock_names,
                        rpt_label=rpt_label,
                    )
                    if not m_unconstrained and (m_err or m_slack is None):
                        missing_reason = (
                            m_err
                            or f"no setup timing slack metrics found for clock '{m}'"
                        )
                        break
            if missing_reason is not None:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = missing_reason
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            cand_span_keys = {
                (c.period_span.start, c.period_span.end) for c in candidates
            }
            if cand_span_keys & accepted_spans:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = (
                    f"source SDC line(s) {', '.join(str(n) for n in source_lines)} "
                    f"were already modified by an earlier clock"
                )
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            moved_slacks = [
                (m, current_meas.clocks[m].period, current_meas.clocks[m].slack)
                for m in moved_clocks
                if current_meas.clocks[m].slack is not None
            ]
            if not moved_slacks:
                entry.status = "kept"
                entry.measured_slack = None
                entry.final_period = orig_period
                entry.reason = (
                    f"clock '{clk_name}' and its moved clocks have no constrained "
                    f"setup timing paths"
                )
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            measured_slack = min(s for _, _, s in moved_slacks)
            entry.measured_slack = measured_slack

            cand_period, cand_err = compute_candidate_period(
                original_period=orig_period,
                clock_slacks=moved_slacks,
                slack_percent=slack_percent,
                min_step_percent=min_step_percent,
                min_period=min_period if clk_name == clock else None,
            )
            if cand_err is not None or cand_period is None:
                entry.status = "kept"
                entry.candidate_period = None
                entry.final_period = orig_period
                entry.reason = cand_err or "could not compute a valid shorter period"
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            this_edits = build_candidate_edits(candidates, orig_period, cand_period)
            edit_shorten_err = _validate_edits_shorten_periods(candidates, this_edits)
            if edit_shorten_err is not None:
                entry.status = "kept"
                entry.candidate_period = None
                entry.final_period = orig_period
                entry.reason = edit_shorten_err
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            entry.candidate_period = cand_period
            entry.target_slack = t * cand_period

            trial_text = apply_span_edits(source_text, [*accepted_edits, *this_edits])
            trial_sdc = os.path.join(sdc_tmp, f"trial_{idx}.sdc")
            with open(trial_sdc, "wb") as tf:
                tf.write(trial_text.encode("utf-8"))

            try:
                trial_meas = measure_runner(
                    odb_path=resolved_odb,
                    sdc_path=trial_sdc,
                    spef_path=resolved_spef,
                    lib_files=list(lib_files),
                    probe_sdcs=(),
                    openroad_exe=exe,
                )
            except (OpenRoadError, OSError, RuntimeError, ValueError) as exc:
                entry.status = "failed"
                entry.final_period = orig_period
                entry.reason = str(exc)
                report.output_sdc = None
                report.applied = False
                _remove_output_leaf(pinned_output_sdc, dir_fd=out_dir_fd)
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                raise OpenRoadError(str(exc)) from exc

            moved_after_slacks = [
                trial_meas.clocks[m].slack
                for m in moved_clocks
                if m in trial_meas.clocks and trial_meas.clocks[m].slack is not None
            ]
            rechecked_slack = min(moved_after_slacks) if moved_after_slacks else None
            entry.rechecked_slack = rechecked_slack
            if rechecked_slack is not None and orig_period > cand_period:
                entry.slack_sensitivity = (measured_slack - rechecked_slack) / (
                    orig_period - cand_period
                )

            clock_check_err = _verify_trial_clocks(
                prev_meas=current_meas,
                trial_meas=trial_meas,
                moved_clocks=moved_clocks,
                expected_scale=cand_period / orig_period,
                probe_wf_ratios=probe_wf_ratios,
            )
            if clock_check_err is not None:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = clock_check_err
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            slack_check_err = _verify_trial_slacks(
                prev_meas=current_meas,
                trial_meas=trial_meas,
                t=t,
            )
            if slack_check_err is not None:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = slack_check_err
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            if rechecked_slack is None:
                entry.status = "kept"
                entry.final_period = orig_period
                entry.reason = (
                    "recheck found no constrained setup timing paths for moved clocks"
                )
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                continue

            # Accepted!
            reason = "shorter period met setup target on recheck"
            if (
                entry.slack_sensitivity is not None
                and entry.slack_sensitivity < FIXED_LIMIT_SENSITIVITY_THRESHOLD
            ):
                reason = f"{reason}. {FIXED_LIMIT_WARNING}"
            entry.status = "tightened"
            entry.final_period = cand_period
            entry.reason = reason

            for m in moved_clocks:
                if m != clk_name and m in selected_clocks and m not in moved_by_earlier:
                    moved_by_earlier[m] = (
                        clk_name,
                        entry,
                        current_meas.clocks[m],
                        trial_meas.clocks[m],
                    )
            current_meas = trial_meas
            accepted_edits.extend(this_edits)
            accepted_spans.update(cand_span_keys)
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)

    any_tightened = any(c.status == "tightened" for c in report.clocks)
    if any_tightened:
        final_text = apply_span_edits(source_text, accepted_edits)
        final_bytes = final_text.encode("utf-8")
        try:
            current_target = os.path.realpath(resolved_source_sdc)
            current_sha = _sha256_file(current_target)
        except OSError:
            report.output_sdc = None
            report.applied = False
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)
            raise
        if current_target != initial_source_target or current_sha != initial_sha256:
            report.output_sdc = None
            report.applied = False
            _save_report_json(report_json, report, dir_fd=rep_dir_fd)
            raise RuntimeError(
                f"source SDC '{resolved_source_sdc}' changed during the run; "
                f"refusing to overwrite"
            )
        wrote_output_sdc = False
        if pinned_output_sdc:
            _atomic_write_bytes(pinned_output_sdc, final_bytes, dir_fd=out_dir_fd)
            wrote_output_sdc = True
        if apply_changes:
            try:
                _atomic_replace_verified_source(
                    resolved_source_sdc,
                    initial_source_target,
                    initial_sha256,
                    final_bytes,
                )
            except (RuntimeError, OSError):
                if wrote_output_sdc and pinned_output_sdc:
                    _remove_output_leaf(pinned_output_sdc, dir_fd=out_dir_fd)
                report.output_sdc = None
                report.applied = False
                _save_report_json(report_json, report, dir_fd=rep_dir_fd)
                raise
            report.applied = True
        if wrote_output_sdc:
            report.output_sdc = pinned_output_sdc
    _save_report_json(report_json, report, dir_fd=rep_dir_fd)
    return report, time_unit


def _fmt_val(val: Optional[float], unit: Optional[str] = None) -> str:
    if val is None:
        return "unavailable"
    return f"{val:g} {unit}" if unit else f"{val:g}"


def format_report(report: TightenReport, time_unit: Optional[str] = None) -> str:
    lines = [
        f"Stage: {report.stage}",
        f"Target slack: {report.slack_percent:g}%",
        f"Minimum step: {report.min_step_percent:g}%",
        f"Source SDC: {report.source_sdc}",
    ]
    if time_unit:
        lines.append(f"Time unit: {time_unit}")
    for entry in report.clocks:
        lines.append("")
        lines.append(f"Clock: {entry.clock}")
        if entry.moved_clocks:
            lines.append(f"Moved clocks: {', '.join(entry.moved_clocks)}")
        if entry.source_lines:
            lines.append(
                f"Source lines: {', '.join(str(n) for n in entry.source_lines)}"
            )
        lines.append(f"Original period: {_fmt_val(entry.original_period, time_unit)}")
        lines.append(
            f"Measured setup slack: {_fmt_val(entry.measured_slack, time_unit)}"
        )
        lines.append(f"Target setup slack: {_fmt_val(entry.target_slack, time_unit)}")
        if entry.candidate_period is not None:
            lines.append(
                f"Candidate period: {_fmt_val(entry.candidate_period, time_unit)}"
            )
        if entry.rechecked_slack is not None:
            lines.append(
                f"Rechecked setup slack: {_fmt_val(entry.rechecked_slack, time_unit)}"
            )
        if entry.slack_sensitivity is not None:
            lines.append(f"Slack sensitivity: {entry.slack_sensitivity:.6g}")
        lines.append(f"Status: {entry.status}")
        lines.append(f"Final period: {_fmt_val(entry.final_period, time_unit)}")
        lines.append(f"Reason: {entry.reason}")
    if report.output_sdc:
        lines.append("")
        lines.append(f"Output SDC: {report.output_sdc}")
    if report.applied:
        lines.append(f"Updated source SDC: {report.source_sdc}")
        lines.append(
            "Warning: other designs or hierarchical blocks may share this SDC file."
        )
    return "\n".join(lines)


class _TightenArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def _parse_float_option(raw: str, name: str) -> float:
    val = parse_finite_float(raw)
    if val is None:
        raise ValueError(f"invalid numeric value for {name}: {raw!r}")
    return val


def _normalize_numeric_option_argv(argv: Sequence[str]) -> List[str]:
    numeric_opts = {"--slack-percent", "--min-step-percent", "--min-period"}
    out: List[str] = []
    i = 0
    n = len(argv)
    while i < n:
        tok = argv[i]
        if tok in numeric_opts and i + 1 < n and not argv[i + 1].startswith("--"):
            out.append(f"{tok}={argv[i + 1]}")
            i += 2
        else:
            out.append(tok)
            i += 1
    return out


def _parse_raw_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = _TightenArgumentParser(
        description=(
            "Tighten clock periods to a setup slack target and optionally "
            "update the source SDC."
        )
    )
    parser.add_argument("--logs", help="Path to stage logs directory (LOG_DIR)")
    parser.add_argument("--reports", help="Path to reports directory (REPORTS_DIR)")
    parser.add_argument("--results", help="Path to results directory (RESULTS_DIR)")
    parser.add_argument(
        "--stage",
        default="finish",
        help=(
            "Completed run stage to read metrics and checkpoint from "
            f"(default: finish; choices: {', '.join(sorted(STAGE_FILES.keys()))})"
        ),
    )
    parser.add_argument(
        "--metrics",
        help="Explicit metrics JSON file (stage JSON or metadata.json)",
    )
    parser.add_argument(
        "--report",
        help="Explicit stage timing report file (e.g. 6_finish.rpt)",
    )
    parser.add_argument(
        "--sdc",
        help="Explicit checkpoint SDC file (e.g. 6_final.sdc)",
    )
    parser.add_argument(
        "--source-sdc",
        help="Source SDC file to probe and edit (default: SDC_FILE env var)",
    )
    parser.add_argument(
        "--odb",
        help="Explicit completed-run ODB checkpoint (e.g. 6_final.odb)",
    )
    parser.add_argument(
        "--spef",
        help="Optional SPEF parasitics file for timing measurement",
    )
    parser.add_argument(
        "--lib",
        action="append",
        default=[],
        help="Liberty file for standalone OpenROAD measurement (repeatable)",
    )
    parser.add_argument(
        "--clock",
        help="One primary clock to tighten (default: all primary clocks)",
    )
    parser.add_argument(
        "--linked-clock",
        action="append",
        default=[],
        help="Clock that must move with --clock (repeatable; requires --clock)",
    )
    parser.add_argument(
        "--slack-percent",
        default=str(DEFAULT_SLACK_PERCENT),
        help="Target setup slack in percent of the new period, in (-100, 100) (default: -5)",
    )
    parser.add_argument(
        "--min-step-percent",
        default=str(DEFAULT_MIN_STEP_PERCENT),
        help="Smallest period reduction in percent to accept, in [0, 100) (default: 1)",
    )
    parser.add_argument(
        "--min-period",
        default=None,
        help="Lower limit for the candidate period (requires --clock)",
    )
    parser.add_argument(
        "--output-sdc",
        help="Path to write edited source SDC copy when tightening succeeds",
    )
    parser.add_argument(
        "--report-json",
        help="Path to write structured schema-2 JSON report",
    )
    parser.add_argument(
        "--apply",
        dest="apply",
        action="store_true",
        default=False,
        help="Replace --source-sdc atomically when one or more clocks tighten",
    )
    parser.add_argument(
        "--no-apply",
        dest="apply",
        action="store_false",
        help="Do not modify --source-sdc (default)",
    )
    parser.add_argument(
        "--openroad-exe",
        help="OpenROAD command line (default: OPENROAD_EXE env or 'openroad')",
    )
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    return parser.parse_args(_normalize_numeric_option_argv(raw_argv))


def _clear_outputs_for_args(args: argparse.Namespace) -> None:
    (
        resolved_metrics,
        resolved_rpt,
        resolved_odb,
        resolved_sdc,
        _,
        resolved_source_sdc,
        resolved_output_sdc,
        candidate_spef,
    ) = _resolve_inputs(
        logs_dir=args.logs,
        reports_dir=args.reports,
        results_dir=args.results,
        stage=args.stage,
        metrics_path=args.metrics,
        report_path=args.report,
        sdc_path=args.sdc,
        odb_path=args.odb,
        spef_path=args.spef,
        source_sdc=args.source_sdc,
        output_sdc=args.output_sdc,
    )
    extra_protected: List[Optional[str]] = []
    if args.stage not in STAGE_FILES:
        for sf in STAGE_FILES.values():
            if args.logs:
                extra_protected.append(os.path.join(args.logs, sf.json_name))
            if args.reports:
                extra_protected.append(os.path.join(args.reports, sf.rpt_name))
            if args.results:
                extra_protected.append(os.path.join(args.results, sf.odb_name))
                extra_protected.append(os.path.join(args.results, sf.sdc_name))
                if sf.spef_name:
                    extra_protected.append(os.path.join(args.results, sf.spef_name))
    _, dir_fds = _clear_outputs(
        (resolved_output_sdc, args.report_json),
        (
            resolved_odb,
            resolved_sdc,
            resolved_source_sdc,
            args.spef,
            candidate_spef,
            resolved_metrics,
            resolved_rpt,
            *args.lib,
            *extra_protected,
        ),
    )
    for fd in dir_fds:
        if fd is not None:
            os.close(fd)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    args = _parse_raw_args(argv)
    args.slack_percent = _parse_float_option(args.slack_percent, "--slack-percent")
    args.min_step_percent = _parse_float_option(
        args.min_step_percent, "--min-step-percent"
    )
    if args.min_period is not None:
        args.min_period = _parse_float_option(args.min_period, "--min-period")
    return args


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = _parse_raw_args(argv)
        _clear_outputs_for_args(args)
        args.slack_percent = _parse_float_option(args.slack_percent, "--slack-percent")
        args.min_step_percent = _parse_float_option(
            args.min_step_percent, "--min-step-percent"
        )
        if args.min_period is not None:
            args.min_period = _parse_float_option(args.min_period, "--min-period")
        report, time_unit = run_workflow(
            logs_dir=args.logs,
            reports_dir=args.reports,
            results_dir=args.results,
            stage=args.stage,
            metrics_path=args.metrics,
            report_path=args.report,
            sdc_path=args.sdc,
            odb_path=args.odb,
            spef_path=args.spef,
            source_sdc=args.source_sdc,
            lib_files=args.lib,
            clock=args.clock,
            linked_clocks=args.linked_clock,
            slack_percent=args.slack_percent,
            min_step_percent=args.min_step_percent,
            min_period=args.min_period,
            output_sdc=args.output_sdc,
            report_json=args.report_json,
            apply_changes=args.apply,
            openroad_exe=args.openroad_exe,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(format_report(report, time_unit=time_unit))
    return 0


if __name__ == "__main__":
    sys.exit(main())
