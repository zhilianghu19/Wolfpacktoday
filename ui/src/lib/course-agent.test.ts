import { expect, it, vi } from 'vitest';
import { emptyData, readSaved } from './model';
import { applyDeadline, assistantDisplayText, type Deadline } from './course-agent';
import { googleDraft } from './google-draft';

vi.mock('./host', () => ({call: vi.fn()}));

const plan: Deadline = {id:'abc',course:'DSA 495',title:'Project 2',source:'D1#1',quote:'Project 2 is due December 7, 2026.',due:'2026-12-07'};

it('hides internal citations from chat text while preserving brackets and links', () => {
  const answer = '期末考试有更新。 [mail-1a20f7136c04844f]\n复习第 11–14 章 [D1234567890abcd#1, mail-abc#2]。\n'
    + 'Office hours [agenda]. Read [important] and [G123](https://example.com).';
  expect(assistantDisplayText(answer)).toBe(
    '期末考试有更新。\n复习第 11–14 章。\nOffice hours. Read [important] and [G123](https://example.com).');
});

it('updates one task on a confirmed change and preserves completion on restart', () => {
  const data=emptyData('en');
  applyDeadline(data,plan);
  data.tasks['course-abc'].done=true;
  const restored=readSaved(JSON.stringify(data),'en')!;
  applyDeadline(restored,plan);
  applyDeadline(restored,{...plan,due:'2026-12-08T17:00:00-05:00'});
  expect(Object.keys(restored.tasks)).toEqual(['course-abc']);
  expect(restored.tasks['course-abc']).toMatchObject({done:true,timed:true,due:'2026-12-08T17:00:00-05:00'});
});

it('opens an official Google editor with correct timed and all-day ranges', () => {
  const url=new URL(googleDraft(plan));
  expect(url.origin).toBe('https://calendar.google.com');
  expect(url.searchParams.get('dates')).toBe('20261207/20261208');
  expect(url.searchParams.get('text')).toBe('DSA 495 · Project 2');
  const timed=new URL(googleDraft({...plan,due:'2026-12-07T17:00-05:00'}));
  expect(timed.searchParams.get('dates')).toBe('20261207T220000Z/20261207T221500Z');
});

