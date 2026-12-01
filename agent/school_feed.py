"""Read course mail and upcoming public campus events for the notification feed."""
import base64
from datetime import date, datetime, time, timedelta, timezone
import json
import re

from campus import search_events, ZONE
from library import crypt, plain, put, setting, stamp

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
MAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


def course_codes(names):
    codes = {}
    for name in names:
        match = re.search(r"\b([A-Z]{2,4})[ -]?(\d{3})\b",name)
        if match:
            codes.setdefault(" ".join(match.groups()),set()).add(name)
    return codes


def mail_text(part):
    if part.get("filename"): return ""
    parts = part.get("parts",[])
    if parts:
        texts = [mail_text(child) for child in sorted(parts,key=lambda p:p.get("mimeType")!="text/plain")]
        texts = [t for t in texts if t]
        if part.get("mimeType") == "multipart/alternative": return next(iter(texts),"")
        return "\n".join(texts)
    data = part.get("body",{}).get("data","")
    if not data or part.get("mimeType") not in ("text/plain","text/html"): return ""
    text = base64.urlsafe_b64decode(data+"===").decode("utf-8","replace")
    return plain(text) if part["mimeType"]=="text/html" else text


def gmail_get(session, suffix, params):
    reply = session.get(MAIL_API+suffix,params=params,timeout=20)
    if reply.status_code == 404 and suffix: return {}
    if not reply.ok:
        try:
            error = reply.json().get("error", {})
        except ValueError:
            error = {}
        entries = error.get("errors", []) + error.get("details", []) if isinstance(error, dict) else []
        reasons = {entry.get("reason") for entry in entries if isinstance(entry, dict)}
        if reasons & {"SERVICE_DISABLED", "accessNotConfigured"}:
            raise ValueError("The Gmail API is disabled for this app’s Google Cloud project. The project owner must enable Gmail API, then retry.")
        if reasons & {"ACCESS_TOKEN_SCOPE_INSUFFICIENT", "insufficientPermissions"} or reply.status_code == 401:
            raise ValueError("Gmail read permission is missing or expired. Disconnect Gmail and reconnect with read access.")
        if reasons & {"domainPolicy", "ORG_RESTRICTION_VIOLATION", "admin_policy_enforced"}:
            raise ValueError("Your Google Workspace policy blocks Gmail access for this app. Ask your school administrator to allow it.")
        if reply.status_code == 429 or reasons & {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"}:
            raise ValueError("Gmail’s request limit was reached. Retry later.")
        reason = next(iter(sorted(r for r in reasons if isinstance(r, str) and re.fullmatch(r"[A-Za-z0-9_]{1,64}", r))), "")
        raise ValueError(f"Gmail returned HTTP {reply.status_code}" + (f" ({reason})." if reason else "."))
    return reply.json()


def sync_mail(db, *, check_only=False):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    token = setting(db,"gmail_token")
    if not token: return
    creds = Credentials.from_authorized_user_info(json.loads(crypt(token,False)),[GMAIL_SCOPE])
    if check_only:
        with AuthorizedSession(creds) as session:
            gmail_get(session,"",{"maxResults":1,"fields":"resultSizeEstimate"})
        return
    codes = course_codes(r[0] for r in db.execute("SELECT DISTINCT course FROM docs"))
    terms = [f'"{variant}"' for code in codes for variant in (code,code.replace(" ",""))]
    terms += ["subject:"+s for s in ("moodle","assignment","exam","quiz","syllabus","homework","deadline","lecture","course")]
    query = "newer_than:30d -in:spam -in:trash -in:sent from:(ncsu.edu) {"+" ".join(terms)+"}"
    existing = {r[0] for r in db.execute("SELECT id FROM notice_items WHERE kind='Gmail'")}
    ids = []
    rows = []
    with AuthorizedSession(creds) as session:
        params = {"q":query,"maxResults":500}
        while True:
            page = gmail_get(session,"",params)
            ids.extend("mail-"+m["id"] for m in page.get("messages",[]))
            if not page.get("nextPageToken"): break
            params["pageToken"] = page["nextPageToken"]
        pending = [i for i in ids if i not in existing]
        for key in pending[:24]:
            message = gmail_get(session,"/"+key[5:],{"format":"full"})
            if not message: continue
            payload = message["payload"]
            subject = next((h["value"] for h in payload.get("headers",[]) if h["name"].lower()=="subject"),"")
            body = mail_text(payload).strip() or message.get("snippet","")
            if not body and not subject: continue
            flat = re.sub(r"[\s-]+","",(subject+" "+body[:1500]).upper())
            matches = [code for code in codes if code.replace(" ","") in flat]
            course = ""
            if len(matches)==1:
                names = codes[matches[0]]
                course = next(iter(names)) if len(names)==1 else matches[0]
            when = datetime.fromtimestamp(int(message["internalDate"])/1000,timezone.utc).isoformat()
            rows.append((key,"Gmail",subject[:400],course,when,body[:16000]))
    db.execute("BEGIN IMMEDIATE")
    if setting(db,"gmail_token") == token:
        db.executemany("DELETE FROM notice_items WHERE id=?",[(key,) for key in existing-set(ids)])
        db.executemany("INSERT OR REPLACE INTO notice_items VALUES (?,?,?,?,?,?)",rows)
        put(db,"gmail_sync",{"checked":stamp(),"more":len(pending)>24})


def check_mail(db, *, check_only=False):
    """Keep the grant and the latest read result separate, even after a rejected API call."""
    from google.auth.exceptions import RefreshError
    token = setting(db, "gmail_token")
    if not token: return None
    try:
        with db: sync_mail(db, check_only=check_only)
        issue = None
    except RefreshError:
        issue = "Gmail authorization could not be refreshed. Disconnect Gmail and reconnect."
    except ValueError as exc:
        issue = str(exc) if type(exc) is ValueError and len(str(exc)) < 260 else "Gmail sync failed. Retry."
    except Exception:
        issue = "Gmail could not be reached. Check your connection and retry."
    with db:
        db.execute("BEGIN IMMEDIATE")
        if setting(db, "gmail_token") == token:
            put(db, "gmail_issue", issue)
    return issue


def cached_course_mail(db, course, start, end, query):
    """Search the local course mail cache by America/New_York calendar dates."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if not 0 <= (last-first).days <= 30:
        raise ValueError("Select a mail date range of up to 31 days.")
    if not setting(db,"gmail_token"):
        return {"status":"not_connected","items":[]}
    issue = setting(db,"gmail_issue")
    if issue:
        return {"status":"sync_error","message":issue,"items":[]}
    sync = setting(db,"gmail_sync")
    if not sync:
        return {"status":"awaiting_sync","items":[]}

    lower = datetime.combine(first,time.min,ZONE).astimezone(timezone.utc)
    upper = datetime.combine(last+timedelta(days=1),time.min,ZONE).astimezone(timezone.utc)
    terms = query.casefold().split()
    rows = db.execute("""SELECT id,course,title,kind,published,body FROM notice_items
                         WHERE kind='Gmail' AND published>=? AND published<?
                         AND (?='' OR course=? COLLATE NOCASE)
                         ORDER BY published DESC,id""",
                      (lower.isoformat(),upper.isoformat(),course,course))
    count, items = 0, []
    for row in rows:
        searchable = " ".join(row[key] for key in ("course","title","body")).casefold()
        if not all(term in searchable for term in terms):
            continue
        count += 1
        if len(items)<20:
            item = dict(row)
            item["text"] = item.pop("body")[:1200]
            items.append(item)
    return {"status":"ok","items":items,"total":count,"moreSyncPending":sync["more"],
            "lastSync":sync["checked"],"retentionDays":30}


def sync_events(db):
    now = datetime.now(ZONE)
    last = setting(db,"notice_campus_checked")
    if last and (now-datetime.fromisoformat(last)).total_seconds()<3600: return
    events = search_events("",now.date().isoformat(),(now.date()+timedelta(days=7)).isoformat())
    db.execute("DELETE FROM notice_items WHERE kind='Campus'")
    for event in events:
        if datetime.fromisoformat(event["end"]) <= now: continue
        body = "\n".join(str(event[k]) for k in ("title","start","end","location","organization","url"))
        if event.get("description"): body += "\n"+plain(event["description"])[:2500]
        db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",
                   ("campus-"+event["id"],"Campus",event["title"],"",event["start"],body))
    put(db,"notice_campus_checked",now.isoformat())
