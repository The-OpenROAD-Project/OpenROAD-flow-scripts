# Jenkins continuous integration

The Jenkins server is at <https://jenkins.openroad.tools/>.
You can read the public jobs without an account.
The [CI Guide](../contrib/CI.md) lists the jobs and explains how to handle a failing check.

## Find a build

- **From a pull request:** open the `CI-Public/pr-head` or `CI-Public/pr-merge` check on GitHub.
  `pr-head` tests the tip of your branch.
  `pr-merge` tests your branch merged into its target branch.
- **From Jenkins:** open [`OpenROAD-flow-scripts-Public`](https://jenkins.openroad.tools/job/OpenROAD-flow-scripts-Public/), select a branch or pull request, and then select a build number.

## Read a build

The build page links to these items.
A build that fails early can have no **Report** or **Build Artifacts**, so read its **Console Output**.

| Item | Content |
| --- | --- |
| **Pipeline Overview** | The result and the log of each stage. |
| **Console Output** | The full log of the build. |
| **Report** | An image gallery of the finished layouts. |
| **Build Artifacts** | The files that the build saved. |

The artifacts can include these files:

| Path | Content |
| --- | --- |
| `flow/reports/report-summary.log` | The number of passing and failing designs, and what needs attention. |
| `logs/<platform>/<design>/<variant>/` | The log and metrics of each flow step. |
| `reports/<platform>/<design>/<variant>/metadata.json` | The metrics of the run. |
| `reports/<platform>/<design>/<variant>/metadata-check.log` | The QoR verdict, with a link to the baseline build on the [QoR dashboard](QoRDashboard.md) if the design was compared. |

When a design fails, the build can also save a `final_report_<design>_<platform>_<variant>_<date>.tar.gz` archive.
See [Reproduce and Debug a Run](ReportIssue.md) to replay it on your machine.
The `run-me-*.sh` script in this archive runs `final_report.tcl`.
If the flow stopped in an earlier OpenROAD step, first change `final_report.tcl` in that script to the Tcl script of the failed step, for example `floorplan.tcl`.
