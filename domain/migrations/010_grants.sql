CREATE TABLE office_grants (
    department TEXT NOT NULL,
    principal TEXT NOT NULL CHECK(principal IN ('operator','viewer')),
    revision INTEGER NOT NULL CHECK(revision>0),
    granted INTEGER NOT NULL CHECK(granted IN (0,1)),
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL CHECK(ends>starts),
    PRIMARY KEY(department,principal)
);
CREATE TABLE office_grant_events (
    department TEXT NOT NULL,
    principal TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0),
    action TEXT NOT NULL CHECK(action IN ('grant','revoke')),
    changed_at INTEGER NOT NULL,
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL,
    PRIMARY KEY(department,principal,revision),
    FOREIGN KEY(department,principal) REFERENCES office_grants(department,principal)
);
