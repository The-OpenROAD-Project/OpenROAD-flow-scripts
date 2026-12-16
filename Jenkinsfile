@Library('utils@main') _

// The coordinator follows the stages. When the controller sends this job to
// pods (jenkins-ci's utilDefaultK8s: JENKINS_K8S_JOBS or
// JENKINS_AGENTS_K8S_ONLY), it runs in a small coordinator pod; otherwise on a
// VM agent, as before. One decision, passed on, so the two never disagree.
// infra-stats.txt keeps totals by agent kind, not one line per request: the
// coordinator's wait adds to wait.pod.* or wait.node.*, together with the
// stages' waits. Only the console log shows the coordinator's own wait.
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
