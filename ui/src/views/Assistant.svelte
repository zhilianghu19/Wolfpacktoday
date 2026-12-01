<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { call } from '../lib/host';
  import { googleDraft } from '../lib/google-draft';
  import CampusEvents from './CampusEvents.svelte';
  import PageHeader from '../components/PageHeader.svelte';
  import { app } from '../lib/state.svelte';
  import { byDue, occurrences, todos } from '../lib/agenda';
  import { addDays, dayKey, fromDayKey } from '../lib/time';
  import { applyDeadline, assistantDisplayText, courseCall, isMoodleDateSource, type AssistantReply, type CourseState, type Deadline, type NoticeCard, type Preview } from '../lib/course-agent';

  const zh = $derived(app.data.settings.lang === 'zh');
  const tr = (cn: string, en: string) => zh ? cn : en;
  let { initial = 'ask', embedded = false, moodle = false }: {moodle?: boolean; embedded?: boolean; initial?: 'ask'|'docs'|'settings'|'campus'} = $props();
  let latestReply = $state<HTMLElement>();
  let needsModel = $state(false);
  let tab = $state<'ask'|'docs'|'settings'|'campus'|'announcements'|'dates'>('ask');
  let busy = $state(false), msg = $state(''), error = $state('');
  let question = $state(''), course = $state(''), kind = $state('syllabus'), title = $state(''), body = $state('');
  let file = $state<File|null>(null), published = $state(dayKey(new Date()));
  let docFile = $state<HTMLInputElement>();
  let selected = $state(''), expanded = $state(''), fullText = $state('');
  let answer = $state<AssistantReply|null>(null), history = $state<{role:string;content:string}[]>([]);
  let model = $state(''), base = $state(''), key = $state('');
  let claudeKey = $state('');
  let filter = $state('');
  let armed = $state('');
  const s = $derived(app.courseState);
  const courses = $derived(Array.from(new Set(s?.docs.map(d => d.course) ?? [])).sort());
  const docs = $derived(s?.docs.filter(d => (!selected || d.course === selected) && (!filter || d.kind === filter)) ?? []);
  const moodleDocs = $derived((s?.docs ?? []).filter(d => isMoodleDateSource(d) && (!selected || d.course === selected)));
  const weeks = $derived.by(()=>{
    const feed=app.noticeFeed;
    if (!feed) return [];
    const groups=new Map<string, NoticeCard[]>();
    for (const card of [...feed.cards,...feed.originals].sort((a,b)=>b.published.localeCompare(a.published))) {
      if (selected && !card.sources.some(ref=>ref.course===selected)) continue;
      if (!groups.has(card.week)) groups.set(card.week,[]);
      groups.get(card.week)!.push(card);
    }
    return [...groups.entries()].sort(([a],[b])=>a===b?0:a===feed.thisWeek?-1:b===feed.thisWeek?1:b.localeCompare(a));
  });
  function weekLabel(key:string) {
    if (!key) return tr('日期未知','Undated');
    const monday=fromDayKey(key);
    return new Intl.DateTimeFormat(zh?'zh-CN':'en-US',{year:'numeric',month:'short',day:'numeric'}).formatRange(monday,addDays(monday,6));
  }
  const upcoming = $derived((s?.work ?? []).filter(w => w.due && Date.parse(w.due) >= app.now.getTime() &&
    (!selected || w.course === selected)).sort((a,b) => Date.parse(a.due!) - Date.parse(b.due!)));

  async function toggleSource(id: string, notice = false) {
    if (expanded === id) { expanded=''; return; }
    await work(async () => {
      const source = await courseCall<{text:string}>(notice ? 'read_notice' : 'read',{id});
      fullText=source.text; expanded=id;
    });
  }

  async function work(fn:()=>Promise<void>) {
    if (busy) return;
    msg=''; error=''; busy=true;
    try { await fn(); } catch(e) { error=e instanceof Error ? e.message : String(e); }
    finally { busy=false; }
  }
  async function loadState(op='state',p:object={}) {
    const value=await courseCall<CourseState>(op,p);
    app.acceptCourses(value);
    return value;
  }
  onMount(() => { if (embedded) return; tab=moodle ? 'announcements' : initial; void work(async()=>{ const value=await loadState(); model=value.model; base=value.base; if(moodle && !app.noticeFeed) void app.refreshNotices(); }); });
  function clearChat() { history=[]; answer=null; }
  async function ask() {
    if (busy || !question.trim()) return;
    await work(async()=>{
      needsModel = false;
      const now=new Date();
      const agenda=occurrences(app.data,addDays(now,-365),addDays(now,400)).filter(o=>o.kind!=='token').map(o=>({
        day:dayKey(o.start),start:o.allDay?dayKey(o.start):o.start.toISOString(),end:o.end?.toISOString(),allDay:o.allDay,location:o.location,title:o.title,source:o.label||o.kind,task:!!o.todo,
      }));
      const tasks = todos(app.data).sort(byDue).map(item => ({
        title: item.title, course: item.course, done:item.done, due: item.due ? (item.timed ? item.due.toISOString() : dayKey(item.due)) : null
      }));
      const prompt=question.trim();
      let reply: AssistantReply;
      try {
        reply=await courseCall<AssistantReply>('ask',{question:prompt,course:selected,agenda,tasks,history:history.slice(-12),lang:app.data.settings.lang});
      } catch (err) {
        if (!(err instanceof Error) || err.message !== 'Choose and connect a model first.') throw err;
        needsModel = true;
        return;
      }
      answer=reply;
      history=[...history,{role:'user',content:prompt},{role:'assistant',content:reply.answer}];
      question='';
      await tick();
      if (embedded && latestReply) latestReply.parentElement?.scrollTo({top:latestReply.offsetTop});
    });
  }
  async function confirm(item:Preview,target:'local'|'google') {
    await work(async()=>{
      const result=await courseCall<{item:Deadline}>('confirm',{token:item.token,target});
      applyDeadline(app.data,result.item); app.persist(); await loadState();
      if(answer) answer={...answer,proposals:answer.proposals.filter(i=>i.token!==item.token)};
      msg=target==='google'?tr('已保存至桌面和 Google 的 Wolfpack Today 日历。','Saved to the widget and the Wolfpack Today Google calendar.'):tr('已保存到桌面待办和月历。','Saved to Tasks and Calendar.');
    });
  }
  async function importDoc() {
    await work(async()=>{
      if (file && file.size>8_000_000) throw new Error(tr('文件上限为 8 MB。','Choose a file under 8 MB.'));
      let content='';
      if (file) {
        const data=new Uint8Array(await file.arrayBuffer());
        const parts:string[]=[];
        for(let i=0;i<data.length;i+=8192) parts.push(String.fromCharCode(...data.subarray(i,i+8192)));
        content=btoa(parts.join(''));
      }
      await loadState('import',{course:course.trim(),title:title.trim()||file?.name,kind,published,text:body,file:content,name:file?.name});
      selected=course.trim();clearChat();file=null;body='';title='';if(docFile)docFile.value='';
      msg=tr('已保存到课程资料。','Source saved.');
    });
  }
  async function remove(op:string,id:string) {
    if(armed!==id){armed=id;return;}
    await work(async()=>{await loadState(op,{id});armed='';clearChat();});
  }
</script>

{#snippet response()}
  {#if answer}
    <section><b>{history.at(-2)?.content}</b><p class="verbatim">{assistantDisplayText(answer.answer)}</p></section>
    {#if answer.gmailStatus === 'not_connected' || answer.gmailStatus === 'sync_error'}
      <button class="minor" onclick={()=>app.push({kind:'settings'})}>{tr('打开 Gmail 连接设置','Open Gmail connection settings')}</button>
    {/if}
    {#each answer.events ?? [] as event (event.id)}
    <button class="minor" onclick={()=>call('open',{url:event.url})}>{event.title} ↗</button>
    {/each}
    {#if answer.taskDraft}
      {@const draft = answer.taskDraft}
      <button class="primary" onclick={()=>app.push({kind:'taskEdit',id:null,draft})}>{tr('打开任务草稿','Open task draft')}</button>
    {/if}
    {#each answer.proposals as item (item.token)}
    <article><b>{item.course} · {item.title}</b><p>{item.old_due?item.old_due+' → ':''}{item.due}</p><blockquote>{item.quote}</blockquote>
    <button class="primary" disabled={busy} onclick={()=>confirm(item,'local')}>{tr('确认存入桌面','Save to widget')}</button>
    <button class="minor" disabled={busy} onclick={()=>work(async()=>{await call('open',{url:googleDraft(item)});msg=tr('请在 Google 日历页面核对并点保存。','Review the event in Google Calendar and click Save.');})}>{tr('在 Google 日历中保存 ↗','Save in Google Calendar ↗')}</button>
    {#if s?.google}<button class="minor" disabled={busy} onclick={()=>confirm(item,'google')}>{tr('确认存入桌面和 Google','Save to widget & Google')}</button>{/if}</article>
    {/each}
    {#if answer.evidence.length || answer.trace.length}
    <details><summary>{tr('依据与工具记录','Evidence & tool calls')}</summary>{#each answer.evidence as e}<p><b>[{e.id}] {e.title}</b><br/>{e.published}<br/>{e.text}</p>{/each}
    <p>{answer.trace.map(t=>t.tool+' ('+t.status+')').join(' → ')}</p></details>
    {/if}
  {/if}
{/snippet}

{#if embedded}
  <div class="home-chat">
    {#if answer || busy || error || msg || (needsModel && !s?.configured)}
      <div class="transcript scroll" role="region" aria-label={tr('对话','Conversation')} aria-live="polite">
        {#each history.slice(0,-2) as turn}
          <p class="verbatim" class:previous-question={turn.role==='user'}>{turn.role==='assistant' ? assistantDisplayText(turn.content) : turn.content}</p>
        {/each}
        <div bind:this={latestReply}>{@render response()}</div>
        {#if busy}<p role="status">{tr('正在处理…','Working…')}</p>{/if}
        {#if error}<p class="error" role="alert">{error}</p>{/if}
        {#if msg}<p role="status">{msg}</p>{/if}
        {#if needsModel && !s?.configured}
          <button class="minor" onclick={() => app.push({kind:'assistant', section:'settings'})}>{tr('连接模型后即可发送 →','Connect a model to send →')}</button>
        {/if}
      </div>
    {/if}
    <form class="composer" onsubmit={(e)=>{e.preventDefault();void ask();}}>
      <input bind:value={question} maxlength="4000" aria-label={tr('给助手发消息','Message the agent')}
        placeholder={tr('发消息给助手…','Message the assistant…')} disabled={busy} />
      <button type="submit" disabled={busy || !question.trim()} aria-label={tr('发送','Send')} title={tr('发送','Send')}>↑</button>
    </form>
  </div>
{:else}
<datalist id="course-names">{#each courses as c}<option value={c}></option>{/each}</datalist>
{#if !moodle}<PageHeader />{/if}
<div class="panel" class:moodle>
<h1>{moodle ? 'Moodle' : tr('课程助手','Course assistant')}</h1>
<nav aria-label="Course assistant">
{#each (moodle ? ['announcements','dates','settings'] : ['ask','docs','campus','settings']) as key}
<button class:active={tab===key} aria-current={tab===key ? 'page' : undefined} onclick={()=>{tab=key as typeof tab;armed='';msg='';error='';expanded='';}} disabled={busy}>{key==='announcements'?tr('公告','Announcements'):key==='dates'?tr('重要日期','Important dates'):key==='ask'?tr('问助手','Ask'):key==='docs'?tr('课程资料','Library'):key==='campus'?tr('校园活动','Events'):tr('模型','Model')}</button>
{/each}
</nav>
{#if busy}<p role="status">{tr('处理中…','Working…')}</p>{/if}
{#if error}<p class="error" role="alert">{error}</p>{/if}
{#if msg}<p role="status">{msg}</p>{/if}
{#if !moodle && app.courseSyncError}<p class="error">{app.courseSyncError}</p>{/if}
{#if tab==='ask' || tab==='docs' || tab==='announcements' || tab==='dates'}
<label>{tr('课程范围','Course scope')}<select bind:value={selected} onchange={clearChat} disabled={busy}><option value="">{tr('所有课程','All courses')}</option>{#each courses as c}<option value={c}>{c}</option>{/each}</select></label>
{/if}
{#if tab==='ask'}
  {#if s && !s.configured}<button class="minor" onclick={()=>tab='settings'}>{tr('连接模型 →','Connect a model →')}</button>{/if}
  {#if s && !s.docs.length}<button class="minor" onclick={()=>tab='docs'}>{tr('添加 syllabus 或公告 →','Add a syllabus or announcement →')}</button>{/if}
  <form onsubmit={(e)=>{e.preventDefault();void ask();}}>
  <label>{tr('想查什么？','What would you like to check?')}<textarea rows="3" bind:value={question} placeholder={tr('Project 2 改到哪天了？把新日期列出来让我确认。','When is Project 2 due now? Prepare the updated deadline for review.')} maxlength="4000"></textarea></label>
  <p>{tr('提问时，所选服务商会收到问题，以及回答所需的日历条目和课程摘录。','Your provider receives the question and any calendar entries or course passages retrieved to answer it.')}</p>
  <button class="primary" disabled={busy||!question.trim()}>{tr('询问','Ask')}</button>
  </form>
  {@render response()}
{:else if tab==='announcements'}
  <button class="minor" disabled={app.noticesBusy} onclick={()=>void app.refreshNotices()}>{app.noticesBusy?tr('正在整理通知…','Updating notices…'):tr('刷新通知','Refresh notices')}</button>
  {#if app.noticesError}<p role="status">{app.noticesError}</p>{/if}
  {#if s && !s.configured}<button class="minor" onclick={()=>tab='settings'}>{tr('连接模型以生成逐条摘要','Connect a model for individual summaries')}</button>{/if}
  {#each weeks as [week,cards] (week)}
    <details class="notice-week" open={week===app.noticeFeed?.thisWeek}>
    <summary>{week===app.noticeFeed?.thisWeek ? tr('本周','This week')+' · ' : ''}{weekLabel(week)} ({cards.length})</summary>
    {#each cards as card (card.id)}
    <article>
      <b>{card.title}</b>
      <small>{[...new Set(card.sources.map(ref=>ref.course).filter(Boolean))].join(' · ')} {card.published.slice(0,10)}</small>
      {#if card.summary}<p class="notice-summary">{card.summary}</p>{/if}
      <details><summary>{[...new Set(card.sources.map(ref=>ref.kind))].join(' · ')} · {tr('查看来源','Sources')} ({card.sources.length})</summary>
        {#each card.sources as ref (ref.id)}
          <button class="name" disabled={busy} aria-expanded={expanded===ref.id} onclick={()=>void toggleSource(ref.id,true)}>{ref.title}</button>
          <p>{ref.kind} · {ref.course} {ref.published.slice(0,10)}</p>
          {#if expanded===ref.id}<blockquote class="verbatim">{fullText}</blockquote>{/if}
        {/each}
      </details>
    </article>
    {/each}
    </details>
  {:else}
    {#if !app.noticesBusy}<p>{tr('暂无此范围的通知摘要。','No notification summaries in this scope yet.')}</p>{/if}
  {/each}
{:else if tab==='dates'}
    <h2>{tr('即将到期的 Moodle 作业','Upcoming Moodle deadlines')}</h2>
    {#each upcoming as item (item.id)}
      <article><b>{item.title}</b><p>{item.course} · {new Date(item.due!).toLocaleString(zh?'zh-CN':'en-US',{dateStyle:'medium',timeStyle:'short'})}</p></article>
    {:else}<p>{tr('暂无即将到期的 Moodle 作业。','No upcoming Moodle deadlines.')}</p>{/each}
    <h2>{tr('课程原文中的重要日期','Important dates in course sources')}</h2>
    {#if s && !s.configured}<button class="minor" onclick={()=>tab='settings'}>{tr('连接模型以提取日期','Connect a model to extract dates')}</button>
    {:else if moodleDocs.some(d => !d.dateQuotes)}
      <button class="minor" disabled={app.moodleDatesBusy} onclick={()=>void app.reviewMoodleDates(selected)}>{app.moodleDatesBusy ? tr('正在提取日期…','Extracting dates…') : tr('提取下一批日期','Extract next dates')}</button>
    {/if}
    {#if app.moodleDatesError}<p role="alert" class="error">{app.moodleDatesError}</p>{/if}
  {#each moodleDocs.filter(d => d.dateQuotes?.length) as doc (doc.id)}
    <article>
      <button class="name" disabled={busy} aria-expanded={expanded===doc.id} onclick={()=>void toggleSource(doc.id)}>{doc.title}</button>
      <p>{doc.course} · {doc.published.slice(0,10)}</p>
      {#each doc.dateQuotes ?? [] as quote}<blockquote>{quote}</blockquote>{/each}
      {#if expanded===doc.id}<blockquote class="verbatim">{fullText}</blockquote>{/if}
    </article>
  {:else}
    {#if !busy}
    <p>{tr('尚无已提取的日期。','No dates extracted for these courses yet.')}</p>
    {/if}
  {/each}
{:else if tab==='campus'}
  <CampusEvents />
{:else if tab==='docs'}
  {#each docs.filter(doc => app.data.reviewedNotices?.[doc.id]?.version === doc.version && app.data.reviewedNotices?.[doc.id]?.quotes.length) as doc (doc.id)}
    <article><b>{tr('截止日期变动','Deadline change')} · {doc.course}</b><p>{doc.title}</p>
      {#each app.data.reviewedNotices?.[doc.id]?.quotes ?? [] as quote}<blockquote>{quote}</blockquote>{/each}
      <button class="minor" onclick={()=>{selected=doc.course;tab='ask';clearChat();question=tr('核对此公告的日期变动并准备草稿：','Check this notice and prepare the changed deadline for review: ')+doc.title;}}>{tr('核对日期','Review date')}</button>
    </article>
  {/each}
  <details open={!s?.docs.length}><summary>{tr('导入资料','Import a source')}</summary>
  <form onsubmit={(e)=>{e.preventDefault();void importDoc();}}>
    <label>{tr('课程','Course')}<input list="course-names" bind:value={course} placeholder="DSA 495-005" maxlength="100" required /></label>
    <label>{tr('类型','Type')}<select bind:value={kind}><option value="syllabus">Syllabus</option><option value="announcement">{tr('公告','Announcement')}</option><option value="event">{tr('活动','Event')}</option></select></label>
    <label>{tr('发布日期','Published')}<input type="date" bind:value={published} required /></label>
    <label>{tr('文件或粘贴原文','File or pasted source')}<input bind:this={docFile} type="file" accept=".pdf,.docx,.txt,.md,.eml" onchange={(e)=>file=e.currentTarget.files?.[0]||null} /></label>
    <label>{tr('资料标题','Source title')}<input bind:value={title} placeholder={file?.name||tr('例如 Project 2 改期','e.g. Project 2 extension')} /></label>
    {#if !file}<textarea aria-label="Source text" rows="3" bind:value={body}></textarea>{/if}
    <button class="primary" disabled={busy||!course.trim()||(!file&&(!body.trim()||!title.trim()))}>{tr('保存资料','Save source')}</button>
  </form></details>
  <label>{tr('显示资料','Show sources')}<select bind:value={filter}>
    <option value="">{tr('全部','All')}</option><option value="announcement">{tr('公告','Announcements')}</option>
    <option value="assignment">{tr('作业','Assignments')}</option><option value="syllabus">Syllabus</option><option value="event">{tr('活动','Events')}</option>
  </select></label>
  {#each docs as d (d.id)}
  <article>
  <button class="name" disabled={busy} onclick={()=>void toggleSource(d.id)}>{d.title}</button>
  <p>{d.course} · {d.kind} · {d.published.slice(0,10)}</p>
  {#if expanded===d.id}<blockquote class="verbatim">{fullText}</blockquote>
  <button class="minor" disabled={busy} onclick={()=>{selected=d.course;tab='ask';clearChat();question=tr('请从这份资料提取关键日期，核对最新公告，并逐项准备日历草稿：','Extract the important dates, check for newer announcements, and prepare calendar drafts from ')+d.title;}}>{tr('提取日期','Review dates')}</button>
  <button class="minor" disabled={busy} onclick={()=>remove('remove_doc',d.id)}>{armed===d.id?tr('确认移除','Confirm removal'):tr('移除','Remove')}</button>{/if}
  </article>{/each}
{:else}
  <section><h2>{tr('模型服务','Model provider')}</h2>
  <button class="primary" disabled={busy} onclick={()=>work(async()=>{
    const connected = s?.provider === 'chatgpt';
    await loadState(connected ? 'chatgpt_logout' : 'chatgpt_login');
    msg = connected ? tr('已退出 ChatGPT。','Signed out of ChatGPT.') : tr('已连接 ChatGPT。','ChatGPT connected.');
  })}>{s?.provider === 'chatgpt' ? tr('退出 ChatGPT','Sign out of ChatGPT') : tr('使用 ChatGPT 账号登录','Sign in with ChatGPT')}</button>
  <p>{tr('通过本机的 OpenAI Codex 登录，使用该账号的 Codex 额度。','Uses the installed OpenAI Codex CLI and your account’s Codex allowance.')}</p>
  {#if app.noticeFeed?.checked}<p>{tr('最近一次通知摘要','Last notification summary')} · {app.noticeFeed.model} · {new Date(app.noticeFeed.checked).toLocaleString()}</p>{/if}
  {#if app.reviewError}<p role="status">{tr('日历自动检查将重试：','Automatic calendar review will retry: ')}{app.reviewError}</p>{/if}
  </section>
  <section><h2>Claude</h2>
  <p>{tr('使用 Claude Sonnet，费用计入你的 Anthropic API 账户。','Uses Claude Sonnet, billed to your Anthropic API account.')}</p>
  <form onsubmit={(e)=>{e.preventDefault();void work(async()=>{
    await loadState('configure_claude',{key:claudeKey}); claudeKey='';
    msg=tr('已选择 Claude。','Claude selected.');
  });}}>
  <label>Anthropic API key<input type="password" autocomplete="off" bind:value={claudeKey}
    required={!s?.hasClaudeKey} placeholder={s?.hasClaudeKey ? tr('已保存密钥','Saved key') : 'sk-ant-…'}/></label>
  <button class="primary" disabled={busy || (s?.provider==='claude' && !claudeKey)}>{s?.provider==='claude' && !claudeKey ? tr('正在使用 Claude','Using Claude') : tr('使用 Claude','Use Claude')}</button>
  {#if s?.hasClaudeKey}<button type="button" class="minor" disabled={busy} onclick={()=>work(async()=>{await loadState('clear_claude');claudeKey='';})}>{tr('清除 Claude 密钥','Forget Claude key')}</button>{/if}
  </form></section>
  <section><h2>{tr('自定义 API','Custom API')}</h2>
  <form onsubmit={(e)=>{e.preventDefault();void work(async()=>{await loadState('configure',{model,base,key});key='';msg=tr('设置已保存。','Settings saved.');});}}>
  <label>API base URL<input bind:value={base} required/></label>
  <label>{tr('模型 ID','Model ID')}<input bind:value={model} required/></label>
  <label>API key<input type="password" bind:value={key} autocomplete="off" placeholder={s?.hasCustomKey?tr('同地址留空保留','Leave blank to keep for same endpoint'):''}/></label>
  <p>{tr('填写支持工具调用的 OpenAI 兼容接口。保存后会切换到此服务。','Enter an OpenAI-compatible endpoint with tool calling. Saving selects this provider.')}</p>
  <button class="primary" disabled={busy}>{tr('保存模型设置','Save model settings')}</button>
  {#if s?.base || s?.model || s?.hasCustomKey}<button type="button" class="minor" disabled={busy} onclick={()=>work(async()=>{const value=await loadState('clear_key');base=value.base;model=value.model;key='';})}>{tr('清除自定义配置','Disconnect custom API')}</button>{/if}
  </form></section>
{/if}</div>
{/if}

<style>
.panel.moodle{height:100%;padding-top:10px}
.notice-week > summary{cursor:pointer}.notice-week small{display:block;margin-top:3px;color:var(--muted)}
.panel{height:calc(100% - 38px);overflow-y:auto;padding:0 18px 22px;box-sizing:border-box;color:var(--ink)}
h1{font-size:24px;letter-spacing:-.04em;margin:3px 0 7px} h2{font-size:16px;margin:0 0 7px}
nav{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:10px} nav button,.primary,.minor{font-size:12px;padding:6px 9px;border-radius:7px}
nav .active{background:var(--control);font-weight:650}.primary{background:#a62639;color:white}.minor,.name{color:var(--accent)}
form,label{display:grid;gap:5px}form{gap:8px}label{font-size:12px;font-weight:600}input,select,textarea{width:100%;padding:7px;border-radius:6px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:inherit}
p,blockquote{font-size:12.5px;line-height:1.45;overflow-wrap:anywhere;margin:6px 0}section,article,details{margin:8px 0;padding:9px 0;border-top:1px solid var(--line)}
button{justify-self:start}button:disabled{opacity:.5}summary,.name{cursor:pointer;font-weight:650;text-align:left}
blockquote{padding-left:8px;border-left:3px solid var(--accent)}.verbatim{white-space:pre-wrap}.error{color:var(--warm)}
.home-chat { display:grid; gap:6px; border-top:1px solid var(--line); padding-top:10px; }
.transcript { position:relative; max-height:190px; overflow-y:auto; padding:0 3px; }
.transcript section:first-child { border:0; margin-top:0; }
.previous-question { font-weight:650; }
.composer { display:flex; align-items:center; gap:6px; padding:4px 5px 4px 10px; border:1px solid var(--line); border-radius:10px; background:var(--control); }
.composer:focus-within { border-color:var(--accent); }
.composer input { min-width:0; flex:1; padding:6px 0; border:0; background:transparent; font-size:12px; outline:none; }
.composer button { width:28px; height:28px; border-radius:7px; background:var(--accent); color:var(--accent-ink); font-size:17px; }
</style>

