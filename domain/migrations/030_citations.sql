CREATE TABLE evidence_links (
    token TEXT PRIMARY KEY,
    principal TEXT NOT NULL CHECK(principal IN ('viewer','operator','admin')),
    code TEXT NOT NULL,
    version INTEGER NOT NULL,
    number INTEGER NOT NULL,
    access_marker TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    bound_at INTEGER NOT NULL,
    FOREIGN KEY(code,version,number) REFERENCES clauses(code,version,number)
);
CREATE INDEX evidence_owner_bound ON evidence_links(principal,bound_at);
