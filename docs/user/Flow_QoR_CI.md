# OpenROAD QoR and CI Metrics

CI uploads the available Quality of Results (QoR) metrics of each flow run, such as timing, area, and power, to a public dashboard.
For branches and pull requests, CI also compares a design with a baseline build when the metrics and a baseline are available.
Nightly runs upload their metrics without this comparison.

- [QoR dashboard](QoRDashboard.md): view metric trends and compare two builds.
- [Jenkins](Jenkins.md): find the build of a branch or pull request, and read its logs, reports, and metrics.
- [Metrics](../contrib/Metrics.md): run the same kind of QoR check on your machine with `make metadata`.
- [CI Guide](../contrib/CI.md): see which Jenkins jobs exist and what to do when a check fails.
