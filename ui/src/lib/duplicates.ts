import type { Occurrence } from './agenda';
import { addDays, dayKey, startOfDay } from './time';

function normal(text: string) {
  return text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
}

// Strip catalogue metadata before comparing assignment numbers (e.g. section 001, Fall 2026).
const coursePrefix = /^\s*[A-Z]{2,4}[ -]?\d{3}\b(?:\s*\(\d{3}\)|-\d{3}\b)?(?:\s+(?:fall|spring|summer|winter)\s+\d{4})?\s*[·:–—-]?\s*/i;
const workType = /\b(?:quiz(?:zes)?|lab|exam|midterm|homework|assignment|project|report|essay|problem set|worksheet|presentation)\b/i;

export function reminderParts(title: string): string[] {
  const prefix=title.match(coursePrefix)?.[0] ?? '';
  const body=title.slice(prefix.length);
  // An ampersand between chapter numbers belongs to the quiz, not to the list of deliverables.
  const parts=body.split(/\s*(?:\+|;|&(?!\s*\d)|\band\b(?!\s*\d))\s*/i);
  if (parts.length<2 || !parts.every(p=>workType.test(p))) return [title];
  if (new Set(parts.map(normal)).size!==parts.length) return [title];
  return parts.map(part=>coursePrefix.test(part) ? part.trim() : prefix+part.trim());
}

const assignmentName = (title:string) => normal(title.replace(coursePrefix,'')).replace(/\s+due$/,'');

function dateOnly(e: Occurrence) {
  return e.allDay || (e.start.getTime()===startOfDay(e.start).getTime() &&
    e.end?.getTime()===addDays(e.start,1).getTime());
}

function course(e: Occurrence) {
  return (e.title+' '+(e.label ?? '')).match(/\b([A-Z]{2,4})[ -]?(\d{3})(?!\d)/i)?.slice(1).join('').toUpperCase();
}

function competingDueTimes(a:Occurrence,b:Occurrence) {
  return !dateOnly(a) && !dateOnly(b) && +a.start!==+b.start;
}

function compatible(a: Occurrence,b: Occurrence) {
  const ca=course(a), cb=course(b);
  if (ca && cb && ca!==cb) return false;
  const section=(e:Occurrence) => (e.title+' '+(e.label ?? '')).match(/\b[A-Z]{2,4}[ -]?\d{3}\s*(?:\((\d{3})\)|-(\d{3})\b)/i)?.slice(1).find(Boolean);
  const sa=section(a), sb=section(b);
  if (sa && sb && sa!==sb) return false;
  if (a.location && b.location && normal(a.location)!==normal(b.location)) return false;
  if (competingDueTimes(a,b)) {
    const official = (e:Occurrence) => e.key.startsWith('d:t:moodle-') || e.todo?.kind==='canvas';
    const reminder = official(a) ? b : a;
    if (!(official(a) || official(b)) || reminder.todo?.kind!=='calendar' || !ca || ca!==cb ||
      ![a,b].every(e=>workType.test(e.title) && !/\b(?:exam|midterm|final|session|office hours)\b/i.test(e.title))) return false;
  }
  const span = (e:Occurrence) => e.end?.getTime() ?? addDays(startOfDay(e.start),1).getTime();
  if (dateOnly(a) && dateOnly(b) && span(a)!==span(b)) return false;
  if (dateOnly(a)!==dateOnly(b)) {
    const day = dateOnly(a)?a:b;
    if (span(day)>addDays(startOfDay(day.start),1).getTime()) return false;
  }
  if (!dateOnly(a) && !dateOnly(b) && a.end && b.end && a.end.getTime()!==b.end.getTime()) return false;
  const numbers = (s:string):string[] => assignmentName(s).match(/\b\d+\b/g) ?? [];
  const x=numbers(a.title), y=numbers(b.title);
  return !x.length || !y.length || (y.every(n=>x.includes(n)) && x.every(n=>y.includes(n)));
}

function holiday(e: Occurrence) {
  if (!dateOnly(e)) return '';
  return normal(e.title).match(/^(.+) (?:holiday|day)$/)?.[1] ?? '';
}

function sameTitle(a: Occurrence,b: Occurrence) {
  if (competingDueTimes(a,b)) return false;
  const name=normal(a.title);
  if (holiday(a) && holiday(a)===holiday(b)) return true;
  if (a.todo && b.todo && course(a) && course(a)===course(b) &&
      assignmentName(a.title) && assignmentName(a.title)===assignmentName(b.title)) return true;
  if (!name || name!==normal(b.title)) return false;
  return a.label===b.label || !!course(a) && course(a)===course(b) ||
    (!a.label || !b.label) || name.split(' ').length>=3;
}

function signature(e: Occurrence) {
  return [e.key,e.title,e.label,e.start.getTime(),e.end?.getTime(),e.allDay,e.location];
}
function pairKey(a: Occurrence,b: Occurrence) {
  return JSON.stringify(a.key<b.key ? [signature(a),signature(b)] : [signature(b),signature(a)]);
}

function daysOf(entries: Occurrence[]) {
  const days = new Map<string,Occurrence[]>();
  for (const e of entries) {
    const day=dayKey(e.start);
    if (!days.has(day)) days.set(day,[]);
    days.get(day)!.push(e);
  }
  return days;
}

export function groupedEntries(entries: Occurrence[], decisions: Record<string,boolean>={}) {
  const result: Occurrence[][]=[];
  const priority=(e:Occurrence) => (dateOnly(e)?0:8)+(e.kind==='deadline'?4:e.kind==='event'?2:0)+(e.end?1:0);
  for (const day of daysOf(entries).values()) {
    const groups:Occurrence[][]=[];
    for (const item of day.sort((a,b)=>priority(b)-priority(a) || a.key.localeCompare(b.key))) {
      const matches=groups.filter(group=>group.every(e=>compatible(e,item) &&
        (sameTitle(e,item) || decisions[pairKey(e,item)]===true)));
      if (matches.length===1) matches[0].push(item);
      else groups.push([item]);
    }
    result.push(...groups);
  }
  return result;
}

export function pendingPairs(entries: Occurrence[], decisions: Record<string,boolean>, now: Date) {
  const pending=[];
  const from=startOfDay(now), to=addDays(from,60);
  const describe=(e:Occurrence) => ({title:e.title,source:e.key.startsWith('d:t:moodle-')?'Moodle assignment':e.label,
    course:course(e),day:dayKey(e.start),start:dateOnly(e)?null:e.start.toISOString(),location:e.location});
  for (const day of daysOf(entries.filter(e=>e.start>=from && e.start<to).sort((a,b)=>+a.start- +b.start)).values()) {
    for (const [i,a] of day.entries()) for (const b of day.slice(i+1)) {
      if (!compatible(a,b) || sameTitle(a,b)) continue;
      const words=normal(a.title).split(' ');
      if (!(course(a) && course(a)===course(b)) && !normal(b.title).split(' ').some(w=>w.length>=4 && words.includes(w))) continue;
      const key=pairKey(a,b);
      if (typeof decisions[key]==='boolean') continue;
      pending.push({key,left:describe(a),right:describe(b)});
      if (pending.length===12) return pending;
    }
  }
  return pending;
}
