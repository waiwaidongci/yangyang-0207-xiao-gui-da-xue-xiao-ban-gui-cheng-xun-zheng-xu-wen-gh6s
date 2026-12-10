"""Anchor the next question to currently authorized evidence from this conversation."""
from uuid import uuid4

from domain import citations, retrieval
from domain.fields import found, integer, one_of, require, stamp, text


def create(conn,body,role):
    clock=stamp(body)
    locale=one_of(body,"locale",("zh","en"),default="en")
    audience=one_of(body,"audience",("staff","student"))
    duration=integer(body,"minutes",minimum=1,maximum=120,default=30)
    token=uuid4().hex
    conn.execute(
        "INSERT INTO help_sessions VALUES (?,?,?,?,?,?,NULL)",
        (token,role,locale,audience,clock,clock+duration*60),
    )
    return {"session":token,"locale":locale,"audience":audience,"expires":clock+duration*60}


def session(conn,body,role):
    key=text(body,"session")
    return found(
        conn.execute("SELECT * FROM help_sessions WHERE token=? AND owner=?",(key,role)).fetchone(),
        "Conversation is unavailable",
    )


def current_turn(conn,key):
    return conn.execute(
        "SELECT * FROM help_turns WHERE session=? ORDER BY sequence DESC LIMIT 1",
        (key,),
    ).fetchone()


def turn_links(conn,key,sequence,role,clock):
    rows=conn.execute(
        "SELECT reference FROM help_turn_evidence WHERE session=? AND sequence=? ORDER BY position",
        (key,sequence),
    )
    return [
        {"citation":row["reference"],**citations.resolve(conn,citations.load(conn,row["reference"],role),role,clock)}
        for row in rows
    ]


def select(hits):
    if not hits:
        return "clarify",None,[]
    first=hits[0]
    topic=first["subject"]
    alternatives=[
        row for row in hits[1:]
        if row["weight"]==first["weight"] and row["subject"]==topic and row["statement"]!=first["statement"]
    ]
    if alternatives:
        return "multiple_clauses",topic,[first,*alternatives[:2]]
    return "answered",topic,[first]


def ask(conn,body,role):
    row=session(conn,body,role)
    clock=stamp(body)
    require(row["closed"] is None and row["opened"]<=clock<row["expires"],"Conversation is closed or expired",code="session_closed")
    question=text(body,"question",maximum=360)
    latest=current_turn(conn,row["token"])
    sequence=latest["sequence"]+1 if latest else 1
    expected=integer(body,"expected_turn",default=sequence-1)
    require(expected==sequence-1,"A newer turn exists",code="turn_revision")
    if latest:
        require(clock>=latest["asked"],"Conversation clock cannot move backwards",code="turn_clock")
    follow=integer(body,"follow_up",maximum=1,default=0)
    source=[]
    topic=None
    state="needs_context"
    if follow and latest and latest["topic"]:
        linked=turn_links(conn,row["token"],latest["sequence"],role,clock)
        if linked and all(item["state"]=="current" for item in linked):
            subject=latest["topic"]
            question=f"{subject} {question}"[:360]
            state="clarify"
        else:
            state="context_changed"
    elif not follow:
        state="clarify"
    if state=="clarify":
        lookup=retrieval.search(conn,{"question":question,"locale":row["locale"],"audience":row["audience"],"at":clock},role)
        state,topic,source=select(lookup["hits"])
    conn.execute(
        "INSERT INTO help_turns VALUES (?,?,?,?,?)",
        (row["token"],sequence,clock,state,topic),
    )
    links=[citations.register(conn,clause,role,clock) for clause in source]
    conn.executemany(
        "INSERT INTO help_turn_evidence VALUES (?,?,?,?)",
        ((row["token"],sequence,position,identifier) for position,identifier in enumerate(links,1)),
    )
    return {
        "turn":sequence,"state":state,"topic":topic,
        "answer":source[0]["statement"] if state=="answered" else None,
        "evidence":turn_links(conn,row["token"],sequence,role,clock),
    }


def history(conn,body,role):
    row=session(conn,body,role)
    clock=stamp(body)
    limit=integer(body,"limit",minimum=1,maximum=25,default=10)
    items=conn.execute(
        """SELECT sequence,asked,state FROM help_turns
        WHERE session=? AND asked<=? ORDER BY sequence DESC LIMIT ?""",
        (row["token"],clock,limit),
    )
    return {"session":row["token"],"closed":row["closed"],"items":[
        {**dict(turn),"evidence":turn_links(conn,row["token"],turn["sequence"],role,clock)}
        for turn in items
    ]}


def close(conn,body,role):
    row=session(conn,body,role)
    clock=stamp(body)
    require(clock>=row["opened"],"Conversation did not exist at this time",code="turn_clock")
    conn.execute("UPDATE help_sessions SET closed=coalesce(closed,?) WHERE token=?",(clock,row["token"]))
    return history(conn,body,role)


def archive_expired(conn):
    boundary=stamp({})-30*86400
    conn.execute("DELETE FROM help_sessions WHERE expires<?",(boundary,))
