# CI Guide

This document describes the pipelines available to developers and code
maintainers in the [Jenkins server](https://jenkins.openroad.tools/).
Pipelines with the suffix `*-Private` are only available to code maintainers
and The OpenROAD Project members because they can contain confidential
information.
To access Private pipelines, you need authorization for confidential data and
a login on the Jenkins website.

Available features (navigation instructions are available
[here](https://docs.google.com/presentation/d/1kWHLjUBFcd0stnDaPNi_pt9WFrrsR7tQ95BGhT1yOvw/edit?usp=sharing)):

-   Find your build through the Jenkins website or from GitHub.
-   See test status: Pass/Fail.
-   Read log files for each test.
-   Download build artifacts to reproduce failures.
-   Open HTML reports about code coverage and metrics.

## OpenROAD Flow

<!--
If you change these jobs or branch rules, check the internal public-ci section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/ci/README.md#public-ci
-->

Open the job, then select your branch or pull request and its build number.
A GitHub check also links to its Jenkins build.

| Job | What it builds |
| --- | --- |
| `OpenROAD-flow-scripts-Public` | Public ORFS branches and pull requests, including fork pull requests. It skips `secure*`, `update-*`, and `dependabot*` branches. |
| `OpenROAD-flow-scripts-Private` | Private ORFS branches that are not in a pull request. It skips `master`, `staging`, and `openroad`. |
| `OpenROAD-flow-scripts-Nightly-Public` | The full public-platform test set on `master`, about every six hours. |

`OpenROAD-flow-scripts-All-Tests-Private` is archived and disabled.
The old `public_tests_all`, `public_tests_all-pr`, and `public_tests_small` job names are no longer the navigation path.
In addition to flow stages, ORFS Jenkins builds run a blocking `Source checks` branch (`black`, `tclfmt`, `tclint`, `variables.yaml`, and `FlowVariables.md`) and the `utils` (`flow/test/*.py`) suite on public Jenkins.
For public-platform checks on a private pull request, add the exact label `Ready To Sync Public`.
The synchronization workflow opens or updates its public pull request, which Public Jenkins builds.
Private-platform builds run on the separate secure CI.

## Failing tests

<!--
If you change this section, check the internal diagnose-a-failure section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/ci/README.md#diagnose-a-failure
-->

A red check is not always caused by your change.
Find out what failed before you change code.

1.  Compare with `master`.
    Open the latest `master` build or the latest nightly build of the same
    design in Jenkins.
    Compare the same platform and variant as well as the design.
    The same failure suggests a shared problem, but does not prove that your change is correct.
2.  Decide which kind of failure it is.
    -   **Metric failure:** the flow runs to the end, but the QoR check
        fails.
        In Jenkins, open `Check <platform>/<design> metrics against dashboard rules`.
        It lists the failing metric names, current and baseline values, limits, and the baseline build URL.
        Follow that URL to compare the same design, platform, and variant.
        The artifact `reports/<platform>/<design>/<variant>/metadata-check.log` records the dashboard verdict.
        Jenkins archives it before enforcing the verdict, so the report and email retain failing metrics and baseline links.
        The flow runs `finish metadata-generate`.
        Jenkins does not run the separate ORFS `metadata-check` target.
        Use the dashboard step or its archived log to explain a red QoR check.
        An inconclusive or unreachable-dashboard result does not fail that step.
        See [Metrics](Metrics.md) to run and read the separate local check with `make metadata`.
        If the change in the metrics is expected, say so in the pull
        request.
    -   **Crash or tool error:** the flow does not reach the end.
        Examples are a segmentation fault, a Tcl error, or a failing unit
        test.
        Read the log of the failed step in `logs/<platform>/<design>/<variant>`.
        To reproduce the failure, pack the step with `make <script>_issue`
        and replay it.
        See [Reproduce and Debug a Run](../user/ReportIssue.md).

## Merge order for a change in both repositories

<!--
If you change this section, check the internal changes-in-both-repositories section and update it if needed:
https://github.com/The-OpenROAD-Project-private/internal-documentation/blob/master/ci/README.md#changes-in-both-repositories
-->

OpenROAD-flow-scripts uses OpenROAD as the submodule `tools/OpenROAD`.
When a change needs a pull request in both repositories, merge them in
this order:

1.  Open the pull request in OpenROAD and wait for its checks.
2.  Open the pull request in OpenROAD-flow-scripts that points
    `tools/OpenROAD` to the commit of the OpenROAD pull request, so the
    flow tests run with your OpenROAD change.
3.  Merge the OpenROAD pull request first.
4.  Merge the OpenROAD-flow-scripts pull request.

Merge the OpenROAD pull request first.
If the order is reversed, `master` of OpenROAD-flow-scripts points to a
commit that is not on `master` of OpenROAD, and the nightly build can fail.
An accepted QoR change needs no file update in this repository.
See [Metrics](Metrics.md).
