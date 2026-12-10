"""Resolve references only after checking the live catalog and permission revision."""
from hashlib import sha256
from uuid import uuid4

from domain import archive, grants, retrieval
from domain.fields import found, integer, require, stamp, text


def stable_digest(clause):
    pieces = (clause["subject"],clause["locale"],clause["audience"],clause["statement"])
    return sha256(repr(pieces).encode()).hexdigest()


def register(conn, clause, role, clock):
    token = uuid4().hex
    conn.execute(
        """INSERT INTO evidence_links
        (token,principal,code,version,number,access_marker,fingerprint,bound_at)
        VALUES (?,?,?,?,?,?,?,?)""",
        (token,role,clause["code"],clause["version"],clause["number"],
         clause["grant_marker"],stable_digest(clause),clock),
    )
    return token


def load(conn, identifier, role):
    return found(
        conn.execute(
            "SELECT * FROM evidence_links WHERE token=? AND principal=?",
            (identifier,role),
        ).fetchone(),
        "Evidence link is unavailable",
    )


def resolve(conn,row,role,clock):
    header = archive.document(conn,row["code"])
    marker = grants.marker(conn,header,role,clock)
    if marker is None or marker != row["access_marker"]:
        return {"state":"invalid","reason":"access_changed"}
    if clock < row["bound_at"]:
        return {"state":"invalid","reason":"before_link"}
    version = archive.active(conn,row["code"],clock)
    if version is None or version["version"] != row["version"]:
        return {"state":"invalid","reason":"circular_changed"}
    clause = conn.execute(
        "SELECT * FROM clauses WHERE code=? AND version=? AND number=?",
        (row["code"],row["version"],row["number"]),
    ).fetchone()
    if clause is None or stable_digest(clause) != row["fingerprint"]:
        return {"state":"invalid","reason":"clause_changed"}
    return {
        "state":"current",
        "source":{
            **dict(clause),
            "title":header["title"],
            "department":header["department"],
        },
        "as_of":clock,
    }


def produce(conn,body,role):
    result = retrieval.search(conn,body,role)
    ordinal = integer(body,"ordinal",minimum=1,maximum=10,default=1)
    require(len(result["hits"])>=ordinal,"The query has no match at that position",code="no_match",status=404)
    match = result["hits"][ordinal-1]
    identifier = register(conn,match,role,result["as_of"])
    return {"citation":identifier,**resolve(conn,load(conn,identifier,role),role,result["as_of"])}


def inspect(conn,body,role):
    identifier = text(body,"citation")
    clock = stamp(body)
    return {"citation":identifier,**resolve(conn,load(conn,identifier,role),role,clock)}


def active_bookmarks(conn,body,role):
    clock = stamp(body)
    limit = integer(body,"limit",minimum=1,maximum=25,default=10)
    references = conn.execute(
        """SELECT * FROM evidence_links WHERE principal=? AND bound_at<=?
        ORDER BY bound_at DESC,token LIMIT ?""",
        (role,clock,limit),
    )
    return {
        "as_of":clock,
        "items":[{"citation":row["token"],**resolve(conn,row,role,clock)} for row in references],
    }


def validate_bundle(conn,body,role):
    raw = body.get("citations")
    require(isinstance(raw,list) and 0 < len(raw) <= 10,"Supply one to ten citations",code="invalid_citations",status=400)
    clock = stamp(body)
    seen = set()
    statuses = []
    for identifier in raw:
        key = text({"citation":identifier},"citation")
        if key in seen:
            continue
        seen.add(key)
        row = load(conn,key,role)
        statuses.append({"citation":key,**resolve(conn,row,role,clock)})
    return {
        "valid":all(item["state"]=="current" for item in statuses),
        "as_of":clock,
        "results":statuses,
    }



def bookmark_health(conn,body,role):
    listing=active_bookmarks(conn,body,role)
    counters={}
    for item in listing["items"]:
        classification=item.get("reason",item["state"])
        counters[classification]=counters.get(classification,0)+1
    return {
        "as_of":listing["as_of"],
        "valid":counters.get("current",0),
        "total":len(listing["items"]),
        "by_status":dict(sorted(counters.items())),
    }


def refresh_same_clause(conn,body,role):
    key=text(body,"citation")
    previous=load(conn,key,role)
    clock=stamp(body)
    prior=resolve(conn,previous,role,clock)
    if prior["state"]=="current":
        return {"citation":key,"changed":False,**prior}
    # Reissuance requires a new search to guard against changed permissions.
    result=retrieval.search(conn,body,role)
    new=next((item for item in result["hits"] if item["code"]==previous["code"]
              and item["number"]==previous["number"]),None)
    require(new is not None,"Current search does not authorize this clause",code="no_match",status=404)
    identifier=register(conn,new,role,clock)
    return {"citation":identifier,"changed":True,**resolve(conn,load(conn,identifier,role),role,clock)}
