BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE audit_logs (
    id SERIAL NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    actor_id VARCHAR(36), 
    actor_role VARCHAR(10), 
    action VARCHAR(60) NOT NULL, 
    target_type VARCHAR(40), 
    target_id VARCHAR(36), 
    ip VARCHAR(64), 
    detail TEXT NOT NULL, 
    PRIMARY KEY (id)
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE users (
    id VARCHAR(36) NOT NULL, 
    role VARCHAR(10) NOT NULL, 
    full_name VARCHAR(120) NOT NULL, 
    cnic VARCHAR(13), 
    email VARCHAR(255) NOT NULL, 
    phone VARCHAR(20), 
    voter_id VARCHAR(20), 
    password_hash VARCHAR(255) NOT NULL, 
    verification_status VARCHAR(10) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    failed_login_count INTEGER NOT NULL, 
    locked_until TIMESTAMP WITH TIME ZONE, 
    bio_failed_count INTEGER NOT NULL, 
    bio_locked_until TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    verified_at TIMESTAMP WITH TIME ZONE, 
    last_login_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    UNIQUE (cnic), 
    UNIQUE (email), 
    UNIQUE (voter_id)
);

CREATE INDEX ix_users_role ON users (role);

CREATE INDEX ix_users_verification_status ON users (verification_status);

CREATE TABLE biometric_templates (
    id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    encrypted_template BYTEA NOT NULL, 
    template_version INTEGER NOT NULL, 
    enrolled_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    UNIQUE (user_id)
);

CREATE TABLE elections (
    id VARCHAR(36) NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    description TEXT NOT NULL, 
    start_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    end_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    is_cancelled BOOLEAN NOT NULL, 
    results_published BOOLEAN NOT NULL, 
    results_published_at TIMESTAMP WITH TIME ZONE, 
    created_by VARCHAR(36), 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE fallback_requests (
    id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    reason VARCHAR(500) NOT NULL, 
    status VARCHAR(10) NOT NULL, 
    code_hash VARCHAR(64), 
    code_expires_at TIMESTAMP WITH TIME ZONE, 
    attempts INTEGER NOT NULL, 
    requested_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    decided_by VARCHAR(36), 
    decided_at TIMESTAMP WITH TIME ZONE, 
    redeemed_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(decided_by) REFERENCES users (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_fallback_requests_status ON fallback_requests (status);

CREATE INDEX ix_fallback_requests_user_id ON fallback_requests (user_id);

CREATE TABLE iris_challenges (
    id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    purpose VARCHAR(10) NOT NULL, 
    stimulus TEXT NOT NULL, 
    n_frames INTEGER NOT NULL, 
    fps INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    consumed BOOLEAN NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_iris_challenges_user_id ON iris_challenges (user_id);

CREATE TABLE verification_sessions (
    id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    method VARCHAR(10) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    consumed BOOLEAN NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_verification_sessions_user_id ON verification_sessions (user_id);

CREATE TABLE candidates (
    id VARCHAR(36) NOT NULL, 
    election_id VARCHAR(36) NOT NULL, 
    name VARCHAR(150) NOT NULL, 
    party VARCHAR(150) NOT NULL, 
    bio TEXT NOT NULL, 
    photo_url VARCHAR(300), 
    display_order INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(election_id) REFERENCES elections (id) ON DELETE CASCADE, 
    CONSTRAINT uq_candidate_name_per_election UNIQUE (election_id, name)
);

CREATE INDEX ix_candidates_election_id ON candidates (election_id);

CREATE TABLE vote_records (
    id VARCHAR(36) NOT NULL, 
    election_id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    receipt_code VARCHAR(24) NOT NULL, 
    request_id VARCHAR(64) NOT NULL, 
    voted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(election_id) REFERENCES elections (id), 
    FOREIGN KEY(user_id) REFERENCES users (id), 
    CONSTRAINT uq_one_vote_per_voter_per_election UNIQUE (election_id, user_id), 
    UNIQUE (receipt_code), 
    CONSTRAINT uq_vote_request_id UNIQUE (user_id, request_id)
);

CREATE INDEX ix_vote_records_election_id ON vote_records (election_id);

CREATE INDEX ix_vote_records_user_id ON vote_records (user_id);

CREATE TABLE ballots (
    id VARCHAR(36) NOT NULL, 
    election_id VARCHAR(36) NOT NULL, 
    candidate_id VARCHAR(36) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(candidate_id) REFERENCES candidates (id), 
    FOREIGN KEY(election_id) REFERENCES elections (id)
);

CREATE INDEX ix_ballot_election_candidate ON ballots (election_id, candidate_id);

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

COMMIT;

