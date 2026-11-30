// DevSecOps Hub: Jenkins pipeline (Windows controller or Linux agent).
// Mirrors .github/workflows/ci.yml so a self-hosted Jenkins can run the same fail-closed gates
// when GitHub Actions is unavailable.
//
// Agent requirements: Python 3.12, bun, git. No Docker required.

pipeline {
  agent any

  options {
    timestamps()
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '10'))
    timeout(time: 25, unit: 'MINUTES')
  }

  parameters {
    string(name: 'PYTHON', defaultValue: 'python', description: 'Python 3.12 interpreter')
    string(name: 'DEVSECOPS_HUB_URL', defaultValue: '', description: 'Optional control-plane URL; when set, the SARIF gate is pushed there')
    string(name: 'DEVSECOPS_INGEST_KEY', defaultValue: '', description: 'Optional scoped ingest token')
    string(name: 'SARIF_FILE', defaultValue: 'docs/evidence/local/semgrep.sarif', description: 'SARIF report pushed when the hub URL is set')
    string(name: 'SERVICE_NAME', defaultValue: 'devsecops-hub', description: 'Service name resolved by the backend (not a UUID)')
    string(name: 'PATH_EXTRA', defaultValue: 'C:/Users/Administrator/AppData/Roaming/npm;C:/Users/Administrator/AppData/Local/Programs/Python/Python312;C:/Program Files/nodejs', description: 'Extra directories prepended to PATH (Windows agents only)')
  }

  environment {
    PATH = "${params.PATH_EXTRA};${env.PATH}"
    PYTHONDONTWRITEBYTECODE = '1'
    NEXT_TELEMETRY_DISABLED = '1'
    NEXT_PUBLIC_INSFORGE_URL = 'https://u5svqww4.ap-southeast.insforge.app'
    NEXT_PUBLIC_INSFORGE_ANON_KEY = 'ci-placeholder-anon-key'
    NEXT_PUBLIC_APP_URL = 'http://localhost:3000'
    BACKEND_INTERNAL_URL = 'http://localhost:8000'
  }

  stages {
    stage('Checkout') {
      steps {
        script {
          runCmd('git rev-parse --short HEAD')
          runCmd('git log -1 --pretty=format:%h %s')
        }
      }
    }

    stage('Backend: install') {
      steps {
        dir('backend') {
          script {
            if (isUnix()) {
              sh 'test -x ../.venv/bin/python || python3 -m venv ../.venv'
              sh '../.venv/bin/python -m pip install -q --upgrade pip'
              sh '../.venv/bin/python -m pip install -q -r requirements.txt pytest pytest-asyncio aiosqlite'
            } else {
              bat 'if not exist ..\\.venv\\Scripts\\python.exe ( python -m venv ..\\.venv )'
              bat '..\\.venv\\Scripts\\python.exe -m pip install -q --upgrade pip'
              bat '..\\.venv\\Scripts\\python.exe -m pip install -q -r requirements.txt pytest pytest-asyncio aiosqlite'
            }
          }
        }
      }
    }

    stage('Backend: ASVS + unit tests') {
      steps {
        dir('backend') {
          script {
            if (isUnix()) {
              sh '../.venv/bin/python -m pytest -q --junitxml=build-reports/pytest.xml'
            } else {
              bat '..\\.venv\\Scripts\\python.exe -m pytest -q --junitxml=build-reports/pytest.xml'
            }
          }
        }
      }
      post {
        always {
          junit allowEmptyResults: true, testResults: 'backend/build-reports/pytest.xml'
        }
      }
    }

    stage('Frontend: install') {
      steps {
        dir('frontend') {
          script { runCmd('bun install --frozen-lockfile') }
        }
      }
    }

    stage('Frontend: typecheck + lint') {
      steps {
        dir('frontend') {
          script {
            runCmd('bun run typecheck')
            runCmd('bun run lint')
          }
        }
      }
    }

    stage('Frontend: production build') {
      steps {
        dir('frontend') {
          script { runCmd('bun run build') }
        }
      }
    }

    stage('i18n audit') {
      steps {
        dir('frontend') {
          script { runCmd('node scripts/i18n-audit.mjs') }
        }
      }
    }

    stage('SARIF gate push (optional)') {
      when {
        expression { params.DEVSECOPS_HUB_URL?.trim() && params.DEVSECOPS_INGEST_KEY?.trim() }
      }
      steps {
        script {
          runCmd("bash scripts/ci/ingest-sarif.sh \"${params.SARIF_FILE}\" --hub \"${params.DEVSECOPS_HUB_URL}\" --token \"${params.DEVSECOPS_INGEST_KEY}\" --service \"${params.SERVICE_NAME}\" --scanner sarif")
        }
      }
    }
  }

  post {
    success {
      echo "DevSecOps Hub gates passed for ${env.GIT_COMMIT ?: 'workspace'}"
    }
    failure {
      echo 'Gates failed: see the archived log and junit report.'
    }
    always {
      archiveArtifacts artifacts: 'backend/build-reports/**', allowEmptyArchive: true
    }
  }
}

def runCmd(String cmd) {
  if (isUnix()) {
    return sh(script: cmd, returnStatus: false)
  }
  return bat(script: cmd, returnStatus: false)
}
