"""Local source library and Windows-user-encrypted connection settings."""
import base64
import ctypes
import io
import json
import os
import re
import sqlite3
import sys
import zipfile
from ctypes import wintypes
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from defusedxml import ElementTree as ET
from course_agent import fingerprint

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def database(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder/"assistant.db", timeout=25)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,course TEXT,title TEXT,kind TEXT,published TEXT,text TEXT,origin TEXT);
      CREATE TABLE IF NOT EXISTS work(id TEXT PRIMARY KEY,origin TEXT,item TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,item TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS pending(id TEXT PRIMARY KEY,item TEXT NOT NULL,revision TEXT NOT NULL,old TEXT);
      CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,course TEXT,kind TEXT,secret TEXT,status TEXT,checked TEXT);
      CREATE TABLE IF NOT EXISTS moodle_dates(doc TEXT PRIMARY KEY REFERENCES docs(id) ON DELETE CASCADE,
                                             version TEXT NOT NULL, quotes TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS notice_items(id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
                                             course TEXT NOT NULL, published TEXT NOT NULL, body TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS notice_groups(id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
                                              members TEXT NOT NULL);
    """)
    return db

def setting(db,key,default=None):
    row = db.execute("SELECT v FROM settings WHERE k=?",(key,)).fetchone()
    return json.loads(row[0]) if row else default

def put(db,key,value):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(key,json.dumps(value)))

class Blob(ctypes.Structure):
    _fields_ = [("length",wintypes.DWORD),("pointer",ctypes.c_void_p)]

def crypt(value, encrypt):
    data = value.encode() if encrypt else base64.b64decode(value)
    buf = ctypes.create_string_buffer(data)
    src = Blob(len(data),ctypes.cast(buf,ctypes.c_void_p))
    dst = Blob()
    api = ctypes.windll.crypt32
    func = api.CryptProtectData if encrypt else api.CryptUnprotectData
    if not func(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise ValueError("Windows could not access the saved credential.")
    try:
        raw = ctypes.string_at(dst.pointer,dst.length)
        return base64.b64encode(raw).decode() if encrypt else raw.decode()
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.pointer))

class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"): self.skip += 1
        if tag in ("br","p","div","li","tr"): self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style"): self.skip = max(0,self.skip-1)
        if tag in ("p","li","div"): self.parts.append("\n")
    def handle_data(self,text):
        if not self.skip: self.parts.append(text)

def plain(text):
    parser = PlainHTML()
    parser.feed(text)
    return "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())

def extract(filename, raw):
    if len(raw)>8_000_000:
        raise ValueError("Choose a file under 8 MB.")
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(raw))
        if len(pdf.pages)>160: raise ValueError("Select a PDF of up to 160 pages.")
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    elif ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as doc:
            if doc.getinfo("word/document.xml").file_size > 8_000_000: raise ValueError("Document is too large.")
            root = ET.fromstring(doc.read("word/document.xml"))
            ns = {"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            text = "\n".join("".join(n.text or "" for n in p.findall(".//w:t",ns)) for p in root.findall(".//w:p",ns))
    elif ext == ".eml":
        mail = BytesParser(policy=policy.default).parsebytes(raw)
        part = mail.get_body(preferencelist=("plain","html"))
        content = part.get_content() if part else ""
        text = str(mail.get("subject",""))+"\n"+(plain(content) if part and part.get_content_subtype()=="html" else content)
    elif ext in (".txt",".md"):
        text = raw.decode("utf-8-sig")
    else: raise ValueError("Choose PDF, DOCX, TXT, Markdown or EML.")
    if not text.strip(): raise ValueError("This file has no readable text. For scans, paste OCR text.")
    return text

def save_doc(db, course, title, kind, published, text, origin="manual", identity=None):
    course,title,text = course.strip(),title.strip(),text.strip()
    if not course or not title or not text: raise ValueError("Enter a course, title and readable text.")
    if len(text)>250000 or len(title)>240 or len(course)>100: raise ValueError("Source exceeds the library size limit.")
    if kind not in ("syllabus","announcement","assignment","event"): raise ValueError("Unknown source type.")
    datetime.fromisoformat(published.replace("Z","+00:00"))
    key = "D"+fingerprint(course.casefold(),origin,identity or title.casefold())[:14]
    old = db.execute("SELECT text,title,published FROM docs WHERE id=?",(key,)).fetchone()
    changed = not old or tuple(old)!=(text,title,published)
    if changed: db.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?,?,?,?)",(key,course,title,kind,published,text,origin))
    return key, changed

def library(db, course=""):
    return [dict(r) for r in db.execute("SELECT * FROM docs WHERE (?='' OR course=? COLLATE NOCASE) ORDER BY published DESC,id",(course,course))]

def assistant_sources(db, course=""):
    notices = db.execute("""SELECT id,course,title,kind,published,body AS text FROM notice_items
                            WHERE (?='' OR course=? COLLATE NOCASE) ORDER BY published DESC,id""",(course,course))
    return library(db,course) + [dict(r) for r in notices]

def active_provider(db):
    if not setting(db,"configured",False):
        return None
    provider = setting(db,"provider","api")
    if provider == "api" and setting(db,"base") and setting(db,"model"):
        return provider
    if provider == "chatgpt" or (provider == "claude" and setting(db,"claude_key")):
        return provider
    return None


def snapshot(db):
    docs = []
    for row in db.execute("""SELECT d.id,d.course,d.title,d.kind,d.published,d.text,s.kind AS sourceKind,
                                    m.version AS reviewed,m.quotes
                             FROM docs d LEFT JOIN sources s ON s.id=d.origin LEFT JOIN moodle_dates m ON m.doc=d.id
                             ORDER BY d.published DESC,d.id"""):
        doc = dict(row)
        doc["version"] = fingerprint(doc.pop("text"),doc["title"],doc["course"],doc["published"])
        reviewed, quotes = doc.pop("reviewed"), doc.pop("quotes")
        if reviewed == doc["version"]: doc["dateQuotes"] = json.loads(quotes)
        docs.append(doc)
    provider = active_provider(db)
    return { "libraryVersion":fingerprint(*(d["version"] for d in docs)),
             "provider":provider, "docs":docs,
             "hasClaudeKey":bool(setting(db,"claude_key")), "hasCustomKey":bool(setting(db,"key")),
             "sources":[dict(r) | {"partial":r["status"]!="OK" and r["status"]==setting(db,"sync-status-"+r["id"])}
                        for r in db.execute("SELECT id,course,kind,status,checked FROM sources ORDER BY course")],
             "work":[json.loads(r[0]) for r in db.execute("SELECT item FROM work")],
             "plans":[json.loads(r[0]) for r in db.execute("SELECT item FROM plans")],
             "model":setting(db,"model") or "", "base":setting(db,"base") or "",
             "googleGroup":"google-"+fingerprint(setting(db,"google_calendar"))[:24] if setting(db,"google_token") and setting(db,"google_calendar") else None,
             "googleRead":bool(setting(db,"google_read_token")), "gmail":bool(setting(db,"gmail_token")),
             "gmailIssue":setting(db,"gmail_issue"),
             "googleClient":bool(setting(db,"google_client")) or (Path(sys.executable).parent/"google-oauth-desktop.json").is_file(),
             "configured":provider is not None, "google":bool(setting(db,"google_token")) }

def revision(db, course):
    return fingerprint(*(d["id"]+d["published"]+d["title"]+d["text"] for d in assistant_sources(db,course)))

def stage(db, items):
    previews=[]
    for item in items:
        old = db.execute("SELECT item FROM plans WHERE id=?",(item["id"],)).fetchone()
        prior = old[0] if old else None
        raw = json.dumps(item,sort_keys=True)
        rev = revision(db,item["course"])
        token = fingerprint(raw,rev,prior or "")
        db.execute("INSERT OR REPLACE INTO pending VALUES (?,?,?,?)",(token,raw,rev,prior))
        old_due=json.loads(prior)["due"] if prior else None
        if old_due is None:
            matches=[w for w in (json.loads(r[0]) for r in db.execute("SELECT item FROM work"))
                     if (w["title"].casefold(),w["course"].casefold())==(item["title"].casefold(),item["course"].casefold())]
            if len(matches)==1: old_due=matches[0]["due"]
        previews.append(item | {"token":token,"old_due":old_due})
    return previews

def approve(db, token, google_write=None):
    # Serialize double clicks and reject previews that predate a new course notice.
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT * FROM pending WHERE id=?",(token,)).fetchone()
    if not row: raise ValueError("This preview has expired. Ask again.")
    item = json.loads(row["item"])
    current = db.execute("SELECT item FROM plans WHERE id=?",(item["id"],)).fetchone()
    if row["revision"]!=revision(db,item["course"]) or (current[0] if current else None)!=row["old"]:
        raise ValueError("The course or saved deadline changed. Generate a fresh preview.")
    if google_write:
        google_write(item)
    db.execute("INSERT OR REPLACE INTO plans VALUES (?,?)",(item["id"],row["item"]))
    db.execute("DELETE FROM pending WHERE id=?",(token,))
    return item

