-- N4: Allow deterministic local 'sandbox' provider in ci_connections.

ALTER TABLE ci_connections
    DROP CONSTRAINT IF EXISTS ci_connections_provider_check;

ALTER TABLE ci_connections
    ADD CONSTRAINT ci_connections_provider_check
    CHECK (provider = ANY (ARRAY['github'::text, 'gitlab'::text, 'jenkins'::text, 'sonarqube'::text, 'snyk'::text, 'trivy'::text, 'sarif'::text, 'sandbox'::text]));
