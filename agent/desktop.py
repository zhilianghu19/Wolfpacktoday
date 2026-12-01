"""One JSON request on stdin. The host launches this program without a shell."""
import base64
import json
import os
import sys
from functools import partial
from pathlib import Path
from course_agent import base_url, notice_changes, classify_calendar, completion_client, fingerprint, important_date_quotes, run_agent
import chatgpt_provider
from course_agent import review_duplicates
from campus import search_events
from notifications import feed, summarize
from school_feed import GMAIL_SCOPE, cached_course_mail, check_mail, sync_events
from connections import GOOGLE_READ_SCOPE, authorize_google, read_google, save_calendar_event, add_source, connect_google, refresh, write_google
from library import active_provider, approve, assistant_sources, crypt, database, extract, library, put, revision, save_doc, setting, snapshot, stage

def handle(db, op, p):
    if op=="campus_search": return search_events(p.get("query",""),p["start"],p["end"])
    if op=="state": return snapshot(db)
    if op=="notice_feed": return feed(db)
    if op=="read_notice":
        if p["id"].startswith(("mail-","campus-")):
            row=db.execute("SELECT body FROM notice_items WHERE id=?",(p["id"],)).fetchone()
        else:
            row=db.execute("SELECT text FROM docs WHERE id=?",(p["id"],)).fetchone()
        return {"text":row[0] if row else ""}
    if op=="collect_notifications":
        mail_issue = check_mail(db)
        issues=[mail_issue] if mail_issue else []
        try:
            with db: sync_events(db)
        except Exception as exc:
            issues.append(str(exc) if type(exc) is ValueError else "Campus events sync failed. Please retry.")
        return {**feed(db),"issues":issues,"gmailIssue":setting(db,"gmail_issue")}
    if op=="chatgpt_login":
        chatgpt_provider.login()
        put(db,"provider","chatgpt")
        put(db,"configured",True)
    elif op=="chatgpt_logout":
        chatgpt_provider.logout()
        if active_provider(db) == "chatgpt":
            put(db,"configured",False)
    elif op=="configure_claude":
        key = p.get("key","").strip()
        if key:
            put(db,"claude_key",crypt(key,True))
        elif not setting(db,"claude_key"):
            raise ValueError("Enter your Anthropic API key.")
        put(db,"provider","claude")
        put(db,"configured",True)
    elif op=="clear_claude":
        selected = active_provider(db) == "claude"
        put(db,"claude_key",None)
        if selected:
            put(db,"configured",False)
    elif op=="configure":
        url=base_url(p["base"])
        name=p["model"].strip()
        if not name or len(name)>150: raise ValueError("Enter a model ID.")
        key=p.get("key","").strip()
        same=url==setting(db,"base")
        local = url.startswith(("http://localhost:","http://127.0.0.1:","http://[::1]:"))
        if not key and not (same and setting(db,"key")) and not local:
            raise ValueError("Enter an API key for the hosted model.")
        if key: put(db,"key",crypt(key,True))
        elif not same: put(db,"key",None)
        put(db,"provider","api")
        for k,v in [("model",name),("base",url),("configured",True)]: put(db,k,v)
    elif op=="clear_key":
        selected = active_provider(db) == "api"
        for field in ("key","base","model"):
            put(db,field,None)
        if selected:
            put(db,"configured",False)
    elif op=="import":
        text=p.get("text","")
        if p.get("file"):
            text=extract(p["name"],base64.b64decode(p["file"],validate=True))
        save_doc(db,p["course"],p["title"],p["kind"],p["published"],text)
    elif op=="read":
        row=db.execute("SELECT text FROM docs WHERE id=?",(p["id"],)).fetchone()
        return {"text":row[0] if row else ""}
    elif op=="remove_doc": db.execute("DELETE FROM docs WHERE id=?",(p["id"],))
    elif op=="add_source": add_source(db,p)
    elif op=="remove_source":
        db.execute("DELETE FROM work WHERE origin=?",(p["id"],))
        db.execute("DELETE FROM sources WHERE id=?",(p["id"],))
        db.execute("DELETE FROM docs WHERE origin=?",(p["id"],))
    elif op=="sync": return {"changed":refresh(db),**snapshot(db)}
    elif op=="google_event_save": return save_calendar_event(db,p)
    elif op=="google_read_sync": return read_google(db)
    elif op=="google_read_disconnect": put(db,"google_read_token",None)
    elif op=="gmail_disconnect":
        clear_mail(db)
    elif op=="gmail_check":
        check_mail(db,check_only=True)
    elif op in ("google_read_connect","google_connect","gmail_connect"):
        config=p.get("client","").strip()
        if not config:
            saved=setting(db,"google_client")
            if saved: config=crypt(saved,False)
            else:
                shipped=Path(sys.executable).parent/"google-oauth-desktop.json"
                if not shipped.is_file(): raise ValueError("Google sign-in is not enabled for this release.")
                config=shipped.read_text(encoding="utf-8-sig")
        if op=="gmail_connect":
            creds=authorize_google(json.loads(config),GMAIL_SCOPE)
            with db:
                clear_mail(db)
                put(db,"gmail_token",crypt(creds.to_json(),True))
                put(db,"gmail_issue","Gmail access is awaiting verification.")
                put(db,"google_client",crypt(config,True))
            check_mail(db,check_only=True)
        elif op=="google_read_connect":
            creds=authorize_google(json.loads(config),GOOGLE_READ_SCOPE)
            put(db,"google_read_token",crypt(creds.to_json(),True))
        else:
            connect_google(db,json.loads(config))
        put(db,"google_client",crypt(config,True))
    elif op=="google_disconnect":
        put(db,"google_token",None)
    elif op in ("ask", "classify_calendar", "review_notice", "review_moodle_dates","summarize_notifications","review_duplicates"):
        provider = active_provider(db)
        if provider is None: raise ValueError("Choose and connect a model first.")
        docs=(assistant_sources if op=="ask" else library)(db,p.get("course",""))
        if provider == "chatgpt":
            model = chatgpt_provider.chatgpt_client(use_tools=op=="ask")
        elif provider == "claude":
            model = completion_client("https://api.anthropic.com/v1","claude-sonnet-5-5",
                                      crypt(setting(db,"claude_key"),False), use_tools=op=="ask")
        else:
            key=setting(db,"key")
            model=completion_client(setting(db,"base"),setting(db,"model"),crypt(key,False) if key else "", use_tools=op=="ask")
        if op=="review_duplicates":
            return review_duplicates(p["pairs"],model)
        if op=="summarize_notifications":
            label={"chatgpt":"ChatGPT via Codex","claude":"claude-sonnet-5-5"}.get(provider,setting(db,"model"))
            summarize(db,model,"Chinese" if p.get("lang")=="zh" else "English",label)
            return feed(db)
        if op=="review_moodle_dates":
            state = snapshot(db)
            pending = {d["id"]:d["version"] for d in state["docs"] if d["sourceKind"] in ("moodle","rss")
                       and d["kind"] in ("announcement","syllabus","event") and "dateQuotes" not in d}
            batch = [doc for doc in docs if doc["id"] in pending and pending[doc["id"]] ==
                     fingerprint(doc["text"],doc["title"],doc["course"],doc["published"])][:4]
            if batch:
                quotes = important_date_quotes(batch,model)
                db.execute("BEGIN IMMEDIATE")
                for doc in batch:
                    row = db.execute("SELECT text,title,course,published FROM docs WHERE id=?", (doc["id"],)).fetchone()
                    if row and fingerprint(*row) == pending[doc["id"]]:
                        db.execute("INSERT OR REPLACE INTO moodle_dates VALUES (?,?,?)",
                                   (doc["id"],pending[doc["id"]],json.dumps(quotes[doc["id"]],ensure_ascii=False)))
            return snapshot(db)
        if op=="review_notice":
            doc=next((d for d in docs if d["id"]==p["id"] and d["kind"]=="announcement"),None)
            return notice_changes(doc,model) if doc else []
        if op=="classify_calendar":
            return classify_calendar(p["entries"],docs,model)
        versions={c:revision(db,c) for c in {d["course"] for d in docs}}
        result=run_agent(p["question"],docs,p.get("agenda",[]),model,history=p.get("history",[]),
                         tasks=p.get("tasks",[]),language=p.get("lang","en"),
                         read_mail=partial(cached_course_mail,db,p.get("course","")))
        if not result["proposals"]:
            return result
        db.execute("BEGIN IMMEDIATE")
        for item in result["proposals"]:
            if versions.get(item["course"])!=revision(db,item["course"]):
                raise ValueError("New course information arrived. Ask again to review it.")
        result["proposals"]=stage(db,result["proposals"])
        return result
    elif op=="confirm":
        target=p.get("target")
        if target not in ("local","google"): raise ValueError("Select a calendar destination.")
        item=approve(db,p["token"],(lambda i:write_google(db,i)) if target=="google" else None)
        return {"item":item,"target":target}
    else: raise ValueError("Unknown request.")
    return snapshot(db)

def clear_mail(db):
    db.execute("""DELETE FROM notice_groups WHERE EXISTS
                   (SELECT 1 FROM json_each(notice_groups.members) WHERE key LIKE 'mail-%')""")
    db.execute("DELETE FROM notice_items WHERE kind='Gmail'")
    put(db,"gmail_token",None)
    put(db,"gmail_issue",None)
    put(db,"gmail_sync",None)

def main():
    try:
        request=json.loads(sys.stdin.buffer.read(14_000_001).decode("utf-8-sig"))
        root=Path(os.environ["LOCALAPPDATA"])/"WolfpackToday"
        with database(root) as db:
            result=handle(db,request["op"],request.get("p",{}))
        reply={"ok":True,"data":result}
    except (ValueError,KeyError,TimeoutError) as exc:
        # External parser/OAuth errors may contain a URL or input bytes.
        message=str(exc)
        if len(message)>260 or "://" in message or "token=" in message:
            message="Request failed. Check the source, authorization or model settings."
        reply={"ok":False,"error":message}
    except Exception as exc:
        reply={"ok":False,"error":type(exc).__name__+". Check the connection or file, then retry."}
    sys.stdout.buffer.write(json.dumps(reply,ensure_ascii=False).encode("utf-8"))

if __name__=="__main__": main()

