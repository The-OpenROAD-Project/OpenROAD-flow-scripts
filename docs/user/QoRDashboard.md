# Using the OpenROAD dashboard to track and analyze quality of results

The [QoR dashboard](https://dashboard.precisioninno.com) stores the QoR metrics that CI runs of the flow upload.
You can view the results of public platforms without an account.
Results of private platforms need a login.

## Trends

The [Trends](https://dashboard.precisioninno.com/trends) page charts metrics over time.
Select a pipeline, which is the Jenkins job that ran the flow.
Then select the time span, platforms, designs, and metrics.
Use this page to find when a metric changed.

## Compare

The [Compare](https://dashboard.precisioninno.com/compare) page shows the metric differences between two builds.
Select the build to analyze under **Target Build** and its baseline under **Compare Against**.
The baseline can be the default baseline of the build, the previous build on the same branch, the latest `master` build, or another build.
The page counts the improvements, regressions, and failed rules, and lists the metrics of each design.

## QoR check in CI

For branch and pull request builds, CI uses the dashboard to decide if a design passes the QoR check.
When the dashboard compared the design, the check log links to the baseline build.
See [Jenkins](Jenkins.md) to find that log, and [Metrics](../contrib/Metrics.md) to learn how the baseline is selected and to run the check on your machine.
