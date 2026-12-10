"""Restricted circulars are readable only through a live department grant."""
from domain.fields import found, integer, one_of, require, stamp, text


def current(conn, department, role):
    return conn.execute(
        "SELECT * FROM office_grants WHERE department=? AND principal=?",
        (department,role),
    ).fetchone()


def marker(conn, header, role, clock):
    if role == "admin":
        return "administrator"
    if header["visibility"] == "campus":
        return "campus"
    grant = current(conn,header["department"],role)
    if grant and grant["granted"] and grant["starts"] <= clock < grant["ends"]:
        return f"{header['department']}:{grant['revision']}"
    return None


def state(conn, body, role):
    department = text(body,"department")
    principal = one_of(body,"principal",("operator","viewer"))
    row = current(conn,department,principal)
    clock = stamp(body)
    return {
        "department":department,"principal":principal,"as_of":clock,
        "revision":row["revision"] if row else 0,
        "allowed":bool(row and row["granted"] and row["starts"] <= clock < row["ends"]),
        "range":[row["starts"],row["ends"]] if row else None,
    }


def change(conn, body, role):
    department = text(body,"department")
    principal = one_of(body,"principal",("operator","viewer"))
    action = one_of(body,"action",("grant","revoke"))
    clock = stamp(body)
    expected = integer(body,"expected",default=0)
    old = current(conn,department,principal)
    require((old["revision"] if old else 0)==expected,"Department grant has changed",code="grant_revision")
    found(
        conn.execute("SELECT 1 FROM circulars WHERE department=?",(department,)).fetchone(),
        "Department is not registered",
    )
    if action=="revoke":
        require(bool(old and old["granted"]),"No grant is currently recorded",code="no_grant")
        starts,ends = old["starts"],old["ends"]
    else:
        starts,ends = stamp(body,"starts"),stamp(body,"ends")
        require(starts < ends and ends > clock,"Cannot grant an expired access interval",code="grant_window")
    revision = expected+1
    conn.execute(
        """INSERT INTO office_grants VALUES (?,?,?,?,?,?)
        ON CONFLICT(department,principal) DO UPDATE SET revision=excluded.revision,
        granted=excluded.granted,starts=excluded.starts,ends=excluded.ends""",
        (department,principal,revision,int(action=="grant"),starts,ends),
    )
    conn.execute(
        "INSERT INTO office_grant_events VALUES (?,?,?,?,?,?,?)",
        (department,principal,revision,action,clock,starts,ends),
    )
    return state(conn,body,role)


def own_scope(conn, body, role):
    clock = stamp(body)
    principal = role
    scopes = conn.execute(
        "SELECT DISTINCT department FROM circulars ORDER BY department",
    )
    granted = []
    for row in scopes:
        department = row["department"]
        if principal=="admin":
            granted.append({"department":department,"revision":"administrator"})
            continue
        record = current(conn,department,principal)
        if record and record["granted"] and record["starts"] <= clock < record["ends"]:
            granted.append({"department":department,"revision":record["revision"]})
    return {"principal":principal,"at":clock,"granted":granted}


def history(conn, body, role):
    department = text(body,"department")
    principal = one_of(body,"principal",("operator","viewer"))
    limit = integer(body,"limit",minimum=1,maximum=50,default=20)
    rows = conn.execute(
        """SELECT revision,action,changed_at,starts,ends FROM office_grant_events
        WHERE department=? AND principal=? ORDER BY revision DESC LIMIT ?""",
        (department,principal,limit),
    )
    return {**state(conn,body,role),"events":[dict(item) for item in rows]}



def renewal_queue(conn,body,role):
    clock=stamp(body)
    horizon=integer(body,"hours",minimum=1,maximum=168,default=24)*3600
    rows=conn.execute(
        """SELECT department,principal,revision,ends FROM office_grants
        WHERE granted=1 AND starts<=? AND ends>? AND ends<=?
        ORDER BY ends,department,principal LIMIT 100""",
        (clock,clock,clock+horizon),
    )
    return {"as_of":clock,"pending":[
        {**dict(item),"remaining":item["ends"]-clock} for item in rows
    ]}


def access_matrix(conn,body,role):
    department=text(body,"department")
    clock=stamp(body)
    found(conn.execute("SELECT 1 FROM circulars WHERE department=?",(department,)).fetchone(),"Unknown department")
    by_role=[]
    for principal in ("viewer","operator"):
        current_state=state(conn,{"department":department,"principal":principal,"at":clock},role)
        by_role.append({
            "principal":principal,
            "allowed":current_state["allowed"],
            "revision":current_state["revision"],
            "range":current_state["range"],
        })
    count=conn.execute("SELECT count(*) FROM circulars WHERE department=? AND visibility='restricted'",(department,)).fetchone()[0]
    return {"department":department,"restricted_records":count,"as_of":clock,"roles":by_role}
