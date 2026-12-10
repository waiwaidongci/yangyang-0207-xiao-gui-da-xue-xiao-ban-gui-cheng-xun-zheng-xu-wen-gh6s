"""Revised circulars become visible at their planned effective times."""
from domain.fields import found, integer, one_of, require, stamp, text


def document(conn, code):
    return found(
        conn.execute("SELECT * FROM circulars WHERE code=?",(code,)).fetchone(),
        "Circular not found",
    )


def version_row(conn, code, version):
    return found(
        conn.execute(
            "SELECT * FROM circular_versions WHERE code=? AND version=?",
            (code,version),
        ).fetchone(),
        "Circular version not found",
    )


def active(conn, code, clock):
    selected = conn.execute(
        """SELECT * FROM circular_versions
        WHERE code=? AND state!='draft' AND starts<=?
        ORDER BY starts DESC,version DESC LIMIT 1""",
        (code,clock),
    ).fetchone()
    if selected and selected["state"]=="released" and clock < selected["ends"]:
        return selected
    return None


def register(conn, body, role):
    code = text(body,"code")
    department = text(body,"department")
    title = text(body,"title")
    visibility = one_of(body,"visibility",("campus","restricted"))
    conn.execute(
        "INSERT INTO circulars VALUES (?,?,?,?)",
        (code,department,title,visibility),
    )
    return dict(document(conn,code))


def draft(conn, body, role):
    code = text(body,"code")
    document(conn,code)
    parent = conn.execute(
        "SELECT max(version) FROM circular_versions WHERE code=? AND state!='draft'",
        (code,),
    ).fetchone()[0]
    version = conn.execute(
        "SELECT coalesce(max(version),0)+1 FROM circular_versions WHERE code=?",
        (code,),
    ).fetchone()[0]
    starts = stamp(body,"starts")
    ends = stamp(body,"ends")
    require(ends > starts,"The effective window is empty",code="empty_window")
    conn.execute(
        "INSERT INTO circular_versions VALUES (?,?,?,?,?,'draft')",
        (code,version,parent,starts,ends),
    )
    return dict(version_row(conn,code,version))


def add_clause(conn, body, role):
    code = text(body,"code")
    version = integer(body,"version",minimum=1)
    row = version_row(conn,code,version)
    require(row["state"]=="draft","Signed circulars are immutable",code="signed_version")
    number = integer(body,"number",minimum=1,maximum=1000)
    subject = text(body,"subject",maximum=80)
    audience = one_of(body,"audience",("all","staff","student"))
    locale = one_of(body,"locale",("en","zh"))
    statement = text(body,"statement",maximum=1600)
    conn.execute(
        """INSERT INTO clauses VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(code,version,number) DO UPDATE SET subject=excluded.subject,
        audience=excluded.audience,locale=excluded.locale,statement=excluded.statement""",
        (code,version,number,subject,audience,locale,statement),
    )
    return {"code":code,"version":version,"number":number,"subject":subject,"audience":audience,"locale":locale}


def publish(conn, body, role):
    code = text(body,"code")
    version = integer(body,"version",minimum=1)
    selected = version_row(conn,code,version)
    require(selected["state"]=="draft","Only drafts may be signed",code="signed_version")
    latest = conn.execute(
        "SELECT version,starts FROM circular_versions WHERE code=? AND state!='draft' ORDER BY version DESC LIMIT 1",
        (code,),
    ).fetchone()
    if latest:
        require(selected["parent"]==latest["version"],"Draft parent is obsolete",code="stale_parent")
        require(selected["starts"]>latest["starts"],"New revision must have a later effective time",code="retroactive_release")
    clauses = conn.execute(
        "SELECT count(*) total FROM clauses WHERE code=? AND version=?",
        (code,version),
    ).fetchone()["total"]
    require(clauses>0,"An empty circular cannot be signed",code="missing_clause")
    conn.execute(
        "UPDATE circular_versions SET state='released' WHERE code=? AND version=?",
        (code,version),
    )
    return {**dict(version_row(conn,code,version)),"clause_count":clauses}


def withdraw(conn, body, role):
    code = text(body,"code")
    version = integer(body,"version",minimum=1)
    row = version_row(conn,code,version)
    require(row["state"]=="released","Only a released circular can be withdrawn",code="invalid_withdrawal")
    conn.execute(
        "UPDATE circular_versions SET state='withdrawn' WHERE code=? AND version=?",
        (code,version),
    )
    return dict(version_row(conn,code,version))


def ledger(conn,body,role):
    code = text(body,"code")
    header = dict(document(conn,code))
    clock = stamp(body)
    live = active(conn,code,clock)
    versions = conn.execute(
        """SELECT v.*,count(c.number) AS clauses
        FROM circular_versions v LEFT JOIN clauses c ON c.code=v.code AND c.version=v.version
        WHERE v.code=? GROUP BY v.code,v.version ORDER BY v.version DESC""",
        (code,),
    )
    return {"circular":header,"active":live["version"] if live else None,"versions":[dict(row) for row in versions]}
