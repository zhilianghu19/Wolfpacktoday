<script lang="ts">
  import { todos } from '../lib/agenda';
  import { app, TABS } from '../lib/state.svelte';
  import { t } from '../lib/i18n';

  const updates = $derived(todos(app.data).some(item => item.updated));
</script>

<nav class="tabs" aria-label={app.data.settings.lang === 'zh' ? '主导航' : 'Main navigation'}>
  {#each TABS.filter(tab => tab !== 'focus') as tab (tab)}
    <button class:active={app.tab === tab} aria-current={app.tab === tab ? 'page' : undefined} onclick={() => app.go(tab)}>
      {t(`tab.${tab}`)}
      {#if tab === 'tasks' && updates}<i class="badge"></i>{/if}
    </button>
  {/each}
</nav>

<style>
  .tabs {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    align-items: center;
    gap: 2px;
    min-width: 0;
  }
  button {
    position: relative;
    height: 28px;
    padding: 0 2px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 500;
    color: var(--muted);
  }
  button:hover { color: var(--ink); background: var(--control-hover); }
  button.active { color: var(--ink); background: var(--pill); font-weight: 650; }
  .badge {
    position: absolute;
    top: 5px;
    right: 3px;
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: var(--accent);
  }
</style>