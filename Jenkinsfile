// DevSecOps Hub: Jenkins pipeline (Windows controller or Linux agent).
// Mirrors .github/workflows/ci.yml and adds Docker SAST (Semgrep), image build, and Trivy scan/SBOM.
//
// Agent requirements: Python 3.12, bun, git, docker.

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
    string(name: 'SMOKE_TARGET_URL', defaultValue: '', description: 'Optional staging/release backend URL to run fail-closed smoke checks against')
    string(name: 'PATH_EXTRA', defaultValue: '', description: 'Optional extra directories prepended to PATH on Windows agents')
    string(name: 'DOCKER_HOST_WIN', defaultValue: '', description: 'Optional DOCKER_HOST override on Windows agents')
    string(name: 'NEXT_PUBLIC_INSFORGE_URL', defaultValue: '', description: 'Optional InsForge project URL (empty by default for self-hosted builds)')
    string(name: 'NEXT_PUBLIC_INSFORGE_ANON_KEY', defaultValue: '', description: 'Optional InsForge anon key (empty by default)')
    string(name: 'NEXT_PUBLIC_APP_URL', defaultValue: 'http://localhost:3000', description: 'Public dashboard URL for Next.js build')
    string(name: 'BACKEND_INTERNAL_URL', defaultValue: 'http://localhost:8000', description: 'Internal backend URL for Next.js BFF')
  }

  environment {
    PYTHONDONTWRITEBYTECODE = '1'
    NEXT_TELEMETRY_DISABLED = '1'
    NEXT_PUBLIC_INSFORGE_URL = "${params.NEXT_PUBLIC_INSFORGE_URL ?: ''}"
    NEXT_PUBLIC_INSFORGE_ANON_KEY = "${params.NEXT_PUBLIC_INSFORGE_ANON_KEY ?: ''}"
    NEXT_PUBLIC_APP_URL = "${params.NEXT_PUBLIC_APP_URL ?: 'http://localhost:3000'}"
    BACKEND_INTERNAL_URL = "${params.BACKEND_INTERNAL_URL ?: 'http://localhost:8000'}"
  }

  stages {
    stage('Checkout') {
      steps {
        script {
          if (!isUnix()) {
            if (params.PATH_EXTRA?.trim()) {
              env.PATH = "${params.PATH_EXTRA.trim()};${env.PATH}"
            }
            if (!env.DOCKER_HOST && params.DOCKER_HOST_WIN?.trim()) {
              env.DOCKER_HOST = params.DOCKER_HOST_WIN.trim()
            }
          }
          env.GIT_SHA = (isUnix() ? sh(script: 'git rev-parse --short HEAD', returnStdout: true) : bat(script: '@git rev-parse --short HEAD', returnStdout: true)).trim()
          echo "Resolved GIT_SHA=${env.GIT_SHA}"
          runCmd('git log -1 --oneline')
        }
      }
    }

    stage('Docker: info') {
      steps {
        script {
          runCmd('docker info --format "ServerVersion={{.ServerVersion}} OSType={{.OSType}}"')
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

    stage('Docs audit') {
      steps {
        dir('frontend') {
          script { runCmd('node scripts/docs-audit.mjs') }
        }
      }
    }

    stage('Hardcode audit') {
      steps {
        script { runCmd('node scripts/audit-hardcodes.mjs') }
      }
    }

    stage('README audit') {
      steps {
        script { runCmd('node scripts/readme-audit.mjs') }
      }
    }

    stage('Secret scan') {
      steps {
        script { runCmd('node scripts/secret_scan.mjs') }
      }
    }

    stage('SAST: Semgrep') {
      steps {
        script {
          def ws = env.WORKSPACE.replace('\\', '/')
          if (isUnix()) {
            sh 'mkdir -p backend/build-reports'
          } else {
            bat 'if not exist backend\\build-reports mkdir backend\\build-reports'
          }
          def jVol = resolveJenkinsHomeVolume()
          if (jVol) {
            runCmd("docker run --rm -v \"${jVol}:/var/jenkins_home\" -w \"${ws}\" semgrep/semgrep:latest semgrep --version")
            runCmd("docker run --rm -v \"${jVol}:/var/jenkins_home\" -w \"${ws}\" semgrep/semgrep:latest semgrep scan --config auto --sarif --output \"${ws}/backend/build-reports/semgrep.sarif\" --error backend")
          } else {
            runCmd("docker run --rm -v \"${ws}:/src\" -w /src semgrep/semgrep:latest semgrep --version")
            runCmd("docker run --rm -v \"${ws}:/src\" -w /src semgrep/semgrep:latest semgrep scan --config auto --sarif --output /src/backend/build-reports/semgrep.sarif --error backend")
          }
        }
      }
    }

    stage('Container: build backend') {
      steps {
        script {
          if (isUnix()) {
            runCmd("docker build --load -t devsecops-hub-backend:${env.GIT_SHA} backend")
          } else {
            runCmd("docker build -t devsecops-hub-backend:${env.GIT_SHA} backend")
          }
          runCmd("docker image inspect devsecops-hub-backend:${env.GIT_SHA} --format '{{.Id}}'")
        }
      }
    }

    stage('Container: Trivy scan & SBOM') {
      steps {
        script {
          def ws = env.WORKSPACE.replace('\\', '/')
          def jVol = resolveJenkinsHomeVolume()
          try {
            runCmd("docker save -o backend/build-reports/backend-image.tar devsecops-hub-backend:${env.GIT_SHA}")
            if (jVol) {
              def rep = "${ws}/backend/build-reports"
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${jVol}:/var/jenkins_home\" aquasec/trivy:0.58.1 image --input \"${rep}/backend-image.tar\" --scanners vuln,secret --format sarif --output \"${rep}/trivy.sarif\" --exit-code 0")
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${jVol}:/var/jenkins_home\" aquasec/trivy:0.58.1 image --input \"${rep}/backend-image.tar\" --format cyclonedx --output \"${rep}/trivy-sbom.json\"")
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${jVol}:/var/jenkins_home\" aquasec/trivy:0.58.1 image --input \"${rep}/backend-image.tar\" --scanners vuln,secret --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1")
            } else {
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${ws}/backend/build-reports:/reports\" aquasec/trivy:0.58.1 image --input /reports/backend-image.tar --scanners vuln,secret --format sarif --output /reports/trivy.sarif --exit-code 0")
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${ws}/backend/build-reports:/reports\" aquasec/trivy:0.58.1 image --input /reports/backend-image.tar --format cyclonedx --output /reports/trivy-sbom.json")
              runCmd("docker run --rm -v trivy-cache:/root/.cache/trivy -v \"${ws}/backend/build-reports:/reports\" aquasec/trivy:0.58.1 image --input /reports/backend-image.tar --scanners vuln,secret --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1")
            }
          } finally {
            if (isUnix()) {
              sh 'rm -f backend/build-reports/backend-image.tar'
            } else {
              bat 'if exist backend\\build-reports\\backend-image.tar del /f /q backend\\build-reports\\backend-image.tar'
            }
          }
        }
      }
    }

    stage('Release: migration & artifact gate') {
      steps {
        script {
          if (isUnix()) {
            sh '.venv/bin/python scripts/release_migration_gate.py'
            sh '.venv/bin/python scripts/build_release_artifact.py --out-dir backend/build-reports/release-artifact --ephemeral-key'
            sh '.venv/bin/python scripts/verify_release_artifact.py --dir backend/build-reports/release-artifact'
          } else {
            bat '.venv\\Scripts\\python.exe scripts\\release_migration_gate.py'
            bat '.venv\\Scripts\\python.exe scripts\\build_release_artifact.py --out-dir backend\\build-reports\\release-artifact --ephemeral-key'
            bat '.venv\\Scripts\\python.exe scripts\\verify_release_artifact.py --dir backend\\build-reports\\release-artifact'
          }
        }
      }
    }

    stage('Release: smoke test (when target set)') {
      when {
        expression { params.SMOKE_TARGET_URL?.trim() }
      }
      steps {
        script {
          if (isUnix()) {
            sh ".venv/bin/python scripts/release_smoke_gate.py --base \"${params.SMOKE_TARGET_URL}\""
          } else {
            bat ".venv\\Scripts\\python.exe scripts\\release_smoke_gate.py --base \"${params.SMOKE_TARGET_URL}\""
          }
        }
      }
    }

    stage('SCA → SARIF') {
      steps {
        dir('backend') {
          script {
            if (isUnix()) {
              sh 'mkdir -p build-reports'
              sh '../.venv/bin/python -m pip install -q pip-audit'
              sh '../.venv/bin/python -m pip_audit -r requirements.txt -f json -o build-reports/pip-audit.json || true'
            } else {
              bat 'if not exist build-reports mkdir build-reports'
              bat '..\\.venv\\Scripts\\python.exe -m pip install -q pip-audit'
              bat '..\\.venv\\Scripts\\python.exe -m pip_audit -r requirements.txt -f json -o build-reports\\pip-audit.json || exit 0'
            }
          }
        }
        dir('frontend') {
          script {
            if (isUnix()) {
              sh 'bun audit --json > ../backend/build-reports/bun-audit.json || true'
            } else {
              bat 'bun audit --json > ..\\backend\\build-reports\\bun-audit.json || exit 0'
            }
          }
        }
        script {
          runCmd('node scripts/ci/sca-to-sarif.mjs python backend/build-reports/pip-audit.json backend/build-reports/sca-python.sarif requirements.txt')
          runCmd('node scripts/ci/sca-to-sarif.mjs node backend/build-reports/bun-audit.json backend/build-reports/sca-node.sarif bun.lock')
        }
      }
    }

    stage('SARIF gate push (optional)') {
      when {
        expression { params.DEVSECOPS_HUB_URL?.trim() && params.DEVSECOPS_INGEST_KEY?.trim() }
      }
      steps {
        script {
          // Cross-platform (Node fetch): uploads every sca-*.sarif and fails the build on gate FAIL.
          runCmd("node scripts/ci/push-sca.mjs --hub \"${params.DEVSECOPS_HUB_URL}\" --token \"${params.DEVSECOPS_INGEST_KEY}\" --service \"${params.SERVICE_NAME}\" --dir backend/build-reports --sha ${env.GIT_COMMIT ?: ''} --run-id \"${env.BUILD_NUMBER ?: ''}\"")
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

def resolveJenkinsHomeVolume() {
  if (!isUnix()) {
    return ''
  }
  def vol = sh(
    script: '''docker inspect "$(hostname)" --format '{{range .Mounts}}{{if eq .Destination "/var/jenkins_home"}}{{.Name}}{{end}}{{end}}' 2>/dev/null || true''',
    returnStdout: true
  ).trim()
  return vol
}
