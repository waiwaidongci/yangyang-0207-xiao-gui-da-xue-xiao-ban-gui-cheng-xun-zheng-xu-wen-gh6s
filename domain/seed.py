"""Seed office procedures and replay an evidence-backed conversation."""
import json
from pathlib import Path

from domain import dialog, grants


def read(name):
    return json.loads((Path(__file__).parents[1] / "fixtures" / name).read_text(encoding="utf-8"))


def seed(conn):
    catalog=read("circular-cabinet.json")
    acl=read("office-assignments.json")
    conn.executemany("INSERT OR IGNORE INTO circulars VALUES (?,?,?,?)",catalog["circulars"])
    conn.executemany("INSERT OR IGNORE INTO circular_versions VALUES (?,?,?,?,?,?)",catalog["versions"])
    conn.executemany("INSERT OR IGNORE INTO clauses VALUES (?,?,?,?,?,?,?)",catalog["clauses"])
    conn.executemany("INSERT OR IGNORE INTO office_grants VALUES (?,?,?,?,?,?)",acl["grants"])
    conn.executemany("INSERT OR IGNORE INTO office_grant_events VALUES (?,?,?,?,?,?,?)",acl["events"])
    return {"documents":len(catalog["circulars"]),"clauses":len(catalog["clauses"]),"grants":len(acl["grants"])}



def demo(conn):
    clock=1_800_000_000
    opened=dialog.create(conn,{"audience":"staff","at":clock},"operator")
    context={"session":opened["session"],"at":clock}
    initial=dialog.ask(conn,{**context,"question":"travel claim form"},"operator")
    follow=dialog.ask(conn,{**context,"question":"deadline?","follow_up":1,"expected_turn":1},"operator")
    revoked=grants.change(conn,{
        "department":"campus-office",
        "principal":"operator",
        "action":"revoke",
        "expected":1,
        "at":clock+10,
    },"admin")
    blocked=dialog.ask(conn,{
        **context,"question":"and approval?","follow_up":1,"expected_turn":2,"at":clock+11,
    },"operator")
    return {"first":initial,"follow_up":follow,"grant":revoked,"degraded":blocked}
