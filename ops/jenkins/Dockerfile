# syntax=docker/dockerfile:1.7
# Pre-configured DevSecOps Hub Jenkins Controller for localhost zero-setup demo.
# Bakes Python 3.12, Node 22, Bun, Docker CLI, required Jenkins plugins, JCasC,
# and an idempotent pipeline seed job so `docker compose up` requires zero clicks.

FROM docker:27-cli AS dockercli
FROM oven/bun:1-debian AS bunbin
FROM node:22-bookworm-slim AS nodebin
FROM python:3.12-slim-bookworm AS py312

FROM jenkins/jenkins:lts-jdk21

USER root

# Base system libraries needed by Python 3.12, psycopg/cryptography wheels, Git, and CLI tools
RUN apt-get -o Acquire::ForceIPv4=true update \
    && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
       bash \
       build-essential \
       ca-certificates \
       curl \
       git \
       libbz2-1.0 \
       libexpat1 \
       libffi-dev \
       liblzma5 \
       libpq-dev \
       libreadline8 \
       libsqlite3-0 \
       libssl3 \
       openssl \
       unzip \
       zlib1g \
    && rm -rf /var/lib/apt/lists/*

# Docker CLI (static binary + buildx/compose plugins) for Docker-out-of-Docker stages
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

# Exact Python 3.12 runtime copied from python:3.12-slim-bookworm
COPY --from=py312 /usr/local/bin/python3.12 /usr/local/bin/python3.12
COPY --from=py312 /usr/local/bin/pip3.12 /usr/local/bin/pip3.12
COPY --from=py312 /usr/local/lib/libpython3.12.so* /usr/local/lib/
COPY --from=py312 /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=py312 /usr/local/include/python3.12 /usr/local/include/python3.12
RUN ln -sf /usr/local/bin/python3.12 /usr/local/bin/python3 \
    && ln -sf /usr/local/bin/python3.12 /usr/local/bin/python \
    && ln -sf /usr/local/bin/pip3.12 /usr/local/bin/pip3 \
    && ln -sf /usr/local/bin/pip3.12 /usr/local/bin/pip \
    && ldconfig

# Node.js 22+ runtime
COPY --from=nodebin /usr/local/bin/node /usr/local/bin/node
COPY --from=nodebin /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Bun runtime
COPY --from=bunbin /usr/local/bin/bun /usr/local/bin/bun
RUN ln -sf /usr/local/bin/bun /usr/local/bin/bunx

# Allow Git to read mounted host repositories (/workspace) across Windows/macOS/Linux UIDs
RUN git config --system --add safe.directory '*'

# Verify all required pipeline runtimes at image build time
RUN python3 --version \
    && python3 -m venv --help >/dev/null \
    && node --version \
    && bun --version \
    && docker --version \
    && git --version

# Install exact required Jenkins plugins at build time (zero setup wizard)
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true" jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt

# Copy JCasC config and idempotent pipeline seed script
COPY casc.yaml /usr/share/jenkins/ref/casc.yaml
COPY init.groovy.d/seed-job.groovy /usr/share/jenkins/ref/init.groovy.d/seed-job.groovy

ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false -Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true" \
    CASC_JENKINS_CONFIG="/usr/share/jenkins/ref/casc.yaml"

HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=10 \
  CMD curl -fsS http://localhost:8080/login >/dev/null || exit 1

# Default image user stays non-root `jenkins`; local demo compose overrides user only when host docker.sock is 0:0 600
USER jenkins
