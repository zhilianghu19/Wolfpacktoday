<script lang="ts">
  import { onMount, type Snippet } from 'svelte';
  import { app } from '../lib/state.svelte';
  import { call } from '../lib/host';
  import { courseCall, type CourseState } from '../lib/course-agent';
  import { CAMPUS_FEED } from '../lib/ncsu';

  let { children }: { children: Snippet } = $props();
  const account = $derived(app.courseState);
  const zh = $derived(app.data.settings.lang === 'zh');
  const tr = (cn: string, en: string) => zh ? cn : en;
  const moodleSources = $derived(account?.sources.filter(source => source.kind === 'moodle') ?? []);
  const campus = $derived(app.data.feeds.find(f => f.source === 'campus'));
  let busy = $state('');
  let error = $state('');
  let errorAt = $state('');
  let armed = $state('');
  let mode = $state('rss'), course = $state(''), link = $state(''), token = $state('');

  async function action(name: string, fn: () => Promise<void>) {
    if (busy) return;
    busy = name;
    error = '';
    try { await fn(); }
    catch (e) { errorAt = name; error = e instanceof Error ? e.message : String(e); }
    finally { busy = ''; }
  }

  async function update(op: string, payload: object = {}) {
    app.acceptCourses(await courseCall<CourseState>(op, payload));
  }

  onMount(() => { void action('load', () => update('state')); });

  async function google() {
    if (account?.googleRead && !app.googleSyncError) {
      await update('google_read_disconnect');
      app.clearGoogleAgenda();
      return;
    }
    await update('google_read_connect');
    app.clearGoogleAgenda();
    await app.syncGoogle();
    if (!app.googleSyncError) app.go('calendar');
  }

  async function moodle() {
    const result = await call<{ok:boolean;data:CourseState;error?:string}>('moodle.signin', {
      site: 'https://moodle-courses2527.wolfware.ncsu.edu'
    });
    if (!result.ok) throw new Error(result.error || tr('学校登录失败，请重试。','School sign-in failed. Try again.'));
    app.acceptCourses(result.data);
    void app.reviewMoodleDates();
  }

  async function remove(id: string) {
    if (armed !== id) { armed = id; return; }
    await update('remove_source', {id});
    armed = '';
  }
</script>

<div class="accounts">
  {#snippet problem(name: string)}
    {#if error && errorAt === name}<p role="alert">{error}</p>{/if}
  {/snippet}
  {@render problem('load')}
  <div class="row">
    <div><strong>Google Calendar</strong>
      {#if account?.googleRead}<small>{tr('已连接','Connected')}</small>
      {:else if account && !account.googleClient}<small>{tr('此版本尚未启用 Google 登录','Google sign-in is unavailable in this build')}</small>{/if}
    </div>
    <button disabled={!!busy || !account || (!account.googleRead && !account.googleClient)} onclick={() => action('google', google)}>
      {busy==='google' ? tr('连接中…','Connecting…') : account?.googleRead ? (app.googleSyncError ? tr('重新登录','Sign in again') : tr('断开','Disconnect')) : tr('连接','Connect')}
    </button>
  </div>
  {@render problem('google')}
  {#if account?.googleRead || account?.google}
    <details><summary>{tr('写入 Google 日历','Save events to Google Calendar')}</summary>
      <button disabled={!!busy || !account.googleClient} onclick={() => action('write', () => update(account?.google ? 'google_disconnect' : 'google_connect'))}>
        {account.google ? tr('断开写入授权','Disconnect write access') : tr('允许写入日历','Enable calendar write access')}
      </button>
      {@render problem('write')}
    </details>
  {/if}
  {#if app.googleSyncError}<p role="alert">{app.googleSyncError}</p>{/if}
  {#if account?.googleRead && app.googleSyncError}<button onclick={() => action('disconnect', async () => {await update('google_read_disconnect'); app.clearGoogleAgenda();})} disabled={!!busy}>{tr('断开 Google 日历','Disconnect Google Calendar')}</button>{/if}
  {@render problem('disconnect')}
  <div class="row">
    <div><strong>Gmail</strong><small>{account?.gmail
      ? account.gmailIssue ? tr('已授权 · 邮件读取待恢复','Signed in · mail access needs attention') : tr('已连接 · 只读','Connected · read-only')
      : tr('读取近 30 天的校内课程邮件，由所选模型生成摘要。','Reads recent NC State course mail for summaries by your selected model.')}</small></div>
    <button disabled={!!busy || !account || (!account.gmail && !account.googleClient)} onclick={()=>action('gmail',async()=>{
      await update(account?.gmail ? 'gmail_disconnect' : 'gmail_connect');
      app.noticeFeed=null;
      if (!app.courseState?.gmailIssue) void app.refreshNotices(true);
    })}>{busy==='gmail'?tr('处理中…','Working…'):account?.gmail?tr('断开','Disconnect'):tr('连接','Connect')}</button>
    {#if account?.gmail && account.gmailIssue}
      <p role="alert">{account.gmailIssue}</p>
      <button disabled={!!busy} onclick={() => action('gmail',async()=>{
        await update('gmail_check');
        if (!app.courseState?.gmailIssue) void app.refreshNotices(true);
      })}>{tr('重试读取','Retry access')}</button>
    {/if}
  </div>
  {@render problem('gmail')}
  {#snippet connectedSource(src: CourseState['sources'][number], title: string)}
    <div class="row">
      <div><strong>{title}</strong><small>{tr('已连接','Connected')}</small></div>
      <button disabled={!!busy} onclick={() => action(src.id, () => remove(src.id))}>
        {armed === src.id ? tr('确认断开','Confirm') : tr('断开','Disconnect')}
      </button>
      {#if armed === src.id}
        <small class="note">{tr('确认后会断开连接并清除此来源的缓存。','Confirm to disconnect and clear this source’s cache.')}</small>
      {:else if src.status && src.status !== 'OK'}
        <small class="note">{src.status}</small>
      {/if}
    </div>
    {@render problem(src.id)}
  {/snippet}
  {#each moodleSources as src (src.id)}
    {@render connectedSource(src, moodleSources.length > 1 ? 'Moodle · ' + src.course : 'Moodle')}
  {:else}
    <div class="row">
      <strong>Moodle</strong>
      <button disabled={!!busy || !account} onclick={() => action('moodle', moodle)}>
        {busy === 'moodle' ? tr('连接中…','Connecting…') : tr('连接','Connect')}
      </button>
    </div>
  {/each}
  {@render problem('moodle')}
  {#each account?.sources.filter(source => source.kind !== 'moodle') ?? [] as src (src.id)}
    {@render connectedSource(src, src.course)}
  {/each}
  <div class="row">
    <strong>{tr('学校日历订阅','University calendar feed')}</strong>
    <button disabled={!!busy} onclick={() => action('campus', async () => {
      if (campus) await app.removeFeed(campus.id);
      else if (await app.addFeed(CAMPUS_FEED, 'campus') !== 'ok') throw new Error(tr('暂时无法获取校园日历。','Could not load the campus calendar.'));
    })}>{campus ? tr('取消订阅','Unsubscribe') : tr('订阅','Subscribe')}</button>
  </div>
  {@render problem('campus')}
  <details class="subscriptions"><summary>{tr('其他订阅方式','Other subscriptions')}</summary>
    <div class="subscription-options">
      <details><summary>{tr('手动连接 Moodle','Connect Moodle manually')}</summary>
      <form onsubmit={(e)=>{e.preventDefault();void action('source',async()=>{await update('add_source',{kind:mode,course,url:link,token});token='';link='';});}}>
      <label>{tr('连接方式','Connection')}<select bind:value={mode}><option value="rss">{tr('课程公告 RSS','Forum RSS')}</option><option value="moodle">{tr('Moodle Web Service token','Moodle web-service token')}</option></select></label>
      {#if mode==='rss'}<label>{tr('课程','Course')}<input bind:value={course} required/></label>{/if}
      <label>{mode==='rss'?tr('论坛 RSS 地址','Forum RSS URL'):tr('Moodle 站点根地址','Moodle site root')}<input type={mode==='rss'?'password':'text'} bind:value={link} placeholder="https://…ncsu.edu/…" required/></label>
      {#if mode==='moodle'}<label>Moodle token<input type="password" bind:value={token} required autocomplete="off"/></label>{/if}
      <p>{tr('学校需开放对应接口。也可以在「课程资料」导入公告邮件或粘贴原文。','Availability depends on the course and school settings. Import an announcement email or paste its text in Library as an alternative.')}</p>
      <button class="secondary" disabled={!!busy}>{tr('连接并读取','Connect & fetch')}</button></form>
      {@render problem('source')}
      </details>
      {@render children()}
    </div>
  </details>
</div>
<style>
  .accounts { display: grid; gap: 8px; }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 100px;
    align-items: center;
    gap: 4px 10px;
  }
  .row > button { box-sizing: border-box; width: 100%; min-height: 30px; line-height: 16px; }
  .row small { margin-top: 2px; }
  .row .note { grid-column: 1 / -1; margin: 0; }
  strong { font-size:13px; font-weight:600; }
  small { display:block; color:var(--muted); font-size:11px; }
  button { background:var(--control); color:var(--ink); padding:6px 9px; border-radius:7px; font-size:12px; }
  button:disabled { opacity:.6; }
  details { color:var(--muted); font-size:12px; }
  .accounts > details > summary {
    display: block;
    list-style: none;
    padding-inline-start: 0;
    cursor: pointer;
  }
  .accounts > details > summary::-webkit-details-marker { display: none; }
  .accounts > details > summary:hover { color: var(--ink); }
  .subscriptions > summary {
    color: var(--ink);
    font-weight: 600;
    cursor: pointer;
  }
  .subscription-options {
    display: grid;
    gap: 4px;
    margin-block-start: 10px;
    margin-inline-start: 4px;
    padding-inline-start: 12px;
    border-inline-start: 1px solid var(--line);
  }
  .subscription-options > :global(details > summary) {
    color: var(--muted);
    font-size: 12px;
    line-height: 20px;
    cursor: pointer;
  }
  form, label { display:grid; gap:5px; }
  form { margin-top:8px; }
  input, select { width:100%; padding:5px; color:var(--ink); background:var(--control); }
  details button { margin-top:6px; }
  p { margin:0; color:var(--warm); font-size:12px; }
</style>
