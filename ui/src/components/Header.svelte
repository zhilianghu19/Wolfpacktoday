<script lang="ts">
  import { app } from '../lib/state.svelte';
  import { todos } from '../lib/agenda';
  import { dismiss } from '../lib/dismiss';
  import { call } from '../lib/host';
  import { t, timeOrDate } from '../lib/i18n';
  import { daysBetween, fromDayKey, parseIso } from '../lib/time';
  import { easeOut, fade, move, type Frame } from '../lib/motion';
  import Icon from './Icon.svelte';
  import Nav from './Nav.svelte';

  let { frame }: { frame: Frame } = $props();

  let menu = $state(false);
  const tokenDays = $derived(
    app.data.canvas.host && app.data.canvas.tokenExpires ? daysBetween(app.now, fromDayKey(app.data.canvas.tokenExpires)) : null,
  );
  const tokenNotice = $derived(
    tokenDays === null || tokenDays > 14 ? null : tokenDays < 0 ? t('token.expired') : tokenDays === 0 ? t('token.today') : t('token.soon', { n: tokenDays }),
  );

  const timer = $derived(app.data.timer);
  const timerLeft = $derived.by(() => {
    if (!timer) return '';
    const s = timer.endsAt ? Math.max(0, Math.ceil((timer.endsAt - app.now.getTime()) / 1000)) : timer.remaining;
    return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  });

  const last = $derived(parseIso(app.lastSync));
  let online = $state(navigator.onLine);
  const error = $derived(online ? (app.syncing ? null : app.syncError) : 'network');
  const status = $derived(
    app.syncing && online
      ? t('sync.syncing')
      : error
        ? (online ? app.syncIssueText : t('sync.network'))
        : last
          ? t('sync.last', { t: timeOrDate(last, app.now) })
          : t('sync.never'),
  );

  // The countdown belongs to the focus view while that view is on show.
  const focusing = $derived(!!timer && (app.tab !== 'focus' || app.pages.length > 0));
  const work = $derived(todos(app.data).filter((i) => i.updated).length);
  const news = $derived(app.newAnnouncements);
  function open(kind: 'assistant' | 'settings' | 'announcements') {
    menu = false;
    if (app.pages.at(-1)?.kind !== kind) app.push({ kind });
  }

  function openWork() {
    app.tasksFilter = 'updated';
    app.go('tasks');
  }

  // A rejected token is not fixed by trying again: the press goes where it can be replaced.
  function press() {
    if (error !== 'token') void app.sync(true);
    else open('settings');
  }

</script>

<svelte:window ononline={() => (online = true)} onoffline={() => (online = false)} />
<header class="head" style:width="{frame.w}px" style:--resize="{frame.ms}ms">
  <button class="sync" class:warning={!!error && error!=='moodle-partial'} class:busy={app.syncing && online}
    aria-label={status + ' · ' + t(error === 'token' ? 'canvas.replace' : 'sync.now')}
    title={status + ' · ' + t(error === 'token' ? 'canvas.replace' : 'sync.now')} onclick={press}>
    <Icon name={error && error!=='moodle-partial' ? 'alert' : 'sync'} size={15} />
  </button>
  {#if app.tabBarAway}<div></div>{:else}<Nav />{/if}
  <div class="actions">
    <div class="anchor">
      <button class="more" class:on={menu} aria-label={t('more')} aria-expanded={menu} onclick={() => (menu = !menu)}>
        <Icon name="more" size={16} />
      </button>
      {#if menu}
        <div class="menu" use:dismiss={() => (menu = false)} in:move={{ y: -6, scale: 0.97, duration: 220, easing: easeOut }} out:fade={{ duration: 110 }}>
          {#if tokenNotice}<button onclick={() => open('settings')}>{tokenNotice}</button>{/if}
          <button onclick={() => { menu = false; app.go('focus'); }}>{t('tab.focus')}{#if focusing} · {timerLeft}{/if}</button>
          {#if work}<button onclick={() => { menu = false; openWork(); }}>{t('today.updated', { n: work })}</button>{/if}
          {#if app.data.canvas.host || news}
            <button onclick={() => open('announcements')}
              >{t('news.title')}{#if app.newAnnouncements}<span class="count num">{app.newAnnouncements}</span>{/if}</button
            >
          {/if}
          <button onclick={() => open('settings')}>{t('menu.settings')}</button>
          <button
            onclick={() => {
              menu = false;
              void call('hide');
            }}>{t('menu.hide')}</button
          >
        </div>
      {/if}
    </div>
  </div>
</header>

<style>
  .head {
    position: absolute;
    top: 0;
    left: 0;
    height: var(--head);
    display: grid;
    grid-template-columns: 28px minmax(0, 1fr) 28px;
    align-items: center;
    gap: 6px;
    padding: 0 8px;
    border-bottom: 1px solid var(--line);
    transition: width var(--resize) var(--ease-morph);
    z-index: 5;
  }
  .sync {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    color: var(--muted);
  }
  .sync:hover { background: var(--control-hover); }
  .sync.warning { color: var(--warm); }
  .sync.busy :global(.icon) { animation: spin 0.9s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }

  .actions {
    display: flex;
    align-items: center;
  }

  .anchor {
    position: relative;
  }

  /* Round, as the sync capsule across the bar: in the card's corner, a curve concentric with the
     card's (26pt on the Mac, 4pt above the button and 10pt beside it) is already past half its side. */
  .more {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    color: var(--muted);
    transition: background-color var(--t-micro), color var(--t-micro);
  }

  .more:hover,
  .more.on {
    color: var(--ink);
    background: var(--control-hover);
  }

  .menu {
    position: absolute;
    top: 34px;
    right: 0;
    min-width: 150px;
    padding: 5px;
    border-radius: 12px;
    background: var(--raised);
    box-shadow: var(--shadow-pop);
    transform-origin: top right;
    z-index: 20;
  }

  .menu button {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    padding: 7px 10px;
    border-radius: 7px;
    text-align: left;
    white-space: nowrap;
  }

  .menu button:hover {
    background: var(--control-hover);
  }

  .count {
    min-width: 18px;
    margin-left: auto;
    padding: 0 5px;
    border-radius: 9px;
    font-size: 11px;
    font-weight: 650;
    line-height: 18px;
    text-align: center;
    color: var(--accent-ink);
    background: var(--accent);
  }
</style>
