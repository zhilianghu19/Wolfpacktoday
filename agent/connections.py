import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, quote

import requests
from defusedxml import ElementTree as ET

from course_agent import ZONE, fingerprint
from library import extract, crypt, plain, put, save_doc, setting, stamp

def school_url(url):
    u = urlsplit(url.strip())
    if (u.scheme!="https" or not (u.hostname or "").endswith(".ncsu.edu")
            or u.username or u.password or u.port not in (443,None)):
        raise ValueError("Enter an HTTPS URL on an NC State host.")
    return u

def download(method,url,**kwargs):
    try:
        with requests.request(method,url,allow_redirects=False,timeout=(6,18),stream=True,**kwargs) as reply:
            if reply.status_code!=200: raise ValueError(f"School server returned HTTP {reply.status_code}. Check the subscription or access permissions.")
            data=bytearray()
            for chunk in reply.iter_content(65536):
                data.extend(chunk)
                if len(data)>8_000_000: raise ValueError("School response exceeded 8 MB.")
            return bytes(data)
    except requests.RequestException:
        raise ValueError("Could not reach the school server. Check the network.") from None

def rss_docs(url,course):
    school_url(url)
    root=ET.fromstring(download("GET",url))
    if root.tag.split("}")[-1] not in ("rss","feed","RDF"):
        raise ValueError("Use an RSS or Atom subscription from the announcements forum.")
    docs=[]
    for entry in [n for n in root.iter() if n.tag.split("}")[-1] in ("entry","item")]:
        def field(*names):
            for name in names:
                element=entry.find("{*}"+name)
                if element is not None and element.text: return element.text.strip()
            return ""
        title=field("title")
        body=plain(field("encoded","content","description","summary"))
        published=field("updated","pubDate","published","date")
        if not title or not body: continue
        try:
            when=datetime.fromisoformat(published.replace("Z","+00:00"))
        except ValueError:
            try: when=parsedate_to_datetime(published)
            except (TypeError,ValueError): when=None
        # An undated feed item must not gain priority every time it is polled.
        day=(when.astimezone(ZONE).isoformat() if when else "1970-01-01")
        docs.append((course,title,"announcement",day,body,field("guid","id","link") or title))
    return docs

def moodle_docs(db,sid,base,token):
    u=school_url(base)
    if u.query or u.fragment: raise ValueError("Enter the Moodle site root, without query parameters.")
    rest=base.rstrip("/")+"/webservice/rest/server.php"
    def api(name,**args):
        raw=download("POST",rest,data={"wstoken":token,"wsfunction":name,"moodlewsrestformat":"json",**args})
        try: value=json.loads(raw)
        except ValueError: raise ValueError("Moodle returned a login page. Check the site root.") from None
        if isinstance(value,dict) and ("exception" in value or "errorcode" in value):
            raise ValueError("Moodle denied "+name+". Check mobile web-service permissions.")
        return value
    info=api("core_webservice_get_site_info")
    account=fingerprint(u.hostname,str(info["userid"]))
    if setting(db,"account-"+sid)!=account:
        db.execute("DELETE FROM docs WHERE origin=?",(sid,))
        db.execute("DELETE FROM work WHERE origin=?",(sid,))
    put(db,"account-"+sid,account)
    available={f["name"] for f in info.get("functions",[])}
    courses=api("core_enrol_get_users_courses",userid=info["userid"])
    names={c["id"]:c.get("shortname") or c["fullname"] for c in courses}
    docs=[]
    def iso(epoch): return datetime.fromtimestamp(epoch,ZONE).isoformat()
    issues=[]
    date_resource = re.compile(r"important dates|key dates|exam schedule|course schedule|academic calendar|重要日期|考试安排",re.I)
    enabled=False
    if {"mod_forum_get_forums_by_courses","mod_forum_get_forum_discussions"}<=available:
        enabled=True
        for forum in api("mod_forum_get_forums_by_courses"):
            if forum.get("type")!="news" or forum["course"] not in names: continue
            try:
                rows=api("mod_forum_get_forum_discussions",forumid=forum["id"],page=0,perpage=40)
            except ValueError:
                issues.append("A course forum was unavailable.")
                continue
            for d in rows.get("discussions",[]):
                body=plain(d.get("message",""))
                if body:
                    docs.append((names[forum["course"]],d["name"],"announcement",iso(d.get("timemodified") or d["created"]),body,"forum-"+str(d["id"])))
    if "core_course_get_contents" in available:
        now=datetime.now(timezone.utc).timestamp()
        for c in courses:
            if c.get("enddate") and c["enddate"]<now-86400: continue
            if c.get("startdate",0)>now+45*86400: continue
            try: sections=api("core_course_get_contents",courseid=c["id"])
            except ValueError:
                issues.append("Some course resources were unavailable.")
                continue
            for section in sections:
                section_title = section.get("name","")
                summary = plain(section.get("summary") or "")
                if date_resource.search(section_title) and summary:
                    docs.append((names[c["id"]],section_title,"event",iso(section.get("timemodified") or 0),
                                 summary,"section-"+str(section["id"])))
                for module in section.get("modules",[]):
                    module_title = module.get("name","")
                    description = plain(module.get("description") or "")
                    if date_resource.search(module_title) and description:
                        docs.append((names[c["id"]],module_title,"event",iso(module.get("timemodified") or 0),
                                     description,"module-"+str(module["id"])))
                    for f in module.get("contents",[]):
                        name=f.get("filename","")
                        label=module_title+" "+name
                        syllabus=bool(re.search(r"syllab|course outline|课程大纲",label,re.I))
                        if not syllabus and not date_resource.search(label): continue
                        if not name.lower().endswith((".pdf",".txt",".docx",".md")): continue
                        url=f.get("fileurl","")
                        parsed=urlsplit(url)
                        if (parsed.scheme,parsed.netloc)!=(u.scheme,u.netloc) or "/webservice/pluginfile.php/" not in parsed.path: continue
                        identity="file-"+str(module["id"])+"-"+name
                        when=iso(f.get("timemodified") or 0)
                        course=names[c["id"]]
                        key="D"+fingerprint(course.casefold(),sid,identity)[:14]
                        cached=db.execute("SELECT published FROM docs WHERE id=?",(key,)).fetchone()
                        if cached and cached[0]==when: continue
                        try:
                            text=extract(name,download("GET",url,params={"token":token}))
                        except Exception:
                            # One scanned or inaccessible resource must not block announcements.
                            continue
                        docs.append((course,name,"syllabus" if syllabus else "event",when,text,identity))
    if "mod_page_get_pages_by_courses" in available:
        try:
            pages = api("mod_page_get_pages_by_courses")
            for page in pages.get("pages",[]):
                if page.get("course") not in names or not date_resource.search(page.get("name","")): continue
                content = plain(page.get("content") or "")
                if content:
                    identity = "module-"+str(page["coursemodule"])
                    docs = [doc for doc in docs if doc[-1] != identity]
                    docs.append((names[page["course"]],page["name"],"event",iso(page.get("timemodified") or 0),
                                 content,identity))
        except ValueError:
            issues.append("Some course date pages were unavailable.")
    if "mod_assign_get_assignments" in available:
        enabled=True
        assignments=api("mod_assign_get_assignments")
        partial=bool(assignments.get("warnings"))
        put(db,"partial-work-"+sid,partial)
        if partial: issues.append("Some assignments were unavailable. Cached tasks retained.")
        fresh_work=[]
        for course in assignments.get("courses",[]):
            for a in course.get("assignments",[]):
                due=a.get("duedate")
                submitted=None
                grade=""
                course_name=names.get(course["id"]) or course.get("fullname","Moodle")
                work_id=fingerprint(sid,str(a["id"]))[:24]
                if "mod_assign_get_submission_status" in available and due and abs(due-datetime.now(timezone.utc).timestamp())<60*86400:
                    try:
                        status=api("mod_assign_get_submission_status",assignid=a["id"])
                        attempt=status.get("lastattempt") or {}
                        submission=attempt.get("submission") or attempt.get("teamsubmission") or {}
                        if "status" in submission: submitted=submission["status"]=="submitted"
                        due=attempt.get("extensionduedate") or due
                        grade=plain(str((status.get("feedback") or {}).get("gradefordisplay") or ""))
                    except ValueError:
                        pass
                previous=db.execute("SELECT item FROM work WHERE id=?",(work_id,)).fetchone()
                if previous and submitted is None:
                    old=json.loads(previous[0]);submitted=old.get("submitted");grade=grade or old.get("grade","")
                work={"id":work_id,"course":course_name,"title":a["name"],"due":iso(due) if due else None,
                      "submitted":submitted,"grade":grade,"url":base.rstrip("/")+"/mod/assign/view.php?id="+str(a["cmid"])}
                fresh_work.append((work_id,sid,json.dumps(work)))
                body=a["name"]+" — "+("Course due date: "+iso(due) if due else "Course due date unannounced.")+"\n"+plain(a.get("intro",""))
                docs.append((names.get(course["id"],course["fullname"]),a["name"],"assignment",iso(a.get("timemodified") or 0),body,"assign-"+str(a["id"])))
        if not partial: db.execute("DELETE FROM work WHERE origin=?",(sid,))
        db.executemany("INSERT OR REPLACE INTO work VALUES (?,?,?)",fresh_work)
    put(db,"sync-status-"+sid," ".join(dict.fromkeys(issues)) or "OK")
    if not enabled: raise ValueError("This Moodle token lacks announcement and assignment access. Use forum RSS or import an announcement.")
    return docs

def sync_source(db, sid, config, kind, course):
    rows=rss_docs(config["url"],course) if kind=="rss" else moodle_docs(db,sid,config["url"],config["token"])
    changed=[]
    for course_name,title,doc_kind,published,body,identity in rows:
        _,new=save_doc(db,course_name,title,doc_kind,published,body,sid,identity)
        if new: changed.append(title)
    if kind=="moodle" and not setting(db,"partial-work-"+sid):
        # Assignment snapshots reflect the successful response, including a withdrawn assignment.
        active={ "D"+fingerprint(c.casefold(),sid,i)[:14] for c,_,k,_,_,i in rows if k=="assignment" }
        for r in db.execute("SELECT id FROM docs WHERE origin=? AND kind='assignment'",(sid,)).fetchall():
            if r[0] not in active: db.execute("DELETE FROM docs WHERE id=?",(r[0],))
    return changed

def add_source(db,p):
    kind=p["kind"]
    if kind not in ("rss","moodle"): raise ValueError("Unknown connection.")
    url=p["url"].strip()
    u=school_url(url)
    course=p.get("course","").strip() if kind=="rss" else u.hostname
    if not course: raise ValueError("Give this forum a course name.")
    config={"url":url,"token":p.get("token","").strip()}
    sid=fingerprint(kind,course,url if kind=="moodle" else u.hostname+u.path)[:24]
    # A renewed private RSS token often changes the URL. Explicit removal is available.
    sync_source(db,sid,config,kind,course)
    db.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?)",(sid,course,kind,crypt(json.dumps(config),True),setting(db,"sync-status-"+sid,"OK"),stamp()))

def refresh(db):
    changed=[]
    for src in db.execute("SELECT * FROM sources").fetchall():
        try:
            with db:
                config=json.loads(crypt(src["secret"],False))
                titles=sync_source(db,src["id"],config,src["kind"],src["course"])
                db.execute("UPDATE sources SET status=?,checked=? WHERE id=?",(setting(db,"sync-status-"+src["id"],"OK"),stamp(),src["id"]))
            changed.extend(titles)
        except Exception as exc:
            message=str(exc) if type(exc) is ValueError and "://" not in str(exc) else "Sync failed. Previous data retained."
            with db: db.execute("UPDATE sources SET status=?,checked=? WHERE id=?",(message[:200],stamp(),src["id"]))
    return changed

GOOGLE_SCOPE="https://www.googleapis.com/auth/calendar.app.created"
GOOGLE_API="https://www.googleapis.com/calendar/v3"

GOOGLE_READ_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"

def authorize_google(client, scope):
    from google_auth_oauthlib.flow import InstalledAppFlow
    spec=client.get("installed") or {}
    client_id=spec.get("client_id","")
    if not client_id.endswith(".apps.googleusercontent.com") or not spec.get("client_secret"):
        raise ValueError("Choose the Desktop app OAuth client JSON from Google Cloud.")
    config={"installed":{"client_id":client_id,"client_secret":spec["client_secret"],
            "auth_uri":"https://accounts.google.com/o/oauth2/auth","token_uri":"https://oauth2.googleapis.com/token",
            "redirect_uris":["http://localhost"]}}
    flow=InstalledAppFlow.from_client_config(config,[scope],autogenerate_code_verifier=True)
    creds=flow.run_local_server(host="127.0.0.1",port=0,timeout_seconds=180,authorization_prompt_message=None,
                               success_message="Return to Wolfpack Today to see your connection status. You may close this window.",prompt="consent")
    if not creds.refresh_token: raise ValueError("Google did not issue offline access. Reconnect.")
    if creds.granted_scopes and scope not in creds.granted_scopes:
        raise ValueError("Gmail read permission was not granted." if scope.endswith("/gmail.readonly") else "Calendar permission was not granted.")
    return creds


def google_pages(session, path, params):
    params = dict(params)
    while True:
        reply = session.get(GOOGLE_API + path, params=params, timeout=20)
        if not reply.ok:
            if reply.status_code in (401, 403):
                raise ValueError("Google Calendar access was denied. Check your account permissions.")
            raise ValueError(f"Google Calendar returned HTTP {reply.status_code}. Try again.")
        page = reply.json()
        yield from page.get("items", [])
        token = page.get("nextPageToken")
        if not token:
            return
        params["pageToken"] = token


def google_agenda(session, now):
    query = {"singleEvents": "true", "maxResults": 2500,
             "timeMin": (now - timedelta(days=90)).isoformat(),
             "timeMax": (now + timedelta(days=366)).isoformat(),
             "fields": "nextPageToken,items(id,summary,start,end,location,status)"}
    groups = []
    for row in google_pages(session, "/users/me/calendarList", {"minAccessRole": "reader","maxResults": 250}):
        if not (row.get("primary") or row.get("selected")):
            continue
        cal_id = row["id"]
        events = []
        for event in google_pages(session, "/calendars/" + quote(cal_id, safe="") + "/events", query):
            start = event.get("start", {})
            end = event.get("end", {})
            key = "date" if "date" in start else "dateTime"
            if event.get("status") == "cancelled" or not start.get(key):
                continue
            events.append({"key":event["id"], "title":event.get("summary") or "Busy",
                           "start":start[key], "end":end.get(key), "allDay":key=="date",
                           "location":event.get("location","")})
        groups.append({"id":"google-"+fingerprint(cal_id)[:24], "name":row.get("summaryOverride") or row.get("summary","Google Calendar"), "events":events})
    return {"groups":groups, "checked":stamp()}


def read_google(db):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    from google.auth.exceptions import RefreshError
    token = setting(db, "google_read_token")
    if not token:
        raise ValueError("Sign in with Google to sync your calendar.")
    creds = Credentials.from_authorized_user_info(json.loads(crypt(token, False)), [GOOGLE_READ_SCOPE])
    try:
        with AuthorizedSession(creds) as session:
            return google_agenda(session, datetime.now(timezone.utc))
    except RefreshError:
        raise ValueError("Sign in with Google again to restore calendar access.") from None


def connect_google(db, client):
    creds = authorize_google(client, GOOGLE_SCOPE)
    from google.auth.transport.requests import AuthorizedSession
    with AuthorizedSession(creds) as session:
        response=session.get(GOOGLE_API+"/users/me/calendarList",params={"maxResults":250},timeout=18)
        # Some accounts restrict calendarList with app.created. A saved calendar can still be verified directly.
        saved=setting(db,"google_calendar","")
        calendar=None
        if saved:
            check=session.get(GOOGLE_API+"/calendars/"+quote(saved,safe=""),timeout=18)
            if check.ok: calendar=saved
        if calendar is None and response.ok:
            calendar=next((c["id"] for c in response.json().get("items",[]) if c.get("description")=="Managed deadlines by Wolfpack Today (v1)." and c.get("accessRole")=="owner"),None)
        if not calendar:
            r=session.post(GOOGLE_API+"/calendars",json={"summary":"Wolfpack Today","timeZone":"America/New_York","description":"Managed deadlines by Wolfpack Today (v1)."},timeout=18)
            if not r.ok: raise ValueError(f"Google Calendar returned HTTP {r.status_code}. Enable the Calendar API and check account access.")
            calendar=r.json()["id"]
    put(db,"google_token",crypt(creds.to_json(),True))
    put(db,"google_calendar",calendar)

def write_google(db,item,session=None):
    event_id="ab"+item["id"]
    when=item["due"]
    if "T" in when:
        start=datetime.fromisoformat(when)
        bounds={"start":{"dateTime":start.isoformat()},"end":{"dateTime":(start+timedelta(minutes=15)).isoformat()}}
    else:
        start=datetime.fromisoformat(when).date()
        bounds={"start":{"date":when},"end":{"date":(start+timedelta(days=1)).isoformat()}}
    body={**bounds,"summary":item["course"]+" · "+item["title"],"description":item["quote"]+"\n["+item["source"]+"]"}
    upsert_google_event(db, event_id, body, session=session)


def save_calendar_event(db, item, session=None):
    calendar = setting(db, "google_calendar")
    if not calendar or item.get("group") != "google-"+fingerprint(calendar)[:24]:
        raise ValueError("The connected Google calendar changed. Reopen the editor.")
    event_id = item.get("key", "")
    if not re.fullmatch(r"ac[0-9a-f]{32}", event_id):
        raise ValueError("Invalid event ID.")
    title = item["title"].strip()
    if not title:
        raise ValueError("Enter an event title.")
    all_day = item["allDay"]
    if all_day:
        from datetime import date
        start = date.fromisoformat(item["start"])
        end = date.fromisoformat(item["end"]) if item.get("end") else start + timedelta(days=1)
        field, other = "date", "dateTime"
    else:
        start = datetime.fromisoformat(item["start"])
        end = datetime.fromisoformat(item["end"])
        if start.utcoffset() is None or end.utcoffset() is None:
            raise ValueError("A timed event requires a time zone.")
        field, other = "dateTime", "date"
    if end <= start:
        raise ValueError("The event must end after it starts.")
    bounds = {"start":{field:start.isoformat()}, "end":{field:end.isoformat()}}
    body = {**bounds, "summary": title, "location":item.get("location","").strip()}
    patch_body = {**body, **{key:{**value, other:None} for key,value in bounds.items()}}
    upsert_google_event(db, event_id, body, session=session, patch_body=patch_body, edit=item.get("edit") is True)
    return {"key":event_id,"title":title,"location":body["location"], "allDay":all_day,
            "start":start.isoformat(),"end":end.isoformat()}


def upsert_google_event(db, event_id, body, *, session=None, patch_body=None, edit=False):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession
    token=setting(db,"google_token")
    if session is None and not token: raise ValueError("Connect Google Calendar write access first.")
    own=session is None
    if own: session=AuthorizedSession(Credentials.from_authorized_user_info(json.loads(crypt(token,False)),[GOOGLE_SCOPE]))
    root=GOOGLE_API+"/calendars/"+quote(setting(db,"google_calendar"),safe="")+"/events"
    try:
        reply = None if edit else session.post(root, json={"id":event_id, **body}, timeout=20)
        if reply is None or reply.status_code == 409:
            reply = session.patch(root+"/"+event_id, json=patch_body or body, timeout=20)
        if not reply.ok:
            raise ValueError(f"Google write failed (HTTP {reply.status_code}). Refresh the calendar or reconnect.")
    finally:
        if own: session.close()
