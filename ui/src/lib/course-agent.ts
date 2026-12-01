import { call } from './host';
import type { Data } from './model';

export interface SourceDoc { version?: string; id: string; course: string; title: string; kind: string; published: string; sourceKind?: string | null; dateQuotes?: string[] }
export function isMoodleDateSource(doc: SourceDoc): boolean {
  return (doc.sourceKind === 'moodle' || doc.sourceKind === 'rss') && ['announcement','event','syllabus'].includes(doc.kind);
}
export interface Deadline { id: string; course: string; title: string; due: string; source: string; quote: string }
export interface Preview extends Deadline { token: string; old_due: string | null }
export interface PersonalTaskDraft { title: string; due: string | null }
export interface CourseState {
  gmail?: boolean;
  gmailIssue?: string | null;
  libraryVersion?: string;
  provider?: 'api' | 'chatgpt' | 'claude' | null;
  hasClaudeKey?: boolean;
  hasCustomKey?: boolean;
  docs: SourceDoc[]; sources: { id: string; course: string; kind: string; status: string; checked: string; partial?:boolean }[];
  work: {id:string;title:string;course:string;due:string|null;submitted:boolean|null;grade:string;url:string}[];
  plans: Deadline[]; configured: boolean; google: boolean; googleClient: boolean; googleRead: boolean; googleGroup: string | null; base: string; model: string; changed?: string[];
}
export interface NoticeCard {
  id: string; title: string; summary: string; published: string; week: string;
  sources: {id:string;kind:'Moodle'|'Gmail'|'Campus';title:string;course:string;published:string}[];
}
export interface NoticeFeed { cards: NoticeCard[]; originals: NoticeCard[]; thisWeek:string; pending: number; model: string|null; checked: string|null; issues?: string[]; gmailIssue?: string|null }
export interface CampusEvent { id:string; title:string; start:string; end:string; location:string; organization:string; url:string }
export interface AssistantReply {
  events?: CampusEvent[];
  taskDraft?: PersonalTaskDraft | null;
  gmailStatus?: 'not_connected' | 'sync_error' | 'awaiting_sync' | 'ok' | null;
  answer: string; proposals: Preview[]; evidence: (SourceDoc & {text: string})[];
  trace: {tool: string; status:string}[];
}

export function assistantDisplayText(text: string): string {
  const sourceId = /^(?:D[0-9a-f]{14}(?:#\d+)?|mail-[0-9a-f]+(?:#\d+)?|(?:campus-)?G\d+(?:#\d+)?|agenda|tasks)$/i;
  return text.replace(/[ \t]*\[([^\]\r\n]+)\](?!\()/g, (citation, contents: string) =>
    contents.split(/[,，、]/).every(id => sourceId.test(id.trim())) ? '' : citation);
}

export async function courseCall<T>(op: string, p: object = {}): Promise<T> {
  const reply = await call<{ok: boolean; data: T; error?: string}>('course.agent', {op, p});
  if (!reply?.ok) throw new Error(reply?.error || 'Course assistant unavailable.');
  return reply.data;
}

// Keep the native Tasks, overview and calendar on the same committed version.
// Local edits and completions survive refresh until a different proposal is approved.
export function applyDeadline(data: Data, item: Deadline): void {
  const key = 'course-' + item.id;
  const version = JSON.stringify(item);
  data.coursePlanVersions ??= {};
  if (data.coursePlanVersions[key] === version) return;
  const previous = data.tasks[key];
  data.tasks[key] = {
    id: key, title: item.course + ' · ' + item.title,
    due: item.due, timed: item.due.includes('T'), notes: '[' + item.source + '] ' + item.quote,
    created: previous?.created ?? new Date().toISOString(), done: previous?.done ?? false, doneAt: previous?.doneAt ?? null,
  };
  data.coursePlanVersions[key] = version;
}

