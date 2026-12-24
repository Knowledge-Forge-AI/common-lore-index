--liquibase formatted sql
--changeset slair:2026_11_27-001-cloe-rust-direct-authority

ALTER TABLE public.runs
    ADD CONSTRAINT runs_repository_id_id_key UNIQUE (repository_id, id);

CREATE INDEX idx_runs_repository_complete_id
    ON public.runs(repository_id, id)
    WHERE status = 'complete';

CREATE TABLE public.rust_direct_authority (
    repository_id BIGINT PRIMARY KEY
        REFERENCES public.repositories(id) ON DELETE CASCADE,
    authority_kind TEXT NOT NULL DEFAULT 'rust-direct-v1'
        CHECK (authority_kind = 'rust-direct-v1'),
    run_id BIGINT NOT NULL CHECK (run_id > 0),
    graph_id TEXT NOT NULL
        CHECK (graph_id ~ '^[a-z0-9][a-z0-9._-]{0,127}$'),
    binding_id TEXT NOT NULL
        CHECK (binding_id ~ '^bind1:[0-9a-f]{64}$'),
    source_generation TEXT NOT NULL
        CHECK (source_generation ~ '^sg1:[A-Za-z0-9][A-Za-z0-9._-]{0,123}$'),
    config_generation TEXT NOT NULL
        CHECK (config_generation ~ '^cg1:[A-Za-z0-9][A-Za-z0-9._-]{0,123}$'),
    extractor_generation TEXT NOT NULL
        CHECK (extractor_generation ~ '^eg1:[A-Za-z0-9][A-Za-z0-9._-]{0,123}$'),
    canonicalizer_generation TEXT NOT NULL
        CHECK (canonicalizer_generation ~ '^kg1:[A-Za-z0-9][A-Za-z0-9._-]{0,123}$'),
    witnessed_identity TEXT NOT NULL
        CHECK (
            witnessed_identity ~ '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$'
            AND witnessed_identity NOT LIKE '%--%'
        ),
    completed_run_count BIGINT NOT NULL
        CHECK (completed_run_count >= 1),
    completed_run_census_sha256 TEXT NOT NULL
        CHECK (completed_run_census_sha256 ~ '^sha256:[0-9a-f]{64}$'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT rust_direct_authority_run_fk
        FOREIGN KEY (repository_id, run_id)
        REFERENCES public.runs(repository_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_rust_direct_authority_graph_binding
    ON public.rust_direct_authority(graph_id, binding_id, repository_id);

COMMENT ON TABLE public.rust_direct_authority IS
    'ADR 0232 typed trusted-writer authority binding one repository to its witnessed direct Rust publication run and completed-run census; refresh-role writers remain inside the ADR 0155 trust boundary.';
