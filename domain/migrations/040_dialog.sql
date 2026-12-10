CREATE TABLE help_sessions (
    token TEXT PRIMARY KEY,
    owner TEXT NOT NULL CHECK(owner IN ('viewer','operator','admin')),
    locale TEXT NOT NULL CHECK(locale IN ('en','zh')),
    audience TEXT NOT NULL CHECK(audience IN ('staff','student')),
    opened INTEGER NOT NULL,
    expires INTEGER NOT NULL CHECK(expires>opened),
    closed INTEGER
);
CREATE TABLE help_turns (
    session TEXT NOT NULL REFERENCES help_sessions(token) ON DELETE CASCADE,
    sequence INTEGER NOT NULL CHECK(sequence>0),
    asked INTEGER NOT NULL,
    state TEXT NOT NULL,
    topic TEXT,
    PRIMARY KEY(session,sequence)
);
CREATE TABLE help_turn_evidence (
    session TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    position INTEGER NOT NULL CHECK(position>0),
    reference TEXT NOT NULL REFERENCES evidence_links(token),
    PRIMARY KEY(session,sequence,position),
    FOREIGN KEY(session,sequence) REFERENCES help_turns(session,sequence) ON DELETE CASCADE
);
