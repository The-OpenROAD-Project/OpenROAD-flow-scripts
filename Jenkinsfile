@Library('utils') _

// Evaluate utilDefaultK8s() once so coordinator and stages share the same agent mode
// (pods when JENKINS_K8S_JOBS or JENKINS_AGENTS_K8S_ONLY selects them, else VM).
// infra-stats.txt adds the coordinator's wait to the stages' waits in
// wait.pod.* or wait.node.*; only the console log shows it separately.
boolean k8s = utilDefaultK8s()
if (k8s) {
    k8sPodTemplate(coordinator: true, cloud: utilPickCloud()) {
        pipelineORFS(k8s: true, maxTimeout: 180)
    }
} else {
    utilGetNode() {
        pipelineORFS(k8s: false, maxTimeout: 180)
    }
}
