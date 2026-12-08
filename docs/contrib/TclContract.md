# Tcl Contract

The stage scripts in `flow/scripts/*.tcl` are short, and they are read more
than they are written: a user who wants to know what a stage does, or which
knob to turn, reads its script. ORFS keeps them consistent with each other so
that knowing one script is most of the way to knowing the next. Over time a
set of idioms has grown up for doing that, and most of them were never
written down.

This page writes them down as rules a change to `flow/scripts/*.tcl` is
written and reviewed against. It is written for AI authoring and automated
review: an agent that changes a stage script, or reviews such a change,
checks it against every rule here, and against the rules for steps and
variables in the [Makefile Contract](./MakefileContract.md), which apply to
the stage scripts too and are not repeated here. A contributor whose agent
follows both pages writes code that reads like the code around it, and gets
through review without a maintainer having to restate them.

The rules are hard stops: a change that breaks one is wrong, whatever else it
fixes. Each rule says what breaks when it is broken. Any place where the
existing code disagrees with a rule is technical debt, whether an expedient
solution or older code written before the rule: debt to fix, not a precedent
to follow.

## Idiom

- **Strings compare with `eq` and `ne`; `==` is for numbers.** `==` tries a
  numeric comparison first, so `"1e3" == "1000"` and `"0x10" == "16"` are
  true. A list a command returns is tested with `[llength $x]`; a
  variable from the environment is a string, tested with `ne ""`.
  *Breaks:* a name or type that looks like a number compares equal to another.
- **A script never writes its own version of an idiom `util.tcl` already
  has.** An optional flag is added with `append_env_var`, a command that does
  real work runs through `log_cmd`, a result is written with `orfs_write_db`,
  which writes the `.odb` and its `.sdc`. An idiom a change needs in two places becomes a proc
  in `util.tcl`.
  *Breaks:* each copy grows its own small bug, and nobody can grep for the
  places that do the same thing.
- **A command's arguments are never hidden from the log.** They are built in
  a list and run through `log_cmd`, so the log shows the full command line.
  A `<STEP>_ARGS` variable either replaces the arguments the flow would pass
  (`CTS_ARGS`, `RTLMP_ARGS`, `DETAILED_ROUTE_ARGS`) or is appended to them
  (`GLOBAL_PLACEMENT_ARGS`, `PLACE_PINS_ARGS`, `BUFFER_PORTS_ARGS`,
  `CLUSTER_FLOPS_ARGS`, `DETAIL_PLACEMENT_ARGS`); either way a user can copy
  the line from the log into `config.mk` and edit it. Which of the two a
  step does is part of its interface, and a change never switches it.
  *Breaks:* a user cannot see what a step ran with, or reproduce it; a
  `config.mk` written for one behavior silently does something else.
- **An optional argument list defaults to `""` and is spliced with
  `{*}$::env(X)`; no guard is needed.** An empty list splices to nothing.
  A list that replaces the flow's own arguments is tested with
  `$::env(X) ne ""`.
  *Breaks:* the guard is a code path no CI run exercises, and a misspelled
  or erased variable silently passes nothing.
- **A proc never takes its input from a global or the caller's scope.** It
  takes it as an argument and returns its result. State that must last
  across steps is in the `.odb`.
  *Breaks:* a reader cannot tell what a proc depends on, and the result
  changes with the order scripts are `source`d in.
- **An optional list defaults to `""` and is iterated or spliced without a
  test.** `foreach` over an empty list does nothing, and `{*}` splices
  nothing. A list whose emptiness selects a step, or that a flag precedes,
  is tested with `$::env(X) ne ""`.
  *Breaks:* the guard is a code path no CI run exercises, and a misspelled
  or erased variable silently means none.
- **A script never repeats an OpenROAD default.** It passes an option only
  when ORFS wants a value other than the tool's.
  *Breaks:* a change to the default in OpenROAD has no effect in ORFS, and
  the two drift apart.
- **An optional value the tool chooses when it is absent defaults to `""`
  and is tested with `$::env(X) ne ""` where it decides whether an option
  is passed.** `append_env_var ... 1` passes nothing for `""`.
  *Breaks:* the guard is a code path no CI run exercises, and a misspelled
  or erased variable silently lets the tool choose.
- **A script never trades an explicit variable for a clever one.** A flag
  that means one thing (`has_clock`) stays a flag; an empty string or a
  sentinel value never stands in for it.
  *Breaks:* the reader has to work out what the special value means.
- **A boolean is tested as a boolean: `if { $::env(FLAG) }`.**
  `env_var_exists_and_non_empty` on a boolean is always true for its default
  `0`.
  *Breaks:* the flag is on whatever the user sets it to.
- **Tcl is never written with tabs, quotes or braces it does not need, or
  `[...]` around an `expr` condition.** `lappend` takes several values at
  once. `tclint` and `tclfmt` (`tclint.toml`) check the rest in CI.
  *Breaks:* the CI lint, and a reader who stops to work out why the extra
  syntax is there.
- **Every `expr` is braced.** `expr { $a / $b }`, never `expr $a / $b`.
  Unbraced, `expr` is slower and substitutes twice: a value that looks
  like an expression is evaluated, a squirrel for the reader. `tclint`
  enforces it (`unbraced-expr`) once the last unbraced `expr` in the
  designs' `.sdc` files is fixed and the rule is no longer in the
  `ignore` list of `tclint.toml`.
  *Breaks:* speed, and a value is read as code.

## Failure

- **A script never guards a read the flow guarantees.** A variable with a
  default in `flow/scripts/variables.yaml` is set in the stages the
  [Makefile Contract](./MakefileContract.md#variables) rule "A variable that
  has a default is never read through an existence check" names, and is read
  there as `$::env(X)`; an input file the step declares is always there: no
  `file exists` before reading it, no `env_var_exists_and_non_empty` or
  `env_var_or_empty` fallback for it. The read fails, loudly, at the line
  that does it.
  *Breaks:* the guard is a code path no CI run exercises, it lets an empty
  value silently take the other branch, and a missing variable or file shows
  up later, somewhere else, as a wrong result.
- **A flag has a default in `variables.yaml` for every stage that reads it,
  and is read as `$::env(FLAG)`.** No `env_var_equals FLAG 1`: the stage is
  in the flag's `stages:` list, or `erase_non_stage_variables` unsets it.
  *Breaks:* the guard turns a missing, misspelled or erased flag into
  silently off.
- **A failing step never writes the file a successful step writes.** It
  calls `error`, and `flow/scripts/run_step.tcl` writes
  `<step>-failed.odb` and `.sdc` (`WRITE_ON_FAILURE`).
  *Breaks:* make, and any flow built on it, takes the file as proof that the
  step succeeded.
- **An optional file defaults to `""` and is tested with `ne ""` only where
  its absence skips a step; a list of files is spliced without a test.**
  `foreach` over an empty list does nothing.
  *Breaks:* the guard is a code path no CI run exercises, and a misspelled
  or erased variable silently skips the step.
- **A script never adds error numbers or checks that belong in OpenROAD.**
  Message IDs are OpenROAD's: each tool owns its range, and OpenROAD checks
  that every ID is unique (`docs/contrib/Logger.md`). Nothing checks ORFS's,
  and its errors come from many tools besides OpenROAD (yosys, the memory
  generators, Python, Tcl, make), so ORFS reports with `error` and a message
  that says what failed. The numbered messages already in the scripts
  (`FLW`, and `GPL 200` in `global_place.tcl`) are not a precedent; they
  stay until a change of their own removes them, and `genMetrics.py` reads
  one. A check on what a tool did belongs in the tool.
  *Breaks:* numbers that collide, unnoticed: `FLW 25` already names two
  different messages, and `GPL 200` sits in GPL's own range; and a check
  that only one flow runs.
- **A variable that lists stages names every stage that reads it.**
  `erase_non_stage_variables` unsets it in the stages its `stages:` list
  leaves out, unless `KEEP_VARS=1`.
  *Breaks:* the setting is silently dropped in that stage, and the staged
  flow and `KEEP_VARS=1` disagree.

## Interface

- **A result file's name and format never change as a side effect.** The
  names under `RESULTS_DIR` and the format of what is written there are part
  of ORFS's interface to users and other flows; a change to one is its own
  pull request, called out as breaking.
  *Breaks:* every flow and script that reads the old name.
- **`open.tcl` never writes a file.** Opening a stage, in the GUI or on the
  console, only reads. A variable such as `GUI_TIMING` means the same thing
  in both.
  *Breaks:* looking at a result changes the tree it is in.
- **A refactor or cleanup never changes behavior.** A change in what a step
  does is its own pull request, with its own QoR check.
  *Breaks:* a regression hides inside a change described as a no-op, and the
  review looks for it in the wrong place.

## Review suggestions to decline

Automated reviewers make some suggestions on these scripts again and again
that break the rules above. An agent writing a change does not take them, and
an agent reviewing one does not make them.

- **"Crashes if the variable is undefined; use `env_var_exists_and_non_empty`
  or `env_var_or_empty`."** Not when the variable has a
  default in `variables.yaml` and is read in a stage where it is set (see
  "A script never guards a read the flow guarantees" above): it is set
  there, and a crash is what the flow wants when it is not.
- **"Check that the file exists before reading it."** The read already fails,
  with the tool's own message.
- **"Keep the stack trace with `error $msg $::errorInfo`."** OpenSTA's command
  layer loses the Tcl stack trace anyway.
- **"Write the file under `RESULTS_DIR`."** Read the callee first:
  `write_lec_verilog` in `flow/scripts/formal_check.tcl` adds `RESULTS_DIR`
  itself, and the suggestion doubles it.
- **"Make this robust for a case the flow does not have,"** such as a second
  `read_timing` in one GUI session, or a variable for one design's special
  case. Each adds code no CI run exercises, or changes behavior.
- **"Rewrite this yosys `select` expression."** Run it before taking it;
  reviewers and tests have disagreed with such suggestions.

Suggestions worth taking are real defects: a loop that is quadratic on large
nets, parsing that breaks on input the flow produces, a command that does
real work outside `log_cmd`.
