import type { Deadline } from './course-agent';

/** A user-owned save in Google's event editor, independent of application OAuth. */
export function googleDraft(item: Pick<Deadline,'title'|'course'|'due'|'quote'|'source'>): string {
  const allDay = !item.due.includes('T');
  const start = new Date(allDay ? item.due + 'T00:00:00Z' : item.due);
  if (!Number.isFinite(start.getTime())) throw new Error('Invalid deadline.');
  const end = new Date(start.getTime() + (allDay ? 86400000 : 15 * 60000));
  const format = (value: Date) => allDay
    ? value.toISOString().slice(0, 10).replaceAll('-', '')
    : value.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
  const url = new URL('https://calendar.google.com/calendar/render');
  url.search = new URLSearchParams({action:'TEMPLATE', text:[item.course,item.title].filter(Boolean).join(' · '),
    dates:format(start)+'/'+format(end), ctz:'America/New_York', details:item.quote+'\n['+item.source+']'}).toString();
  return url.toString();
}

