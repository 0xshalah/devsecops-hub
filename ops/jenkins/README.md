# DevSecOps Hub Local Demo Jenkins Image (`ops/jenkins/`)

This directory defines a zero-setup, pre-configured Jenkins controller image built automatically by the root `docker-compose.yml` for local evaluation and capstone demos.

## What Is Baked In

- **Base:** `jenkins/jenkins:lts-jdk21`
- **Runtimes:** Python 3.12 (`venv`, `pip`), Node.js 22+, Bun 1.x, Docker CLI 27 (with `buildx` & `compose` plugins), Git, curl, bash
- **Plugins (`plugins.txt`):** `workflow-aggregator`, `git`, `junit`, `timestamper`, `configuration-as-code`, `job-dsl`, `pipeline-stage-view`, `credentials-binding`, `ws-cleanup`
- **Configuration as Code (`casc.yaml`):** Disables the initial setup wizard and creates a localhost-only demo admin user (`admin` / `${JENKINS_ADMIN_PASSWORD:-devsecops-local-demo}`).
- **Idempotent Seed Job (`init.groovy.d/seed-job.groovy`):** Automatically creates pipeline job `devsecops-hub-ci` pointing to `file:///workspace` (`Jenkinsfile`) on first boot without overwriting existing build history on restarts.

## Security & Docker Socket Notes (Local Demo Only)

- **Never use this image, these demo credentials, or Docker socket mounting in production.** `compose.prod.yml` has neither Jenkins nor `/var/run/docker.sock`.
- **Non-root vs `0:0` Docker socket access:**
  - The Dockerfile defaults to non-root `USER jenkins`.
  - On Linux hosts where `/var/run/docker.sock` is group-writable (`0660`), you can run Jenkins non-root by passing:
    ```bash
    JENKINS_USER=1000:1000 DOCKER_GID=$(stat -c '%g' /var/run/docker.sock) docker compose up -d
    ```
  - On Windows Docker Desktop / Kiri Engine hosts, `/var/run/docker.sock` inside the Linux VM has ownership `0:0` and mode `0600` (no group write bits), so `docker-compose.yml` defaults `JENKINS_USER` to `0:0` strictly for the local demo service.
