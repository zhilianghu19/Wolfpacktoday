<script lang="ts">
  import { onMount } from 'svelte';
  import { courseCall, type CampusEvent } from '../lib/course-agent';
  import { app } from '../lib/state.svelte';
  import { call } from '../lib/host';
  import { addDays, dayKey } from '../lib/time';
  const zh = $derived(app.data.settings.lang === 'zh');
  let query = $state(''), start = $state(dayKey(new Date())), end = $state(dayKey(addDays(new Date(),90)));
  let events = $state<CampusEvent[]>([]), busy = $state(false), error = $state(''), loaded = $state(false);
  async function search() {
    if (busy) return;
    busy = true;
    error = '';
    try {
      events = await courseCall<CampusEvent[]>('campus_search',{query,start,end});
      loaded = true;
    } catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; }
  }
  onMount(() => {
    void search();
    const timer = setInterval(() => void search(), 600000);
    return () => clearInterval(timer);
  });
</script>
<form onsubmit={(e)=>{e.preventDefault();void search();}}>
  <label>NC State Get Involved<input bind:value={query} placeholder={zh?'活动、组织或地点（英文）':'Event, organization or place'}/></label>
  <div class="range"><label>{zh?'从':'From'}<input type="date" bind:value={start} required/></label>
  <label>{zh?'至':'To'}<input type="date" bind:value={end} min={start} required/></label></div>
  <button disabled={busy}>{busy?(zh?'查询中…':'Searching…'):(zh?'搜索活动':'Search events')}</button>
</form>
{#if error}<p role="alert">{error}</p>{:else if loaded && !events.length}<p>{zh?'此范围没有匹配的公开活动。':'No matching public events.'}</p>{/if}
{#each events as event (event.id)}
  <article><button class="link" onclick={()=>call('open',{url:event.url})}>{event.title} ↗</button>
  <small>{new Date(event.start).toLocaleString(zh?'zh-CN':'en-US',{dateStyle:'medium',timeStyle:'short'})} · {event.location}</small>
  <small>{event.organization}</small></article>
{/each}
<style>
  form,label {display:grid;gap:5px} form {gap:8px}
  .range {display:flex;gap:8px} .range label {flex:1;min-width:0}
  input,button {font:inherit;color:var(--ink);background:var(--control);border-radius:6px;padding:6px;width:100%}
  article {padding:9px 0;border-bottom:1px solid var(--line)}
  .link {text-align:left;color:var(--accent);background:none;padding:0}
  label,small {font-size:12px} small {display:block;color:var(--muted)}
</style>
