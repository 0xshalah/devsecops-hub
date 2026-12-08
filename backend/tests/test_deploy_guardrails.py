"""Automated security guardrails for Docker deployment files.

Ensures demo-only conveniences (Docker socket mount, Jenkins controller,
localhost demo credentials, non-secure cookies) never leak into compose.prod.yml,
and enforces clean-clone safety on root docker-compose.yml.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_compose_prod_has_no_docker_socket_jenkins_or_demo_defaults() -> None:
    prod_text = (REPO_ROOT / "compose.prod.yml").read_text(encoding="utf-8")
    lower = prod_text.lower()
    assert "docker.sock" not in lower, "compose.prod.yml must never mount Docker socket"
    assert "\n  jenkins:" not in lower, "compose.prod.yml must not bundle demo Jenkins"
    assert "devsecops-local-demo" not in prod_text, "demo Jenkins password must not appear in compose.prod.yml"
    assert 'cookie_secure: "false"' not in lower, "compose.prod.yml must enforce secure cookies"
    assert 'cookie_secure: "true"' in lower, "compose.prod.yml must explicitly set COOKIE_SECURE=true"


def test_root_compose_zero_env_and_internal_postgres() -> None:
    demo_text = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "env_file:" not in demo_text, "root docker-compose.yml must not require an .env file"
    assert "5432:5432" not in demo_text, "root docker-compose.yml must not publish Postgres on host"
    assert "container_name:" not in demo_text, "root docker-compose.yml must avoid hardcoded container_name"
    assert "migrate:" in demo_text, "root docker-compose.yml must run migrations automatically"
    assert "jenkins:" in demo_text, "root docker-compose.yml must include pre-configured Jenkins"
    assert "FASTAPI_BACKEND_URL: http://backend:8000" in demo_text


def test_ops_jenkins_image_files_exist_and_disable_wizard() -> None:
    jenkins_dir = REPO_ROOT / "ops" / "jenkins"
    dockerfile = (jenkins_dir / "Dockerfile").read_text(encoding="utf-8")
    plugins = (jenkins_dir / "plugins.txt").read_text(encoding="utf-8")
    casc = (jenkins_dir / "casc.yaml").read_text(encoding="utf-8")
    seed = (jenkins_dir / "init.groovy.d" / "seed-job.groovy").read_text(encoding="utf-8")

    assert "runSetupWizard=false" in dockerfile
    assert "ALLOW_LOCAL_CHECKOUT=true" in dockerfile
    assert "USER jenkins" in dockerfile
    assert "configuration-as-code" in plugins
    assert "workflow-aggregator" in plugins
    assert "allowAnonymousRead: false" in casc
    assert "devsecops-hub-ci" in seed
    assert "jenkins.getItem(jobName) != null" in seed
