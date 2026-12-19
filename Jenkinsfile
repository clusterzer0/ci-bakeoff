// The Jenkins arm. Every stage is `ci/stage.sh <stage>`; this file only orchestrates. Runs on the controller's own executors in the
// trial (a real setup would use agents). Parameter `cold` clears this arm's caches first.
pipeline {
  agent any
  options {
    timestamps()
    disableConcurrentBuilds()
    timeout(time: 30, unit: 'MINUTES')
  }
  parameters {
    booleanParam(name: 'cold', defaultValue: false, description: "clear this arm's caches first (cold run)")
  }
  environment { ARM = 'jenkins' }
  stages {
    stage('reset-cold') {
      when { expression { params.cold } }
      steps { sh 'bash ci/stage.sh reset-cold' }
    }
    stage('lint')           { steps { sh 'bash ci/stage.sh lint' } }
    stage('test')           { steps { sh 'bash ci/stage.sh test' } }
    stage('build')          { steps { sh 'bash ci/stage.sh build' } }
    stage('deploy-staging') { steps { sh 'bash ci/stage.sh deploy-staging' } }
    stage('smoke-staging')  { steps { sh 'bash ci/stage.sh smoke-staging' } }
    stage('deploy-prod')    { steps { sh 'bash ci/stage.sh deploy-prod' } }
    stage('smoke-prod')     { steps { sh 'bash ci/stage.sh smoke-prod' } }
  }
  post {
    failure { sh 'bash ci/stage.sh rollback || true' }
  }
}
