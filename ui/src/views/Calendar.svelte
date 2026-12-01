<script lang="ts">
  import { app } from '../lib/state.svelte';
  import { dayAgenda, monthMarks, type Occurrence } from '../lib/agenda';
  import { dueLabel, monthDay, monthTitle, t, weekdayLong } from '../lib/i18n';
  import { addDays, addMonths, dayKey, hhmm, weekDays, startOfDay } from '../lib/time';
  import { easeOut, fade, move } from '../lib/motion';
  import { stepper } from '../lib/wheel';
  import Icon from '../components/Icon.svelte';
  import MonthGrid from '../components/MonthGrid.svelte';

  const selected = $derived(startOfDay(app.calendarDay));
  const now = $derived(app.now);
  const zh = $derived(app.data.settings.lang === 'zh');
  const marks = $derived(monthMarks(app.data, weekDays(selected)));
  const agenda = $derived(dayAgenda(app.data, selected));
  const groups = $derived([
    { label: zh ? '日程' : 'Schedule', rows: agenda.filter(o => !o.todo && o.kind !== 'token') },
    { label: t('tab.tasks'), rows: agenda.filter(o => o.todo || o.kind === 'token') }
  ]);
  const isToday = $derived(dayKey(selected) === dayKey(now));
  let dayDirection = $state(1);

  function select(day: Date) {
    dayDirection = day >= selected ? 1 : -1;
    app.calendarDay = startOfDay(day);
  }

  function shift(n: number) {
    const month = addMonths(selected, n);
    const last = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
    month.setDate(Math.min(selected.getDate(), last));
    select(month);
  }

  function shiftWeek(n: number) { select(addDays(selected, 7 * n)); }
  const turn = stepper(shiftWeek, { axis: 'x' });
  function wheel(e: WheelEvent) {
    e.preventDefault();
    turn(e);
  }

  function time(o: Occurrence): string {
    if (o.allDay) return t('cal.allDay');
    if (o.start < selected) return '…';
    return hhmm(o.start);
  }

  // The time is already beside it, so a deadline says whose it is and that it is due, or how late.
  function meta(o: Occurrence): string {
    if (o.todo) {
      const due = dueLabel(o.start, now, !o.allDay);
      return [o.label ? o.label : t('tasks.personal'), due.tone === 'overdue' ? due.text : t('cal.due')].join(' · ');
    }
    const parts: string[] = [];
    if (!o.allDay && o.end) parts.push(`${hhmm(o.start)}–${hhmm(o.end)}`);
    // Where it is matters more than which feed it came from.
    if (o.location) parts.push(o.location);
    else if (o.label) parts.push(o.label);
    return parts.join(' · ');
  }

  // What the user made here opens for editing; what came from Canvas or a feed only reads.
  function editableGoogle(o: Occurrence) {
    return !!o.feedId && o.feedId === app.courseState?.googleGroup && /^ac[0-9a-f]{32}$/.test(o.key.split(':').at(-1) ?? '');
  }
  const opens = (o: Occurrence) => !!o.todo || o.kind !== 'feed' || editableGoogle(o);

  function open(o: Occurrence) {
    if (o.kind === 'deadline' && o.todo) app.openTask(o.todo.key);
    else if (o.kind === 'event') app.push({ kind: 'event', day: dayKey(o.start), id: o.key.slice(2) });
    else if (editableGoogle(o)) app.push({kind:'event', day:dayKey(o.start), id:o.key.split(':').at(-1), group:o.feedId});
    else if (o.todo) app.openTask(o.todo.key);
    else if (o.kind === 'token') app.push({ kind: 'settings' });
  }
</script>

<div class="calendar">
  <header>
    <h2>{monthTitle(selected)}</h2>
    <div class="nav">
      {#if !isToday}
        <button class="today-btn" transition:fade={{ duration: 150 }} onclick={() => select(now)}>{t('cal.today')}</button>
      {/if}
      <button class="icon-btn" aria-label={t('cal.prev')} onclick={() => shift(-1)}><Icon name="left" size={17} /></button>
      <button class="icon-btn" aria-label={t('cal.next')} onclick={() => shift(1)}><Icon name="right" size={17} /></button>
    </div>
  </header>

  <div class="week-strip" onwheel={wheel}>
    <button class="week-step" aria-label={zh ? '上一周' : 'Previous week'} onclick={() => shiftWeek(-1)}><Icon name="left" size={12}/></button>
    <MonthGrid week month={selected} {selected} today={now} {marks} direction={dayDirection} onselect={select} onopen={(d) => app.push({ kind: 'event', day: dayKey(d) })} />
    <button class="week-step" aria-label={zh ? '下一周' : 'Next week'} onclick={() => shiftWeek(1)}><Icon name="right" size={12}/></button>
  </div>

  <section class="agenda">
    <div class="agenda-head">
      <span class="agenda-title">
        {monthDay(selected)} {weekdayLong(selected)}{#if isToday}<span class="today-tag">· {t('cal.today')}</span>{/if}
      </span>
      <button class="new" onclick={() => app.push({ kind: 'event', day: dayKey(selected) })}>
        <Icon name="plus" size={14} />{t('event.new')}
      </button>
    </div>

    <div class="list scroll">
      {#key dayKey(selected)}
        <div class="day-items" in:move={{ x: 14 * dayDirection, duration: 340, easing: easeOut }}>
          {#each groups as group (group.label)}
            {#if group.rows.length}
              <h3>{group.label}</h3>
              {#each group.rows as o (o.key)}
            <!-- svelte-ignore a11y_no_noninteractive_tabindex (it is a button whenever it takes focus) -->
            <div
              class="item"
              class:opens={opens(o)}
              role={opens(o) ? 'button' : undefined}
              tabindex={opens(o) ? 0 : undefined}
              onclick={() => open(o)}
              onkeydown={(e) => e.key === 'Enter' && e.target === e.currentTarget && open(o)}
              out:move={{ x: 24, duration: 200 }}
            >
              <span class="time num">{time(o)}</span>
              <span class="bar" data-kind={o.todo ? 'deadline' : o.kind} style:--course={o.color}></span>
              <span class="body">
                <span class="title ellipsis">{o.kind === 'token' ? t('token.event') : o.title}</span>
                {#if meta(o)}<span class="meta ellipsis">{meta(o)}</span>{/if}
              </span>
              {#if o.kind === 'event' || o.kind === 'feed'}
                <button
                  class="remove"
                  aria-label={t(o.kind === 'event' ? 'cal.delete' : 'cal.hide')}
                  title={t(o.kind === 'event' ? 'cal.delete' : 'cal.hide')}
                  onclick={(e) => {
                    e.stopPropagation();
                    app.removeOccurrence(o.key);
                  }}><Icon name={o.kind === 'event' ? 'trash' : 'hide'} size={15} /></button
                >
              {/if}
            </div>
              {/each}
            {/if}
          {/each}
          {#if !agenda.length}<p class="empty">{t('cal.empty')}</p>{/if}
        </div>
      {/key}
    </div>
  </section>
</div>

<style>
  .calendar {
    display: flex;
    flex-direction: column;
    height: 100%;
  }

  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 18px 8px 23px;
  }

  h2 {
    margin: 0;
    font-size: 22px;
    font-weight: 650;
    letter-spacing: -0.3px;
  }

  .nav {
    display: flex;
    align-items: center;
    gap: 2px;
  }

  .today-btn {
    height: 26px;
    margin-right: 4px;
    padding: 0 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    color: var(--accent);
    background: var(--accent-soft);
  }

  .icon-btn {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: 8px;
    color: var(--muted);
    transition: background-color var(--t-micro), color var(--t-micro);
  }

  .icon-btn:hover {
    color: var(--ink);
    background: var(--control-hover);
  }

  .week-strip {
    display:grid; grid-template-columns:18px minmax(0,1fr) 18px; align-items:center; padding:0 4px;
  }

  .week-step { height:36px; display:grid; place-items:center; border-radius:6px; color:var(--muted); }
  .week-step:hover { background:var(--control); }
  h3 { font-size:11px; color:var(--muted); margin:10px 12px 2px; }
  .agenda {
    flex: 1;
    display: flex;
    flex-direction: column;
    min-height: 0;
    margin-top: 6px;
    border-top: 1px solid var(--line);
  }

  .agenda-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 18px 4px 23px;
  }

  .agenda-title {
    font-size: 12.5px;
    font-weight: 600;
  }

  .today-tag {
    margin-left: 5px;
    color: var(--accent);
  }

  .new {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    height: 26px;
    padding: 0 9px 0 7px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--accent);
    transition: background-color var(--t-micro);
  }

  .new:hover {
    background: var(--accent-soft);
  }

  .list {
    position: relative;
    flex: 1;
    padding: 2px 6px 16px 8px;
  }

  .item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 7px 8px 7px 12px;
    border-radius: var(--radius-m);
    transition: background-color var(--t-micro);
  }

  .item.opens:hover {
    background: var(--control);
  }

  /* "All day" fills 38 of these 40px in English: it must never fall onto two lines. */
  .time {
    width: 40px;
    flex: none;
    font-size: 12px;
    color: var(--muted);
    white-space: nowrap;
  }

  /* A Canvas item's bar is its course's Canvas colour; the rest keep their kind's. */
  .bar {
    align-self: stretch;
    width: 3px;
    flex: none;
    border-radius: 3px;
    background: var(--course-lit, var(--accent));
  }

  .bar[data-kind='feed'] {
    background: var(--course-lit, color-mix(in srgb, var(--accent) 55%, transparent));
  }

  .bar[data-kind='deadline'],
  .bar[data-kind='token'] {
    background: var(--course-lit, var(--warm));
  }

  .body {
    display: grid;
    flex: 1;
    min-width: 0;
  }

  .title {
    font-size: 13px;
    font-weight: 500;
  }

  .meta {
    font-size: 11.5px;
    color: var(--muted);
  }

  .remove {
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    flex: none;
    border-radius: 7px;
    color: var(--muted);
    opacity: 0;
    transition: opacity var(--t-micro), background-color var(--t-micro);
  }

  .item:hover .remove,
  .remove:focus-visible {
    opacity: 1;
  }

  .remove:hover {
    color: var(--ink);
    background: var(--control-hover);
  }

  .empty {
    margin: 0;
    padding: 18px 22px;
    font-size: 12.5px;
    color: var(--muted);
  }
</style>
