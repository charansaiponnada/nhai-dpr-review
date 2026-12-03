-- Production schema: PostgreSQL 16 + PostGIS. Mirrors section 6.6 of docs/design.md.
-- The CLI currently runs on the in-memory store (src/nhai_review/store/memory.py); this schema
-- is the target for the Postgres store and has been syntax-checked, not run against a server.
-- Coordinates: UTM zone 43N (EPSG:32643), confirmed on the sample package.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE package (
    id           BIGSERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    received_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    manifest     JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE document (
    id              BIGSERIAL PRIMARY KEY,
    package_id      BIGINT NOT NULL REFERENCES package (id) ON DELETE CASCADE,
    path            TEXT NOT NULL,
    sha256          CHAR(64) NOT NULL,
    doc_type        TEXT NOT NULL,
    revision_label  TEXT,
    status          TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'done', 'failed', 'needs_review')),
    UNIQUE (package_id, sha256)
);

CREATE TABLE page (
    id            BIGSERIAL PRIMARY KEY,
    document_id   BIGINT NOT NULL REFERENCES document (id) ON DELETE CASCADE,
    page_no       INTEGER NOT NULL,
    rotation      INTEGER NOT NULL DEFAULT 0,
    section_path  TEXT,
    text_hash     CHAR(64),
    method        TEXT,
    quality       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status        TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'done', 'failed', 'needs_review')),
    UNIQUE (document_id, page_no)
);
CREATE INDEX page_text_hash_idx ON page (text_hash);

CREATE TABLE task (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES document (id) ON DELETE CASCADE,
    page_from    INTEGER NOT NULL,
    page_to      INTEGER NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'done', 'failed', 'needs_review')),
    attempts     INTEGER NOT NULL DEFAULT 0,
    started_at   TIMESTAMPTZ,
    finished_at  TIMESTAMPTZ,
    error        TEXT,
    UNIQUE (document_id, page_from, page_to)
);

CREATE TABLE table_cell (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES document (id) ON DELETE CASCADE,
    locator      JSONB NOT NULL,
    table_idx    INTEGER NOT NULL,
    row_idx      INTEGER NOT NULL,
    col_idx      INTEGER NOT NULL,
    text         TEXT,
    bbox         DOUBLE PRECISION[],
    header_path  TEXT
);

CREATE TABLE sheet (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES document (id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    state        TEXT NOT NULL CHECK (state IN ('visible', 'hidden', 'veryHidden')),
    kind         TEXT NOT NULL,
    dims         TEXT,
    UNIQUE (document_id, name)
);

CREATE TABLE cell (
    id         BIGSERIAL PRIMARY KEY,
    sheet_id   BIGINT NOT NULL REFERENCES sheet (id) ON DELETE CASCADE,
    addr       TEXT NOT NULL,
    value      TEXT,
    formula    TEXT,
    cached     TEXT,
    is_error   BOOLEAN NOT NULL DEFAULT false,
    UNIQUE (sheet_id, addr)
);

CREATE TABLE cell_edge (
    src_cell_id   BIGINT NOT NULL REFERENCES cell (id) ON DELETE CASCADE,
    dst_sheet_id  BIGINT NOT NULL REFERENCES sheet (id) ON DELETE CASCADE,
    dst_range     TEXT NOT NULL
);
CREATE INDEX cell_edge_dst_idx ON cell_edge (dst_sheet_id);

CREATE TABLE entity (
    id               BIGSERIAL PRIMARY KEY,
    package_id       BIGINT NOT NULL REFERENCES package (id) ON DELETE CASCADE,
    type             TEXT NOT NULL,
    key              TEXT NOT NULL,
    chainage_from_m  DOUBLE PRECISION,
    chainage_to_m    DOUBLE PRECISION,
    chainage_system  TEXT NOT NULL DEFAULT 'design'
        CHECK (chainage_system IN ('design', 'existing')),
    alignment_rev    TEXT,
    props            JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom             geometry(Geometry, 32643)
);
CREATE INDEX entity_geom_idx ON entity USING GIST (geom);
CREATE INDEX entity_type_chainage_idx ON entity (type, chainage_from_m);

CREATE TABLE evidence (
    id            BIGSERIAL PRIMARY KEY,
    document_id   BIGINT NOT NULL REFERENCES document (id) ON DELETE CASCADE,
    locator       JSONB NOT NULL,
    text          TEXT NOT NULL,
    method        TEXT NOT NULL,
    confidence    REAL NOT NULL DEFAULT 1.0 CHECK (confidence BETWEEN 0 AND 1),
    section_path  TEXT
);

CREATE TABLE entity_evidence (
    entity_id    BIGINT NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
    evidence_id  BIGINT NOT NULL REFERENCES evidence (id) ON DELETE CASCADE,
    role         TEXT NOT NULL,
    PRIMARY KEY (entity_id, evidence_id, role)
);

CREATE TABLE rule (
    id         TEXT PRIMARY KEY,
    version    INTEGER NOT NULL DEFAULT 1,
    family     TEXT NOT NULL,
    stage      INTEGER NOT NULL,
    source     TEXT NOT NULL,
    pack_hash  CHAR(64)
);

CREATE TABLE run (
    id          BIGSERIAL PRIMARY KEY,
    package_id  BIGINT NOT NULL REFERENCES package (id) ON DELETE CASCADE,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    manifest    JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE finding (
    id                 BIGSERIAL PRIMARY KEY,
    run_id             BIGINT NOT NULL REFERENCES run (id) ON DELETE CASCADE,
    rule_id            TEXT NOT NULL,
    verdict            TEXT NOT NULL
        CHECK (verdict IN ('PASS', 'FAIL', 'ALERT', 'MANUAL_CHECK', 'NA')),
    severity           TEXT CHECK (severity IN ('critical', 'major', 'minor', 'advisory')),
    title              TEXT NOT NULL,
    detail             TEXT NOT NULL DEFAULT '',
    suggested_action   TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'in_review', 'accepted', 'rejected', 'edited')),
    explained_by       TEXT NOT NULL DEFAULT 'rule' CHECK (explained_by IN ('rule', 'template', 'llm')),
    machine_generated  BOOLEAN NOT NULL DEFAULT true,
    -- severity applies to FAIL findings only
    CHECK ((verdict = 'FAIL') = (severity IS NOT NULL))
);
CREATE INDEX finding_run_idx ON finding (run_id, severity);

CREATE TABLE finding_evidence (
    finding_id   BIGINT NOT NULL REFERENCES finding (id) ON DELETE CASCADE,
    evidence_id  BIGINT NOT NULL REFERENCES evidence (id) ON DELETE RESTRICT,
    role         TEXT NOT NULL,
    PRIMARY KEY (finding_id, evidence_id, role)
);

CREATE TABLE review_action (
    id          BIGSERIAL PRIMARY KEY,
    finding_id  BIGINT NOT NULL REFERENCES finding (id) ON DELETE RESTRICT,
    reviewer    TEXT NOT NULL,
    action      TEXT NOT NULL CHECK (action IN ('accept', 'reject', 'edit', 'comment')),
    note        TEXT,
    at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- The review log is append-only: it is the audit trail.
CREATE FUNCTION review_action_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'review_action is append-only';
END;
$$;

CREATE TRIGGER review_action_no_change
    BEFORE UPDATE OR DELETE ON review_action
    FOR EACH ROW EXECUTE FUNCTION review_action_append_only();
