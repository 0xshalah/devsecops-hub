import hudson.plugins.git.BranchSpec
import hudson.plugins.git.GitSCM
import hudson.plugins.git.UserRemoteConfig
import jenkins.model.Jenkins
import org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob

def jenkins = Jenkins.get()
def jobName = 'devsecops-hub-ci'

if (jenkins.getItem(jobName) != null) {
    println "[seed-job] Pipeline '${jobName}' already exists; skipping creation."
    return
}

def repoUrl = System.getenv('JENKINS_SEED_REPO_URL') ?: 'file:///workspace'
def branchSpec = System.getenv('JENKINS_SEED_BRANCH') ?: '*/main'

def job = jenkins.createProject(WorkflowJob, jobName)
job.setDescription('Automated DevSecOps Hub CI/CD Security Gate Pipeline (auto-seeded from repository Jenkinsfile).')

def scm = new GitSCM(
    [new UserRemoteConfig(repoUrl, null, null, null)],
    [new BranchSpec(branchSpec)],
    null,
    null,
    []
)

def definition = new CpsScmFlowDefinition(scm, 'Jenkinsfile')
definition.setLightweight(false)
job.setDefinition(definition)
job.save()

println "[seed-job] Created pipeline '${jobName}' pointing to ${repoUrl} (${branchSpec}) -> Jenkinsfile."
