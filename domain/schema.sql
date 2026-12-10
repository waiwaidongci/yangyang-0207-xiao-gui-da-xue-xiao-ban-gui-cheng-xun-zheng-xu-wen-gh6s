CREATE TABLE circulars (
    code TEXT PRIMARY KEY,
    department TEXT NOT NULL,
    title TEXT NOT NULL,
    visibility TEXT NOT NULL CHECK(visibility IN ('campus','restricted'))
);
CREATE TABLE circular_versions (
    code TEXT NOT NULL REFERENCES circulars(code),
    version INTEGER NOT NULL CHECK(version>0),
    parent INTEGER,
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL CHECK(ends>starts),
    state TEXT NOT NULL CHECK(state IN ('draft','released','withdrawn')),
    PRIMARY KEY(code,version),
    FOREIGN KEY(code,parent) REFERENCES circular_versions(code,version)
);
CREATE TABLE clauses (
    code TEXT NOT NULL,
    version INTEGER NOT NULL,
    number INTEGER NOT NULL CHECK(number>0),
    subject TEXT NOT NULL,
    audience TEXT NOT NULL,
    locale TEXT NOT NULL,
    statement TEXT NOT NULL,
    PRIMARY KEY(code,version,number),
    FOREIGN KEY(code,version) REFERENCES circular_versions(code,version)
);
CREATE INDEX versions_start ON circular_versions(code,starts DESC);
