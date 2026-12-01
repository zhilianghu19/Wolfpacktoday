import { groupedEntries, reminderParts } from './duplicates';
import type { Assignment, Data, Feed, Task } from './model';
import { addDays, dayKey, fromDayKey, parseIso, startOfDay } from './time';

// Read models for the views: one list of things to do, one timeline of things to attend.

export interface TodoItem {
  aliases?: string[];
  key: string;
  kind: 'canvas' | 'local' | 'calendar';
  title: string;
  course: string | null;
  due: Date | null;
  /** False for a date-only personal task: it is due at the end of that day. */
  timed: boolean;
  done: boolean;
  doneAt: string | null;
  updated: boolean;
  /** The course's Canvas colour, when it has one. */
  color: string | null;
  source: Assignment | Task | Occurrence;
}

export interface Occurrence {
  key: string;
  kind: 'event' | 'feed' | 'deadline' | 'token';
  title: string;
  start: Date;
  end: Date | null;
  allDay: boolean;
  location: string;
  /** Feed name, course code, or null. */
  label: string | null;
  /** The course's Canvas colour, when it has one. */
  color: string | null;
  /** The todo a deadline row opens. */
  todo?: TodoItem;
  feedId?: string;
  reminderKey?: string;
}

/**
 * When a personal task is due. One without a time is due on a day, kept as a day key so it stays that
 * day wherever the computer's clock is set. Older saves kept the day's local midnight as an instant,
 * which read a day early once the clock moved west (Sydney to Shanghai, say): it is read as the nearest
 * local midnight, so a move of up to 12 hours keeps the day.
 */
export function taskDue(t: Pick<Task, 'due' | 'timed'>): Date | null {
  if (t.timed || !t.due) return parseIso(t.due);
  if (/^\d{4}-\d{2}-\d{2}$/.test(t.due)) return fromDayKey(t.due);
  const at = parseIso(t.due);
  return at && startOfDay(new Date(at.getTime() + 12 * 3600e3));
}

function savedTodos(data: Data): TodoItem[] {
  const out: TodoItem[] = [];
  for (const a of Object.values(data.assignments)) {
    if (a.hidden || data.settings.hiddenCourses.includes(a.courseId)) continue;
    out.push({
      key: `a:${a.id}`,
      kind: 'canvas',
      title: a.title,
      course: a.course,
      due: parseIso(a.due),
      timed: true,
      done: a.done,
      doneAt: a.doneAt,
      updated: a.updated,
      color: data.canvas.colors[a.courseId] ?? null,
      source: a,
    });
  }
  for (const t of Object.values(data.tasks)) {
    const due = taskDue(t);
    out.push({
      key: `t:${t.id}`,
      kind: 'local',
      title: t.title,
      course: null,
      due: due && !t.timed ? new Date(due.getFullYear(), due.getMonth(), due.getDate(), 23, 59, 59) : due,
      timed: t.timed,
      done: t.done,
      doneAt: t.doneAt,
      updated: false,
      color: null,
      source: t,
    });
  }
  return out;
}

export function byDue(a: TodoItem, b: TodoItem): number {
  if (a.due && b.due) return a.due.getTime() - b.due.getTime() || a.title.localeCompare(b.title);
  if (a.due) return -1;
  if (b.due) return 1;
  return a.title.localeCompare(b.title);
}

export function dueStillAhead(item: TodoItem, now: Date): boolean {
  return item.due === null || item.due >= now;
}

/** The courses some work comes from, for a course filter, so no choice there is ever empty. */
export function coursesOf(items: TodoItem[]): { code: string; color: string | null }[] {
  const seen = new Map<string, string | null>();
  for (const i of items) if (i.course) seen.set(i.course, i.color);
  return [...seen].sort(([a], [b]) => a.localeCompare(b)).map(([code, color]) => ({ code, color }));
}

/** Open work still ahead, soonest first. Overdue work is the task list's job, not the glance. */
export function upcomingDeadlines(items: TodoItem[], now: Date): TodoItem[] {
  return items.filter((t) => !t.done && t.due && t.due > now).sort(byDue);
}

export type Bucket = 'overdue' | 'today' | 'tomorrow' | 'week' | 'later' | 'undated';

export function bucketOf(item: TodoItem, now: Date): Bucket {
  if (!item.due) return 'undated';
  if (item.due < now) return 'overdue';
  const today = startOfDay(now);
  const day = startOfDay(item.due).getTime();
  if (day === today.getTime()) return 'today';
  if (day === addDays(today, 1).getTime()) return 'tomorrow';
  if (day < addDays(today, 7).getTime()) return 'week';
  return 'later';
}

/**
 * A feed from the connected Canvas itself. Its events now come straight from Canvas, so the feed is
 * neither synced nor shown.
 */
export function isCanvasFeed(data: Data, feed: Feed): boolean {
  return data.canvas.host !== null && feed.host === data.canvas.host;
}

function calendarEntries(data: Data, from?: Date, to?: Date): Occurrence[] {
  const out: Occurrence[] = [];
  const inRange = (start: Date, end: Date | null) => (!to || start < to) && (!from || (end ?? start) >= from);
  const hidden = new Set(data.hiddenEvents);

  for (const e of Object.values(data.events)) {
    const start = e.allDay ? fromDayKey(e.start) : parseIso(e.start);
    if (!start) continue;
    const end = e.end ? (e.allDay ? fromDayKey(e.end) : parseIso(e.end)) : null;
    if (inRange(start, end)) out.push({ key: `e:${e.id}`, kind: 'event', title: e.title, start, end, allDay: e.allDay, location: e.location, label: null, color: null });
  }
  if (data.canvas.host) {
    for (const e of data.canvasEvents) {
      const key = `c:${e.id}`;
      if (hidden.has(key) || (e.courseId && data.settings.hiddenCourses.includes(e.courseId))) continue;
      const start = e.allDay ? fromDayKey(e.start) : parseIso(e.start);
      if (!start) continue;
      const end = e.end ? parseIso(e.end) : null;
      const color = e.courseId ? (data.canvas.colors[e.courseId] ?? null) : null;
      if (inRange(start, end)) out.push({ key, kind: 'feed', title: e.title, start, end, allDay: e.allDay, location: e.location, label: e.course, color });
    }
  }
  const calendars = data.feeds.filter(feed => !isCanvasFeed(data, feed))
    .map(feed => ({ id: feed.id, name: feed.name, events: data.feedEvents[feed.id] ?? [] }));
  for (const feed of [...calendars, ...(data.googleAgenda?.groups ?? [])]) {
    for (const e of feed.events) {
      const key = `f:${feed.id}:${e.key}`;
      if (hidden.has(key)) continue;
      const start = e.allDay ? fromDayKey(e.start) : parseIso(e.start);
      if (!start) continue;
      const end = e.end ? (e.allDay ? fromDayKey(e.end) : parseIso(e.end)) : null;
      if (inRange(start, end)) out.push({ key, kind: 'feed', title: e.title, start, end, allDay: e.allDay, location: e.location, label: feed.name, color: null, feedId: feed.id });
    }
  }
  return out;
}

function ruleCategory(event: Occurrence, campusFeeds: Set<string>): 'schedule' | 'task' | null {
  if (event.feedId && campusFeeds.has(event.feedId)) return 'schedule';
  const title = event.title;
  if (/\b(?:no class(?:es)?|class cancel(?:led|ed)|exam week|office hours?|appointments?|review session|study session|exam review|practice session|exam prep|eye exam|physical exam|dental exam)\b|不上课|停课|答疑|预约|复习课/i.test(title)) return 'schedule';
  return /\b(?:exam(?:ination)?s?|mid[- ]?terms?|finals|quiz(?:zes)?|homework|hw\s*\d+|problem set|assignment|deadline)\b|\b(?:paper|project|report|essay|lab|hw)\b.*\bdue\b|考试|期中考|期末考|作业|测验|截止/i.test(title) ? 'task' : null;
}

export function categorySignature(event: Occurrence): string {
  return JSON.stringify([event.title, dayKey(event.start), event.allDay, event.location, event.label]);
}

function reviewedCategory(data: Data, event: Occurrence) {
  const saved = data.calendarCategories?.[event.key];
  return saved && saved.signature === categorySignature(event) ? saved.category : null;
}

function academicTask(data: Data, event: Occurrence, campuses: Set<string>): boolean {
  return (ruleCategory(event, campuses) ?? reviewedCategory(data, event)) === 'task';
}

export function reviewCandidates(data: Data, entries: Occurrence[], version?: string): Occurrence[] {
  const campuses = campusFeeds(data);
  return entries.filter(event => (event.kind === 'event' || event.kind === 'feed')
    && !ruleCategory(event, campuses) && (version === undefined
      ? !reviewedCategory(data, event)
      : data.calendarReviewVersions?.[event.key] !== version + categorySignature(event)));
}

function campusFeeds(data: Data): Set<string> {
  return new Set(data.feeds.filter(feed => feed.source === 'campus').map(feed => feed.id));
}

function calendarTodo(data: Data, event: Occurrence): TodoItem {
  const key = 'calendar:' + event.key;
  const completions=data.calendarTaskCompletions;
  const doneAt = (completions?.[key] ?? (event.reminderKey && completions?.['calendar:'+event.reminderKey])) || null;
  const due = event.allDay ? new Date(addDays(event.start, 1).getTime() - 1) : event.start;
  return {key, kind: 'calendar', title: event.title, course: event.label, due, timed: !event.allDay,
    done: !!doneAt, doneAt, updated: false, color: event.color, source: event};
}

export function plannerEntries(data: Data, saved = savedTodos(data)): Occurrence[] {
  const campuses = campusFeeds(data);
  const entries = calendarEntries(data).flatMap(event=>{
    if (!academicTask(data,event,campuses)) return [event];
    const titles = event.kind==='feed' ? reminderParts(event.title) : [event.title];
    return titles.map(title=>{
      const item = {...event,title};
      if (titles.length>1) {
        item.reminderKey=event.key;
        item.key=event.key+'#part='+encodeURIComponent(title.trim().toLowerCase());
      }
      // Calendars often encode a due date as a midnight-to-midnight block or a 00:00–23:59 reminder.
      if (!item.allDay && item.end && +item.start===+startOfDay(item.start)) {
        if (+item.end===+addDays(item.start,1)) item.allDay=true;
        else if (dayKey(item.end)===dayKey(item.start) && item.end.getHours()===23 && item.end.getMinutes()===59) {
          item.start=item.end;
          item.end=null;
        }
      }
      item.todo=calendarTodo(data,item);
      return item;
    });
  });
  for (const t of saved) {
    if (t.due) entries.push({key:'d:'+t.key,kind:'deadline',title:t.title,start:t.due,end:null,allDay:!t.timed,
      location:'',label:t.course,color:t.color,todo:t});
  }
  return entries;
}

function planner(data: Data) {
  const saved = savedTodos(data);
  const tasks = saved.filter(t=>!t.due);
  const events = groupedEntries(plannerEntries(data,saved),data.duplicateDecisions).map(group=>{
    const primary=group[0];
    const items=group.flatMap(e=>e.todo ? [e.todo] : []);
    if (!items.length) return primary;
    const completed=items.find(item=>item.done);
    const todo={...items[0],done:!!completed,doneAt:completed?.doneAt ?? null,
      updated:items.some(i=>i.updated),aliases:items.map(i=>i.key)};
    tasks.push(todo);
    return {...primary,todo};
  });
  return {tasks,events};
}

export function todos(data: Data): TodoItem[] { return planner(data).tasks; }

export function homeSchedule(data: Data, now: Date): Occurrence[] {
  const until=addDays(now,60);
  return planner(data).events.filter(e=>!e.todo && e.start<until &&
    (e.start>=now || (e.end ?? (e.allDay?addDays(e.start,1):e.start))>now)).sort((a,b)=>a.start.getTime()-b.start.getTime());
}

export function occurrences(data: Data, from: Date, to: Date): Occurrence[] {
  const out = planner(data).events.filter(e=>!e.todo?.done && e.start<to && (e.end ?? e.start)>=from);
  if (data.canvas.host && data.canvas.tokenExpires) {
    const start = fromDayKey(data.canvas.tokenExpires);
    if (start>=from && start<to) out.push({ key: 'token', kind: 'token', title: '', start, end: null, allDay: true, location: '', label: null, color: null });
  }
  return out.sort(byStart);
}

function byStart(a: Occurrence, b: Occurrence): number {
  if (a.allDay !== b.allDay) return a.allDay ? -1 : 1;
  return a.start.getTime() - b.start.getTime() || a.title.localeCompare(b.title);
}

/** Everything touching one local day: all-day items first, then by time. */
export function dayAgenda(data: Data, day: Date): Occurrence[] {
  const start = startOfDay(day);
  const end = addDays(start, 1);
  return occurrences(data, start, end).filter((o) => {
    if (o.allDay && o.end) return o.start < end && o.end > start;
    return o.start >= start && o.start < end || (o.end !== null && o.start < start && o.end > start);
  });
}

/** Timed events from the one in progress onwards, over the next two months. */
export function upcomingEvents(data: Data, now: Date): Occurrence[] {
  return occurrences(data, now, addDays(now, 60)).filter(
    (o) => (o.kind === 'event' || o.kind === 'feed') && !o.allDay && (o.start >= now || (o.end !== null && o.end > now)),
  );
}

export interface DayMarks {
  events: number;
  deadlines: number;
}

export function monthMarks(data: Data, days: Date[]): Map<string, DayMarks> {
  const marks = new Map<string, DayMarks>();
  const from = startOfDay(days[0]);
  const to = addDays(startOfDay(days[days.length - 1]), 1);
  for (const o of occurrences(data, from, to)) {
    // A timed event over several days marks each of them, as the day lists show it on each; one ending
    // at midnight does not mark the day it ends on. Walked from the first day shown, not from its start.
    const lastDay = o.end ? (o.allDay ? addDays(o.end, -1) : new Date(o.end.getTime() - 1)) : o.start;
    for (let d = startOfDay(o.start < from ? from : o.start); d <= lastDay && d < to; d = addDays(d, 1)) {
      const key = dayKey(d);
      const m = marks.get(key) ?? { events: 0, deadlines: 0 };
      if (o.todo || o.kind === 'token') m.deadlines++;
      else m.events++;
      marks.set(key, m);
    }
  }
  return marks;
}

export function focusSeconds(data: Data, task: string | null, since?: Date): number {
  return data.focus
    .filter((s) => (task === null || s.task === task) && (!since || (parseIso(s.start) ?? since) >= since))
    .reduce((sum, s) => sum + s.seconds, 0);
}
