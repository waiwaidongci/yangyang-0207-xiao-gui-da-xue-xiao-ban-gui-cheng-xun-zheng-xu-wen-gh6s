CREATE TABLE search_runs (
    token TEXT PRIMARY KEY,
    principal TEXT NOT NULL CHECK(principal IN ('viewer','operator','admin')),
    searched INTEGER NOT NULL,
    locale TEXT NOT NULL CHECK(locale IN ('en','zh')),
    audience TEXT NOT NULL CHECK(audience IN ('staff','student')),
    hit_count INTEGER NOT NULL CHECK(hit_count>=0),
    state TEXT NOT NULL CHECK(state IN ('matched','no_evidence','unreadable_question'))
);
CREATE INDEX role_search_history ON search_runs(principal,searched DESC,token);
