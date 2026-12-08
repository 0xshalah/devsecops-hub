-- rollback-for: 20261208170000_sandbox-connector-provider.sql
ALTER TABLE ci_connections
    DROP CONSTRAINT IF EXISTS ci_connections_provider_check;

ALTER TABLE ci_connections
    ADD CONSTRAINT ci_connections_provider_check
    CHECK (provider = ANY (ARRAY['github'::text, 'gitlab'::text, 'jenkins'::text, 'sonarqube'::text, 'snyk'::text, 'trivy'::text, 'sarif'::text]));
