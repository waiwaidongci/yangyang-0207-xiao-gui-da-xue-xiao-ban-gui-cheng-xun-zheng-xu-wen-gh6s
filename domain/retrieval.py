"""Retrieve current, authorized clauses using dependency-free lexical relevance."""
from collections import Counter
from hashlib import sha256
import re
import unicodedata

from domain import archive, grants
from domain.fields import integer, one_of, stamp, text


WORD_GROUPS = re.compile(r"[㐀-鿿]+|[a-z0-9]+")
STOP_WORDS = frozenset(("a","an","and","the","is","do","to","when","what","how","it","for","i"))


def tokens(value):
    normalized = unicodedata.normalize("NFKC",value).casefold()
    result = []
    for word in WORD_GROUPS.findall(normalized):
        if word in STOP_WORDS:
            continue
        if '㐀' <= word[0] <= '鿿' and len(word)>1:
            result.extend(word[index:index+2] for index in range(len(word)-1))
        else:
            result.append(word)
    return result


def visible_clauses(conn, role, clock, locale, audience, department=None):
    for header in conn.execute("SELECT * FROM circulars ORDER BY code"):
        if department and department != header["department"]:
            continue
        mark = grants.marker(conn,header,role,clock)
        if not mark:
            continue
        value = archive.active(conn,header["code"],clock)
        if value is None:
            continue
        rows = conn.execute(
            """SELECT * FROM clauses WHERE code=? AND version=? AND locale=?
            AND audience IN ('all',?) ORDER BY number""",
            (header["code"],value["version"],locale,audience),
        )
        for clause in rows:
            yield dict(clause),header,mark


def weighted(clause, query):
    heading = Counter(tokens(clause["subject"]))
    content = Counter(tokens(clause["statement"]))
    evidence = []
    for term in sorted(query):
        weight = 4 * min(heading[term],1) + min(content[term],2)
        if weight:
            evidence.append((term,weight))
    return sum(weight for _,weight in evidence),[term for term,_ in evidence]


def search(conn, body, role):
    question = text(body,"question",maximum=360)
    locale = one_of(body,"locale",("zh","en"),default="en")
    audience = one_of(body,"audience",("staff","student"),default="staff")
    department = text(body,"department") if "department" in body else None
    clock = stamp(body)
    limit = integer(body,"limit",minimum=1,maximum=10,default=5)
    query = set(tokens(question))
    hits = []
    if query:
        for clause,header,mark in visible_clauses(conn,role,clock,locale,audience,department):
            score,terms = weighted(clause,query)
            if score:
                hits.append({
                    **clause,
                    "weight":score,
                    "matches":terms,
                    "department":header["department"],
                    "title":header["title"],
                    "grant_marker":mark,
                })
    hits.sort(key=lambda row:(-row["weight"],row["code"],row["number"]))
    chosen = hits[:limit]
    state = "matched" if chosen else "no_evidence" if query else "unreadable_question"
    token = sha256(repr((role,clock,locale,audience,department,question,limit)).encode()).hexdigest()[:24]
    conn.execute(
        """INSERT INTO search_runs VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(token) DO UPDATE SET hit_count=excluded.hit_count,state=excluded.state""",
        (token,role,clock,locale,audience,len(chosen),state),
    )
    return {"token":token,"state":state,"hits":chosen,"as_of":clock,"locale":locale,"audience":audience}


def run_history(conn,body,role):
    clock = stamp(body)
    limit = integer(body,"limit",minimum=1,maximum=100,default=12)
    items = conn.execute(
        """SELECT token,searched,locale,audience,hit_count,state
        FROM search_runs WHERE principal=? AND searched<=?
        ORDER BY searched DESC,token LIMIT ?""",
        (role,clock,limit),
    )
    return {"as_of":clock,"items":[dict(row) for row in items]}


def coverage(conn,body,role):
    clock=stamp(body)
    locale=one_of(body,"locale",("zh","en"),default="en")
    audience=one_of(body,"audience",("staff","student"),default="staff")
    by_department = Counter(
        header["department"]
        for _,header,_ in visible_clauses(conn,role,clock,locale,audience)
    )
    return {
        "as_of":clock,
        "locale":locale,
        "audience":audience,
        "by_department":dict(sorted(by_department.items())),
    }



def suggestions(conn,body,role):
    term=text(body,"prefix",maximum=80)
    normalized=unicodedata.normalize("NFKC",term).casefold()
    if not tokens(normalized):
        return {"prefix":term,"suggestions":[]}
    clock=stamp(body)
    locale=one_of(body,"locale",("zh","en"),default="en")
    audience=one_of(body,"audience",("staff","student"),default="staff")
    occurrences=Counter()
    for clause,_,_ in visible_clauses(conn,role,clock,locale,audience):
        topic=clause["subject"]
        if unicodedata.normalize("NFKC",topic).casefold().startswith(normalized):
            occurrences[topic]+=1
    return {"prefix":term,"suggestions":[
        {"topic":topic,"clauses":count}
        for topic,count in sorted(occurrences.items(),key=lambda pair:(-pair[1],pair[0]))[:10]
    ]}


def language_options(conn,body,role):
    clock=stamp(body)
    audience=one_of(body,"audience",("staff","student"),default="staff")
    locales=[]
    for locale in ("en","zh"):
        selected=list(visible_clauses(conn,role,clock,locale,audience))
        if selected:
            locales.append({
                "locale":locale,
                "clauses":len(selected),
                "circulars":len({clause["code"] for clause,_,_ in selected}),
            })
    return {"audience":audience,"at":clock,"options":locales}
