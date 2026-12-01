<script lang="ts">
  import { app } from '../lib/state.svelte';
  import { byDue, dueStillAhead, homeSchedule, todos } from '../lib/agenda';
  import { dayKey, hhmm } from '../lib/time';
  import { monthDay, t } from '../lib/i18n';
  import Assistant from './Assistant.svelte';
  import Icon from '../components/Icon.svelte';

  const zh = $derived(app.data.settings.lang === 'zh');
  // Refresh the schedule on the minute while the focus timer may tick every second.
  const minute = $derived(Math.floor(app.now.getTime() / 60000));
  const schedule = $derived(homeSchedule(app.data, new Date(minute * 60000)));
  const tasks = $derived(todos(app.data).filter(item => !item.done && dueStillAhead(item, app.now)).sort(byDue));

  function stamp(date: Date, timed: boolean) {
    const day = dayKey(date) === dayKey(app.now) ? (zh ? '今天' : 'Today') : monthDay(date);
    return timed ? day + ' · ' + hhmm(date) : day;
  }
  function calendar(date: Date) {
    app.calendarDay = date;
    app.go('calendar');
  }
</script>

<div class="home">
  <div class="columns">
    <section aria-label={zh ? '日程' : 'Schedule'}>
      <header><h2><button onclick={() => calendar(app.now)}>{zh ? '日程' : 'Schedule'}</button></h2></header>
      <div class="items scroll" role="region" aria-label={zh ? '近期日程' : 'Upcoming schedule'}>
        {#each schedule as event (event.key)}
          <button class="item" onclick={() => calendar(event.start)} title={event.title}>
            <span class="meta">{stamp(event.start, !event.allDay)}{event.allDay ? ' · ' + t('cal.allDay') : ''}</span>
            <span class="name">{event.title}</span>
          </button>
        {:else}<p>{t('today.noEvent')}</p>{/each}
      </div>
    </section>
    <section aria-label={t('tab.tasks')}>
      <header>
        <h2><button onclick={() => {app.tasksFilter='todo';app.go('tasks');}}>{t('tab.tasks')}</button></h2>
        <button class="add" aria-label={t('tasks.new')} title={t('tasks.new')} onclick={() => app.push({kind:'taskEdit',id:null})}><Icon name="plus" size={14}/></button>
      </header>
      <div class="items scroll" role="region" aria-label={zh ? '未完成任务' : 'Open tasks'}>
        {#each tasks as item (item.key)}
          <button class="item" onclick={() => app.openTask(item.key)} title={item.title}>
            <span class="meta">{item.due ? stamp(item.due, item.timed) : t('detail.noDue')}</span>
            <span class="name">{item.title}</span>
          </button>
        {:else}<p>{zh ? '没有未完成的任务' : 'No open tasks'}</p>{/each}
      </div>
    </section>
  </div>
  <Assistant embedded />
</div>

<style>
  .home { padding:14px 12px 10px; display:grid; gap:12px; }
  .columns { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }
  section { min-width:0; }
  section + section { border-inline-start:1px solid var(--line); padding-inline-start:10px; }
  section:first-child { padding-inline-end:9px; }
  header { display:flex; align-items:center; justify-content:space-between; min-height:25px; margin-bottom:3px; }
  h2 { margin:0; font-size:15px; }
  h2 button { font:inherit; font-weight:650; }
  .add { display:grid; place-items:center; width:24px; height:24px; border-radius:6px; color:var(--muted); }
  .items { height:174px; overflow:auto; }
  .item { display:grid; width:100%; text-align:start; gap:2px; padding:6px 3px; border-radius:5px; }
  .meta,p { color:var(--muted); font-size:11px; }
  .name { font-size:12px; font-weight:550; line-height:1.35; overflow-wrap:anywhere; }
  .item:hover,.add:hover { background:var(--control); }
</style>
