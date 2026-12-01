"""Regression tests use fictional course records and disposable storage."""
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch
from course_agent import fingerprint, supported_deadline, run_agent, search_sources
from connections import save_calendar_event, google_agenda, rss_docs, write_google, sync_source
from library import database, save_doc, library, approve, stage, put, snapshot, extract

DOCS = [
    ("DSA 495","Course syllabus","syllabus","2026-08-17","Project 2 is due on December 4, 2026 at 5:00 PM. The final presentation is December 10, 2026."),
    ("DSA 495","Project 2 extension","announcement","2026-11-23","Project 2 is now due on December 7, 2026 at 5:00 PM. This replaces the printed syllabus date."),
    ("DSA 495","Quiz 4","announcement","2026-11-24","Quiz 4 has been postponed. A new deadline will be announced later."),
    ("BUS 210","Syllabus","syllabus","2026-08-19","Project 2 is due on December 2, 2026. Submit your case report."),
    ("DSA 495","Review session","event","2026-11-22","A course review session will take place on December 3, 2026 at 1:00 PM."),
]
QUESTION = "For DSA 495, check the original Project 2 deadline against the newer announcement. Prepare the new deadline for my calendar."

def setup_demo(db):
    for row in DOCS: save_doc(db,*row)
    db.commit()

def fake_call(name,**args):
    return {"role":"assistant","content":None,"tool_calls":[{"id":"call1","type":"function","function":{"name":name,"arguments":json.dumps(args)}}]}

def fixture_agent(docs):
    def complete(messages):
        if messages[-1]["role"]=="user": return fake_call("search_sources",query="Project 2")
        result=json.loads(messages[-1]["content"])
        if isinstance(result,list):
            hit=next(d for d in result if d["title"]=="Project 2 extension")
            return fake_call("propose_deadline",title="Project 2",source=hit["id"],quote=hit["text"],date_text="December 7, 2026 at 5:00 PM")
        source=result["preview"]["source"]
        return {"role":"assistant","content":"December 7 at 5 PM ["+source+"]. Review the change."}
    return run_agent(QUESTION,docs,[],complete)

class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=database(self.tmp.name)
        setup_demo(self.db)
        self.docs=library(self.db,"DSA 495")
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_fresh_and_disconnected_models_have_no_defaults(self):
        from desktop import handle
        fresh = handle(self.db, "state", {})
        self.assertEqual((fresh["provider"], fresh["base"], fresh["model"]), (None, "", ""))
        with self.assertRaisesRegex(ValueError, "connect a model"):
            handle(self.db, "ask", {"question":"Explain my course"})
        handle(self.db, "configure", {"base":"http://127.0.0.1:8000/v1","model":"selected-model"})
        self.assertEqual(handle(self.db, "state", {})["model"], "selected-model")
        disconnected = handle(self.db, "clear_key", {})
        self.assertEqual((disconnected["provider"], disconnected["base"], disconnected["model"]), (None, "", ""))

    def test_bare_course_code_tool_finds_matching_syllabus(self):
        with self.db:
            save_doc(self.db,"PSY 400 (001)","Syllabus","syllabus","2026-08-17","Perception meets Monday at 8:30.")
            save_doc(self.db,"SOC 400","Syllabus","syllabus","2026-08-17","Sociology meets Friday at 10.")
        def complete(messages):
            if messages[-1]["role"] == "user":
                return fake_call("search_sources",query=messages[-1]["content"])
            self.assertEqual(messages[-1]["role"], "tool")
            hits = json.loads(messages[-1]["content"])
            self.assertEqual({h["course"] for h in hits}, {"PSY 400 (001)"})
            return {"role":"assistant","content":"Perception meets Monday at 8:30 ["+hits[0]["id"]+"]."}
        for query in ("psy 400", "PSY 400", "PSY400"):
            with self.subTest(query=query):
                result = run_agent(query,library(self.db),[],complete)
                self.assertIn("Perception",result["answer"])
                self.assertEqual(result["trace"][0]["tool"], "search_sources")

    def test_today_lists_calendar_and_public_events_with_exact_date(self):
        agenda = [
            {"day":"2026-11-27","start":"2026-11-27T13:00:00-05:00","title":"Office hours","allDay":False},
            {"day":"2026-11-27","start":"2026-11-27","title":"Quiz","allDay":True,"task":True},
            {"day":"2026-11-26","start":"2026-11-26","end":"2026-11-28T00:00:00-05:00","title":"Break","allDay":True},
        ]
        events = [{"id":"G123","start":"2026-11-27T15:00:00-05:00","title":"Public exhibition"}]
        def complete(messages):
            last = messages[-1]
            if last["role"] == "user":
                return fake_call("list_agenda",start="2026-11-27",end="2026-11-27")
            data = json.loads(last["content"])
            if "items" in data:
                self.assertEqual({row["title"] for row in data["items"]}, {"Office hours","Break"})
                return fake_call("search_campus_events",query="",start="2026-11-27",end="2026-11-27")
            self.assertEqual(data,events)
            return {"role":"assistant","content":"日程有 Office hours 和 Break [agenda]。校园有 Public exhibition [G123]。"}
        with patch("course_agent.search_events",return_value=events) as search:
            result = run_agent("今天有没有活动？",[],agenda,complete,today="2026-11-27")
            search.assert_called_once_with("","2026-11-27","2026-11-27")
        self.assertEqual([step["tool"] for step in result["trace"]],["list_agenda","search_campus_events"])
        self.assertEqual(result["events"],events)

    def test_plain_chat_and_missing_task_title_pass_through_model(self):
        from desktop import handle
        handle(self.db,"configure",{"base":"http://127.0.0.1:8000/v1","model":"test-model"})
        examples = {"为什么天空是蓝色的？":"因为瑞利散射。", "你能给我建立一个 task 吗？":"可以。这个任务叫什么？"}
        for question, answer in examples.items():
            with self.subTest(question=question), patch("desktop.completion_client") as client:
                model = client.return_value
                model.return_value = {"role":"assistant","content":answer}
                result = handle(self.db,"ask",{"question":question})
                self.assertEqual(result["answer"],answer)
                self.assertEqual(result["trace"],[])
                self.assertIsNone(result["taskDraft"])
                messages = model.call_args.args[0]
                self.assertEqual(messages[-1]["content"],question)
                self.assertNotIn("DSA 495",messages[0]["content"])
                model.assert_called_once()

    def test_task_tool_uses_followup_and_requires_confirmation(self):
        history = [{"role":"user","content":"我想加一个明天下午三点到期的 task。"},
                   {"role":"assistant","content":"这项任务叫什么？"}]
        def complete(messages):
            if messages[-1]["role"] == "user":
                self.assertEqual(messages[1:3],history)
                return fake_call("propose_personal_task",title="复习 PSY 400",due="2026-11-28T15:00")
            draft = json.loads(messages[-1]["content"])
            self.assertEqual(draft["status"],"awaiting_confirmation")
            return {"role":"assistant","content":"打开草稿确认即可。"}
        from desktop import handle
        handle(self.db,"configure",{"base":"http://127.0.0.1:8000/v1","model":"test-model"})
        with patch("desktop.completion_client",return_value=complete):
            result = handle(self.db,"ask",{"question":"叫复习 PSY 400","history":history})
        self.assertEqual(result["taskDraft"],{"title":"复习 PSY 400","due":"2026-11-28T15:00-05:00"})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM pending").fetchone()[0],0)

    def test_gmail_denied_then_retry_without_new_login(self):
        from desktop import handle
        from unittest.mock import Mock
        creds = Mock()
        creds.to_json.return_value = "{}"
        with patch("desktop.authorize_google", return_value=creds) as login, patch("school_feed.sync_mail", side_effect=[ValueError("Gmail API is disabled."), None]):
            state = handle(self.db,"gmail_connect",{"client":"{}"})
            self.assertTrue(state["gmail"])
            self.assertEqual(state["gmailIssue"], "Gmail API is disabled.")
            self.assertIsNone(handle(self.db,"gmail_check",{})["gmailIssue"])
            login.assert_called_once()
        self.assertFalse(handle(self.db,"gmail_disconnect",{})["gmail"])

    def test_gmail_shows_google_service_disabled_reason(self):
        from school_feed import gmail_get
        from unittest.mock import Mock
        session = Mock()
        response = session.get.return_value
        response.ok, response.status_code = False, 403
        response.json.return_value = {"error":{"details":[{"reason":"SERVICE_DISABLED"}]}}
        with self.assertRaisesRegex(ValueError, "project owner"):
            gmail_get(session, "", {})
    def test_claude_and_custom_credentials_stay_separate(self):
        from desktop import handle
        with patch("desktop.crypt", side_effect=lambda value, encrypt: value):
            with self.assertRaisesRegex(ValueError, "Anthropic API key"):
                handle(self.db, "configure_claude", {})
            handle(self.db, "configure", {"base":"https://custom.example/v1","model":"demo","key":"custom-test"})
            with self.db:
                state = handle(self.db, "configure_claude", {"key":"claude-test"})
            self.assertTrue(state["hasClaudeKey"] and state["hasCustomKey"])
            with patch("desktop.completion_client") as client:
                client.return_value.return_value = {"role":"assistant","content":"Test answer"}
                handle(self.db, "ask", {"question":"Hello"})
                client.assert_called_once_with("https://api.anthropic.com/v1","claude-sonnet-5-5","claude-test",use_tools=True)
            state = handle(self.db, "clear_key", {})
            self.assertTrue(state["configured"] and state["hasClaudeKey"])
            self.assertFalse(state["hasCustomKey"])
            state = handle(self.db, "clear_claude", {})
            self.assertFalse(state["configured"] or state["hasClaudeKey"])
    def test_cites_and_previews_without_writing(self):
        r=fixture_agent(self.docs)
        self.assertEqual([x["tool"] for x in r["trace"]],["search_sources","propose_deadline"])
        item=r["proposals"][0]
        self.assertIn(item["source"],r["answer"])
        self.assertEqual(item["due"],"2026-12-07T17:00-05:00")
        self.assertFalse(snapshot(self.db)["plans"])

    def test_moodle_date_evidence_is_scoped_cached_and_invalidated(self):
        from desktop import handle
        self.db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?)",("feed","Moodle","moodle","","OK",""))
        handle(self.db,"configure",{"base":"http://127.0.0.1:8000/v1","model":"test-model"})
        quote = "Final exam on December 14."
        doc_id,_ = save_doc(self.db,"DSA 495","Final","announcement","2026-11-20",quote,"feed","news-1")
        self.db.commit()
        with patch("desktop.completion_client") as client:
            complete = client.return_value
            complete.return_value = {"content":json.dumps({doc_id:["An invented date"]})}
            with self.assertRaisesRegex(ValueError,"verify"):
                handle(self.db,"review_moodle_dates",{})
            complete.return_value = {"content":json.dumps({doc_id:[quote]})}
            with self.db:
                state = handle(self.db,"review_moodle_dates",{})
            self.assertEqual([(d["id"],d["dateQuotes"]) for d in state["docs"] if "dateQuotes" in d],[(doc_id,[quote])])
            handle(self.db,"review_moodle_dates",{})
            self.assertEqual(complete.call_count,2)
            save_doc(self.db,"DSA 495","Final","announcement","2026-11-21","Postponed.","feed","news-1")
            self.assertNotIn("dateQuotes",next(d for d in snapshot(self.db)["docs"] if d["id"]==doc_id))

    def test_notice_summaries_merge_course_mail_and_exclude_campus_events_and_promotions(self):
        from notifications import feed, summarize, week_of, published_time
        from desktop import clear_mail
        self.db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?)",("s","School","moodle","","OK",""))
        first,_ = save_doc(self.db,"Math","Quiz moved","announcement","2026-11-23","Quiz is Tuesday.","s","1")
        self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",("campus-1","Campus","Career fair","","2026-11-25","Meet employers."))
        self.db.commit()
        def model(messages):
            payload=json.loads(messages[1]["content"])
            if payload["existing"]:
                same=next(g for g in payload["existing"] if g["title"]=="Quiz")
                cards=[{"target":same["id"],"ids":["mail-1"],"title":"Quiz","summary":"The quiz moved to Tuesday."}]
            else:
                cards=[{"ids":[first],"title":"Quiz","summary":"The quiz moved to Tuesday."}]
            self.assertIn("Math",payload["roster"])
            self.assertFalse(any(i["kind"]=="Campus" for i in payload["new"]))
            mail=bool(payload["existing"])
            return {"content":json.dumps({"cards":cards,"ignored":["promo"] if mail else [],
                                         "mailCourses":{"mail-1":"Math"} if mail else {}})}
        with self.db: summarize(self.db,model,"English","test-model")
        with self.db:
            self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",("mail-1","Gmail","Re: rescheduled quiz","","2026-11-24","Tuesday is the new quiz date."))
            self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",("promo","Gmail","Sale","Math","2026-11-24","Fundraiser mentions a course."))
        with self.db: summarize(self.db,model,"English","test-model")
        result=feed(self.db)
        self.assertEqual(result["pending"],0)
        self.assertEqual([len(c["sources"]) for c in result["cards"]],[2])
        self.assertEqual(result["cards"][0]["week"],"2026-11-23")
        self.assertEqual({r["course"] for r in result["cards"][0]["sources"]},{"Math"})
        self.assertEqual(week_of(published_time("2026-11-23T03:00:00Z")),"2026-11-16")
        self.assertEqual(week_of(published_time("2026-11-23")),"2026-11-23")
        summarize(self.db,lambda _:self.fail("Unchanged notices should use the cache"),"English","test-model")
        with self.db: clear_mail(self.db)
        self.assertEqual(feed(self.db)["pending"],1)
        self.assertFalse(feed(self.db)["cards"])
        self.assertEqual(feed(self.db)["originals"][0]["id"],first)

    def test_legacy_cards_wait_for_course_review_and_bad_course_labels_are_retried(self):
        from notifications import feed, summarize
        row=("mail-legacy","Gmail","Course sale","","2026-11-22","Sale for everyone.")
        self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",row)
        self.db.execute("INSERT INTO notice_groups VALUES (?,?,?,?)",("old","Sale","Old summary",json.dumps({row[0]:fingerprint(*row)})))
        self.db.commit()
        self.assertEqual(feed(self.db)["pending"],1)
        self.assertFalse(feed(self.db)["cards"])
        invalid={"cards":[{"ids":[row[0]],"summary":"Sale","title":"Sale"}],"ignored":[],"mailCourses":{row[0]:"Unknown course"}}
        with self.assertRaises(ValueError), self.db:
            summarize(self.db,lambda _:{"content":json.dumps(invalid)},"English","demo")
        self.assertEqual(feed(self.db)["pending"],1)

    def test_school_email_body_prefers_plain_and_skips_attachments(self):
        import base64
        from school_feed import mail_text
        def part(mime,text,**extra):
            return {"mimeType":mime,"body":{"data":base64.urlsafe_b64encode(text.encode()).decode()},**extra}
        payload={"mimeType":"multipart/mixed","parts":[{"mimeType":"multipart/alternative","parts":[
            part("text/html","<b>Duplicate</b>"),part("text/plain","Quiz moved to Tuesday.")]},
            part("text/plain","Attachment",filename="file.txt")]}
        self.assertEqual(mail_text(payload),"Quiz moved to Tuesday.")

    def test_ask_can_search_connected_mail_and_moodle_without_leaking_other_courses(self):
        from library import assistant_sources
        self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",
                        ("mail-1","Gmail","Exam update","DSA 495","2026-12-01","Room 315"))
        self.assertTrue(any(r["kind"]=="syllabus" for r in assistant_sources(self.db,"DSA 495")))
        hits=search_sources(assistant_sources(self.db,"DSA 495"),"Gmail Room 315")
        self.assertEqual(hits[0]["id"],"mail-1#1")
        self.assertFalse(any(r["id"]=="mail-1" for r in assistant_sources(self.db,"BUS 210")))

    def test_weekly_gmail_tool_reports_connection_and_uses_local_dates(self):
        from desktop import handle

        def ask(status, expected_ids):
            def complete(messages):
                if messages[-1]["role"]=="user":
                    return fake_call("search_course_mail",start="2026-11-23",end="2026-11-29",query="")
                result = json.loads(messages[-1]["content"])
                self.assertEqual(result["status"],status)
                self.assertEqual([item["id"] for item in result["items"]],expected_ids)
                return {"role":"assistant","content":"Mail status checked."}
            with patch("desktop.completion_client",return_value=complete):
                reply = handle(self.db,"ask",{"question":"总结一下这周的邮件"})
            self.assertEqual(reply["gmailStatus"],status)
            self.assertEqual([item["id"] for item in reply["evidence"]],expected_ids)

        handle(self.db,"configure",{"base":"http://127.0.0.1:8000/v1","model":"test-model"})
        ask("not_connected",[])
        put(self.db,"gmail_token","fixture")
        ask("awaiting_sync",[])
        put(self.db,"gmail_issue","Read permission expired.")
        ask("sync_error",[])
        put(self.db,"gmail_issue",None)
        put(self.db,"gmail_sync",{"checked":"2026-11-27T18:00:00+00:00","more":False})
        for id,kind,stamp in [
            ("mail-before","Gmail","2026-11-23T04:59:00+00:00"),
            ("mail-start","Gmail","2026-11-23T05:00:00+00:00"),
            ("mail-sunday","Gmail","2026-11-30T04:59:00+00:00"),
            ("mail-after","Gmail","2026-11-30T05:00:00+00:00"),
            ("campus-1","Campus","2026-11-27T12:00:00+00:00"),
        ]:
            self.db.execute("INSERT INTO notice_items VALUES (?,?,?,?,?,?)",
                            (id,kind,"Review schedule","DSA 495",stamp,"Please review the due date."))
        ask("ok",["mail-sunday","mail-start"])
    def test_cross_course(self):
        self.assertTrue(all(h["course"]=="DSA 495" for h in search_sources(self.docs,"Project 2")))
    def test_missing_date(self):
        hit=search_sources(self.docs,"Quiz 4")[0]
        with self.assertRaises(ValueError): supported_deadline(hit,"Quiz 4",hit["text"],"December 8, 2026")
    def test_unknown_query(self):
        self.assertEqual(search_sources(self.docs,"archaeopteryx"),[])
    def test_undated_personal_task(self):
        def complete(messages):
            if messages[-1]["role"] == "user":
                return fake_call("list_tasks", query="notebook")
            self.assertEqual(json.loads(messages[-1]["content"])["items"], [{"title":"Buy notebook","due":None}])
            return {"role":"assistant","content":"Buy notebook [tasks]"}
        reply = run_agent("Which tasks are open?", [], [], complete, tasks=[{"title":"Buy notebook","due":None}])
        self.assertIn("Buy notebook", reply["answer"])

    def test_calendar_classification(self):
        from course_agent import classify_calendar
        entries = [{"title":"Portfolio 2","day":"2026-12-03"}]
        def complete(messages):
            self.assertEqual(json.loads(messages[-1]["content"])[0]["id"], 0)
            return {"content": '[{"id":0,"category":"task"}]'}
        self.assertEqual(classify_calendar(entries,self.docs,complete), ["task"])
        with self.assertRaises(ValueError):
            classify_calendar(entries,[],lambda messages: {"content": '[{"id":1,"category":"task"}]'})

    def test_quoted_change_and_codex_adapter(self):
        from pathlib import Path
        from course_agent import notice_changes
        from chatgpt_provider import chatgpt_client
        doc = {"title":"Extension","text":"Homework 3 is now due Friday."}
        self.assertEqual(notice_changes(doc, lambda messages: {"content":json.dumps([doc["text"]])}), [doc["text"]])
        with self.assertRaises(ValueError):
            notice_changes(doc, lambda messages: {"content":'["Due Thursday"]'})
        def fake_cli(args, cwd, prompt):
            self.assertIn("--ephemeral",args)
            self.assertIn("read-only",args)
            Path(args[args.index("-o")+1]).write_text(json.dumps({"action":"list_tasks","content":'{"query":""}'}),encoding="utf-8")
        with patch("chatgpt_provider.run_cli", fake_cli):
            reply=chatgpt_client(use_tools=True)([{"role":"user","content":"Which tasks?"}])
            self.assertEqual(reply["tool_calls"][0]["function"]["name"],"list_tasks")

    def test_calendar_date_filter(self):
        def complete(messages):
            if messages[-1]["role"]=="user":return fake_call("list_agenda",start="2026-12-03",end="2026-12-03")
            self.assertEqual(json.loads(messages[-1]["content"])["total"],1)
            return {"role":"assistant","content":"Review [agenda]"}
        r=run_agent("What is on my calendar?",[],[{"day":"2026-12-03","title":"Review"},{"day":"2026-12-04","title":"Exam"}],complete)
        self.assertIn("[agenda]",r["answer"])
    def test_confirm_and_idempotent_upsert(self):
        item=fixture_agent(self.docs)["proposals"][0]
        for _ in range(2):
            with self.db: preview=stage(self.db,[item])[0]
            with self.db: approve(self.db,preview["token"])
        self.assertEqual(len(snapshot(self.db)["plans"]),1)
        with self.assertRaises(ValueError),self.db: approve(self.db,preview["token"])
    def test_new_announcement_invalidates_preview(self):
        with self.db: p=stage(self.db,fixture_agent(self.docs)["proposals"])[0]
        with self.db:save_doc(self.db,"DSA 495","New extension","announcement","2026-11-25","Project 2 deadline is now TBD.")
        with self.assertRaises(ValueError),self.db: approve(self.db,p["token"])
    def test_source_credentials_blocked_in_question(self):
        with self.assertRaises(ValueError):run_agent("My key is sk-"+"x"*22,[],[],None)
    def test_google_agenda_reads_selected_calendars_and_all_pages(self):
        from unittest.mock import Mock
        pages = [
            {"items":[{"id":"class@school","primary":True,"summary":"Classes"}],"nextPageToken":"cal2"},
            {"items":[{"id":"exam","start":{"date":"2026-12-04"},"end":{"date":"2026-12-05"}}],"nextPageToken":"event2"},
            {"items":[{"id":"cancelled","status":"cancelled","start":{"date":"2026-12-06"}}]},
            {"items":[{"id":"hide","selected":False},{"id":"shared","selected":True,"summary":"Study group"}]},
            {"items":[{"id":"weekly_1","summary":"Review","start":{"dateTime":"2026-12-04T09:00:00-05:00"},
                       "end":{"dateTime":"2026-12-04T10:00:00-05:00"}}]},
        ]
        calls = []
        def get(url, params, timeout):
            calls.append((url, dict(params)))
            reply = Mock(ok=True)
            reply.json.return_value = pages.pop(0)
            return reply
        result = google_agenda(Mock(get=get), datetime(2026,11,25,tzinfo=timezone.utc))
        classes, study = result["groups"]
        self.assertEqual([e["key"] for e in classes["events"]], ["exam"])
        self.assertTrue(classes["events"][0]["allDay"])
        self.assertEqual(classes["events"][0]["end"], "2026-12-05")
        self.assertFalse(study["events"][0]["allDay"])
        self.assertIn("class%40school", calls[1][0])
        self.assertEqual(calls[2][1]["pageToken"], "event2")
        self.assertEqual(calls[3][1]["pageToken"], "cal2")
        self.assertEqual(calls[4][1]["singleEvents"], "true")

    def test_widget_calendar_save_retry_and_edit(self):
        from unittest.mock import Mock
        session = Mock()
        session.post.side_effect = [Mock(ok=True, status_code=200), Mock(ok=False, status_code=409)]
        session.patch.return_value = Mock(ok=True, status_code=200)
        put(self.db, "google_calendar", "test-calendar")
        item = {"key":"ac"+"1"*32, "group":"google-"+fingerprint("test-calendar")[:24],
                "title":"Study group", "location":"Library", "start":"2026-12-01", "allDay":True}
        first = save_calendar_event(self.db, item, session)
        self.assertEqual(first["end"], "2026-12-02")
        self.assertEqual(save_calendar_event(self.db, item, session), first)
        self.assertEqual(session.post.call_args.kwargs["json"]["id"], first["key"])
        timed = dict(item, allDay=False, start="2026-12-01T23:30:00-05:00", end="2026-12-02T01:00:00-05:00", edit=True)
        changed = save_calendar_event(self.db, timed, session)
        self.assertEqual(changed["end"], timed["end"])
        self.assertEqual(session.patch.call_args.kwargs["json"]["start"], {"dateTime":timed["start"], "date":None})
        self.assertEqual(session.post.call_count, 2)
        with self.assertRaises(ValueError):
            save_calendar_event(self.db, dict(item, group="wrong"), session)
        with self.assertRaises(ValueError):
            save_calendar_event(self.db, dict(timed, end=timed["start"]), session)

    def test_google_retry_targets_same_event(self):
        item=fixture_agent(self.docs)["proposals"][0]
        class Reply:
            def __init__(self,status):self.status_code=status;self.ok=status<300
        class Session:
            def __init__(self):self.saved={};self.patched=False
            def post(self,url,json,timeout):
                if json["id"] in self.saved:return Reply(409)
                self.saved[json["id"]]=json;return Reply(200)
            def patch(self,url,json,timeout):
                self.saved[url.rsplit("/",1)[1]].update(json);self.patched=True;return Reply(200)
        session=Session();put(self.db,"google_calendar","example")
        write_google(self.db,item,session)
        write_google(self.db,item|{"due":"2026-12-08"},session)
        self.assertTrue(session.patched)
        self.assertEqual(list(session.saved.values())[0]["start"],{"date":"2026-12-08"})
    def test_rss_deduplicates_and_preserves_failed_snapshot(self):
        xml=b"<rss><channel><item><guid>42</guid><title>Exam</title><description>New date.</description><pubDate>Mon, 23 Nov 2026 09:00:00 -0500</pubDate></item></channel></rss>"
        config={"url":"https://moodle.ncsu.edu/rss/file.php"}
        with patch("connections.download",return_value=xml):
            self.assertEqual(sync_source(self.db,"feed",config,"rss","DSA 495"),["Exam"])
            self.assertEqual(sync_source(self.db,"feed",config,"rss","DSA 495"),[])
        with patch("connections.download",side_effect=ValueError("offline")),self.assertRaises(ValueError):
            sync_source(self.db,"feed",config,"rss","DSA 495")
        self.assertEqual(len(library(self.db,"DSA 495")),5)
    def test_moodle_assignments_and_forum(self):
        responses={
          "core_webservice_get_site_info":{"userid":7,"functions":[{"name":n} for n in ["mod_assign_get_assignments","mod_forum_get_forums_by_courses","mod_forum_get_forum_discussions"]]},
          "core_enrol_get_users_courses":[{"id":2,"shortname":"DSA 495"}],
          "mod_forum_get_forums_by_courses":[{"type":"news","course":2,"id":3}],
          "mod_forum_get_forum_discussions":{"discussions":[{"id":1,"name":"New notice","created":1700000000,"message":"<p>Project update.</p>"}]},
          "mod_assign_get_assignments":{"courses":[{"id":2,"fullname":"DSA 495","assignments":[{"id":1,"cmid":9,"duedate":1800000000,"name":"New paper"}]}]},
        }
        with patch("connections.download",side_effect=lambda method,url,data: json.dumps(responses[data["wsfunction"]]).encode()):
            config={"url":"https://moodle.ncsu.edu","token":"fictional"}
            self.assertEqual(set(sync_source(self.db,"m",config,"moodle","")),{"New notice","New paper"})
            self.assertEqual(snapshot(self.db)["work"][0]["title"],"New paper")
            responses["mod_assign_get_assignments"]={"courses":[]}
            sync_source(self.db,"m",config,"moodle","")
            self.assertEqual(snapshot(self.db)["work"],[])
    def test_mail_import(self):
        self.assertIn("Exam moved",extract("notice.eml",b"Subject: Notice\r\nContent-Type: text/plain\r\n\r\nExam moved"))

if __name__=="__main__":unittest.main()

