import { describe, expect, it } from 'vitest';
import { bucketOf, coursesOf, dayAgenda, dueStillAhead, monthMarks, categorySignature, plannerEntries, reviewCandidates, homeSchedule, taskDue, todos, upcomingDeadlines, upcomingEvents } from './agenda';
import { pendingPairs } from './duplicates';
import { emptyData, type Assignment } from './model';
import { monthGrid } from './time';

const now = new Date(2026, 8, 24, 19, 55);

it('splits grouped reminders, reviews the formal assignment and retains independent completion', () => {
  const d=emptyData('en');
  const day=new Date(2026,11,1);
  const base={location:'',allDay:false,start:'2026-12-01T00:00:00'};
  d.googleAgenda={checked:'',groups:[{id:'g',name:'school',events:[
    {...base,key:'lab',title:'PSY 400 — Chapter 14 Lab Due',end:'2026-12-02T00:00:00'},
    {...base,key:'combined',title:'PSY 400 — Chapters 12 & 14 Quiz + Chapter 14 Lab Due',end:'2026-12-01T23:59:00'}
  ]}]};
  d.tasks['moodle-lab']={id:'moodle-lab',title:'PSY 400 (001) FALL 2026 · Chapter 14 Lab Activity Report',due:'2026-12-01T23:59:00',timed:true,created:'',done:false,doneAt:null,notes:''};
  const pairs=pendingPairs(plannerEntries(d),{},day);
  expect(pairs).toHaveLength(2);
  expect(pairs.every(p=>[p.left,p.right].some(e=>e.source==='Moodle assignment') && [p.left,p.right].every(e=>e.title.includes('Chapter 14 Lab')))).toBe(true);
  d.duplicateDecisions=Object.fromEntries(pairs.map(p=>[p.key,true]));
  const items=todos(d);
  expect(items).toHaveLength(2);
  expect(items.find(t=>t.key==='t:moodle-lab')?.aliases).toHaveLength(3);
  const quiz=items.find(t=>t.title.includes('Quiz'))!;
  expect(quiz.title).toBe('PSY 400 — Chapters 12 & 14 Quiz');
  expect(quiz.due?.getHours()).toBe(23);
  expect(dayAgenda(d,day)).toHaveLength(2);
  d.calendarTaskCompletions={[quiz.key]:day.toISOString()};
  expect(todos(d).filter(t=>!t.done).map(t=>t.key)).toEqual(['t:moodle-lab']);
  d.calendarTaskCompletions={'calendar:f:g:combined':day.toISOString(),[quiz.key]:''};
  expect(todos(d).filter(t=>!t.done).map(t=>t.key)).toEqual([quiz.key]);
});

it('uses the timed exam once in Tasks and Calendar; distinct exam sittings stay separate', () => {
  const d = emptyData('en');
  const title = 'PSY 400 — Final Exam';
  const exam = {key:'whole',title,location:'',allDay:false,start:'2026-12-09T00:00:00',end:'2026-12-10T00:00:00'};
  const timed = {...exam,key:'timed',start:'2026-12-09T08:30:00',end:'2026-12-09T11:00:00'};
  d.googleAgenda={checked:'',groups:[{id:'g',name:'primary',events:[exam,timed]}]};
  const merged=todos(d);
  expect(merged).toHaveLength(1);
  expect(merged[0].due?.getHours()).toBe(8);
  expect(dayAgenda(d,new Date(2026,11,9))).toHaveLength(1);
  d.calendarTaskCompletions={'calendar:f:g:whole':now.toISOString()};
  expect(todos(d)[0].done).toBe(true);
  d.googleAgenda.groups[0].events.push({...timed,key:'second',start:'2026-12-09T15:00:00',end:'2026-12-09T17:00:00'});
  expect(todos(d).some(t=>t.due?.getHours()===15)).toBe(true);
  expect(todos(d).some(t=>t.due?.getHours()===8)).toBe(true);
});

it('combines two names for the same one-day holiday without losing a break on a different day', () => {
  const d=emptyData('en');
  const base={allDay:true,location:'',start:'2026-11-26',end:null};
  d.googleAgenda={checked:'',groups:[{id:'a',name:'campus',events:[
    {...base,key:'1',title:'Thanksgiving Holiday'},
    {...base,key:'2',title:'Thanksgiving Day',end:'2026-11-27'},
    {...base,key:'3',title:'Thanksgiving Holiday',start:'2026-11-27'}]}]};
  expect(dayAgenda(d,new Date(2026,10,26))).toHaveLength(1);
  expect(dayAgenda(d,new Date(2026,10,27))).toHaveLength(1);
});

it('keeps undated and all-day work while hiding elapsed deadlines from To do', () => {
  const d = data();
  d.tasks.mid.due = '2026-09-24';
  d.assignments.undated = assignment('undated',null);
  d.assignments.elapsed = assignment('elapsed',new Date(now.getTime()-60000).toISOString());
  const visible = todos(d).filter(i => !i.done && dueStillAhead(i,now)).map(i => i.key);
  expect(visible).toEqual(expect.arrayContaining(['t:mid','a:undated','a:soon']));
  expect(visible).not.toContain('a:past');
  expect(visible).not.toContain('a:elapsed');
});

function assignment(id: string, due: string | null, extra: Partial<Assignment> = {}): Assignment {
  return {
    id, courseId: '73635', course: 'PMGT5850', title: `A${id}`, due, opens: null, closes: null, url: null, points: null, quiz: false, description: null,
    submission: null, canvasState: null, done: false, doneAt: null, doneBy: null, updated: false, hidden: false, ...extra,
  };
}

function data() {
  const d = emptyData('zh');
  d.assignments = {
    past: assignment('past', new Date(2026, 8, 20, 23, 59).toISOString()),
    soon: assignment('soon', new Date(2026, 8, 25, 23, 59).toISOString()),
    done: assignment('done', new Date(2026, 8, 24, 21, 0).toISOString(), { done: true }),
    hidden: assignment('hidden', new Date(2026, 8, 24, 22, 0).toISOString(), { hidden: true }),
  };
  d.tasks = {
    mid: { id: 'mid', title: 'Mid-term', due: new Date(2026, 8, 25).toISOString(), timed: false, notes: '', done: false, doneAt: null, created: '' },
  };
  d.feeds = [{ id: 'f', name: 'Uni', host: 'x', lastSync: null, error: null }];
  d.feedEvents = {
    f: [
      { key: 'lec', title: 'Lecture', start: new Date(2026, 8, 24, 19, 0).toISOString(), end: new Date(2026, 8, 24, 21, 0).toISOString(), allDay: false, location: '' },
      { key: 'brk', title: 'Break', start: '2026-09-28', end: '2026-10-01', allDay: true, location: '' },
    ],
  };
  return d;
}

describe('agenda', () => {
  it('leaves out every assignment and Canvas event of a hidden course', () => {
    const d = data();
    d.canvas.host = 'canvas.example.edu';
    d.assignments.other = assignment('other', new Date(2026, 8, 25, 12, 0).toISOString(), { courseId: '999', course: 'OPELA' });
    d.canvasEvents = [{ id: 'e', title: 'OPELA drop-in', start: new Date(2026, 8, 25, 10, 0).toISOString(), end: null, allDay: false, location: '', courseId: '999', course: 'OPELA' }];
    d.settings.hiddenCourses = ['999'];
    expect(todos(d).some((i) => i.course === 'OPELA')).toBe(false);
    expect(dayAgenda(d, new Date(2026, 8, 25)).some((o) => o.label === 'OPELA')).toBe(false);
    d.settings.hiddenCourses = [];
    expect(todos(d).some((i) => i.course === 'OPELA')).toBe(true);
    expect(dayAgenda(d, new Date(2026, 8, 25)).filter((o) => o.label === 'OPELA')).toHaveLength(2);
  });

  it('lists future deadlines soonest first, skipping overdue, done and hidden work', () => {
    const upcoming = upcomingDeadlines(todos(data()), now);
    expect(upcoming[0]?.key).toBe('a:soon');
    expect(upcoming.every((t) => !t.done && t.due! > now)).toBe(true);
  });

  it('offers each course that has work once, in order, with its colour; personal work is not a course', () => {
    const d = data();
    d.assignments.other = assignment('other', null, { courseId: '1', course: 'COMP1000' });
    d.canvas.colors = { '73635': '#324a4d' };
    expect(coursesOf(todos(d))).toEqual([
      { code: 'COMP1000', color: null },
      { code: 'PMGT5850', color: '#324a4d' },
    ]);
  });

  it('treats a date-only personal task as due at the end of its day', () => {
    const mid = todos(data()).find((t) => t.key === 't:mid')!;
    expect(mid.due?.getHours()).toBe(23);
    expect(bucketOf(mid, now)).toBe('tomorrow');
  });

  it('leads the upcoming events with one in progress', () => {
    expect(upcomingEvents(data(), now)[0]?.title).toBe('Lecture');
  });

  it('marks each day a timed event runs over, and not the day it ends at midnight', () => {
    const d = emptyData('zh');
    d.feeds = [{ id: 'f', name: 'Uni', host: 'x', lastSync: null, error: null }];
    d.feedEvents = {
      f: [
        { key: 'conf', title: 'Conference', start: new Date(2026, 8, 21, 9).toISOString(), end: new Date(2026, 8, 23, 17).toISOString(), allDay: false, location: '' },
        { key: 'late', title: 'Late', start: new Date(2026, 8, 25, 22).toISOString(), end: new Date(2026, 8, 26).toISOString(), allDay: false, location: '' },
      ],
    };
    const marks = monthMarks(d, monthGrid(now));
    expect(['2026-09-20', '2026-09-21', '2026-09-22', '2026-09-23', '2026-09-24'].map((k) => marks.get(k)?.events ?? 0)).toEqual([0, 1, 1, 1, 0]);
    expect(['2026-09-25', '2026-09-26'].map((k) => marks.get(k)?.events ?? 0)).toEqual([1, 0]);
  });

  it('spreads multi-day all-day events over each day they cover', () => {
    const marks = monthMarks(data(), monthGrid(now));
    expect(['2026-09-28', '2026-09-29', '2026-09-30', '2026-10-01'].map((k) => marks.get(k)?.events ?? 0)).toEqual([1, 1, 1, 0]);
    expect(marks.get('2026-09-25')?.deadlines).toBe(2);
    expect(dayAgenda(data(), new Date(2026, 8, 29)).map((o) => o.title)).toEqual(['Break']);
  });
});

describe('a personal task without a time', () => {
  const day = (d: Date | null) => d && [d.getFullYear(), d.getMonth() + 1, d.getDate()];

  it('is due on the day it was given, wherever the clock is set', () => {
    expect(day(taskDue({ due: '2026-10-18', timed: false }))).toEqual([2026, 10, 18]);
    expect(taskDue({ due: '2026-10-18', timed: false })!.getHours()).toBe(0);
  });

  it('keeps the day of an older save made under a clock up to 12 hours away', () => {
    // The tests run in Sydney. 18 October at midnight in Shanghai, London and Auckland, as older saves kept it.
    expect(day(taskDue({ due: '2026-10-17T16:00:00.000Z', timed: false }))).toEqual([2026, 10, 18]);
    expect(day(taskDue({ due: '2026-10-17T23:00:00.000Z', timed: false }))).toEqual([2026, 10, 18]);
    expect(day(taskDue({ due: '2026-10-17T11:00:00.000Z', timed: false }))).toEqual([2026, 10, 18]);
    // And one made here.
    expect(day(taskDue({ due: new Date(2026, 9, 18).toISOString(), timed: false }))).toEqual([2026, 10, 18]);
  });

  it('leaves a timed task at its instant', () => {
    expect(taskDue({ due: '2026-10-17T22:00:00.000Z', timed: true })!.toISOString()).toBe('2026-10-17T22:00:00.000Z');
    expect(taskDue({ due: null, timed: false })).toBeNull();
  });
});

it('shows Google account events across their local days and removes them after disconnect', () => {
  const data = emptyData('en');
  data.googleAgenda = { checked: now.toISOString(), groups: [{ id: 'google-class', name: 'Classes',
    events: [{ key: 'exam', title: 'Exam week', allDay: true, start: '2026-09-24', end: '2026-09-26', location: '' }] }] };
  expect(dayAgenda(data, now)[0]?.label).toBe('Classes');
  expect(dayAgenda(data, new Date(2026, 8, 25))).toHaveLength(1);
  expect(dayAgenda(data, new Date(2026, 8, 26))).toHaveLength(0);
  delete data.googleAgenda;
  expect(dayAgenda(data, now)).toHaveLength(0);
});

it('separates calendar exams and homework from visits, office hours and campus events', () => {
  const d = emptyData('en');
  const entries = ['Final exam','Homework 2 due','Exam review session','Eye exam appointment','Office hours','Class'].map(
    (title, i) => ({key:String(i), title, allDay:true, start:'2026-09-24', end:null, location:''}));
  d.googleAgenda = {groups:[{id:'g', name:'Personal', events:entries}], checked:now.toISOString()};
  d.feeds = [{id:'campus',source:'campus',name:'NCSU',host:'calendar.ncsu.edu',lastSync:null,error:null}];
  d.feedEvents.campus = [{...entries[0], title:'Finals week breakfast'}];
  d.tasks.a = {id:'a', title:'Homework 2 due', due:'2026-09-24', timed:false, notes:'', done:false, doneAt:null, created:''};
  d.tasks.b = {...d.tasks.a, id:'b', title:'Buy notebook', due:null};
  expect(todos(d).map(t => t.title).sort()).toEqual(['Buy notebook','Final exam','Homework 2 due']);
  expect(homeSchedule(d,now).map(e => e.title).sort()).toEqual(['Class','Exam review session','Eye exam appointment','Finals week breakfast','Office hours']);
  d.calendarTaskCompletions = {'calendar:f:g:0':now.toISOString()};
  expect(todos(d).find(t => t.title==='Final exam')?.done).toBe(true);
});

it('uses the same categories for a single day, task list and day dots', () => {
  const d = emptyData('en');
  const titles = ['PSY 400 — No Class (Thanksgiving Break)', 'Final exam', 'Portfolio 2', 'Homework due'];
  d.googleAgenda = {checked:now.toISOString(), groups:[{id:'psy',name:'PSY 400', events:titles.map((title,i) =>
    ({key:String(i),title,allDay:true,start:'2026-09-24',end:null,location:''}))}]};
  d.tasks.hw = {id:'hw',title:'Homework due',due:'2026-09-24',timed:false,notes:'',done:false,doneAt:null,created:''};
  const entries = dayAgenda(d,now);
  expect(entries.filter(o=>o.todo).map(o=>o.title).sort()).toEqual(['Final exam','Homework due']);
  const candidates = reviewCandidates(d,entries);
  expect(candidates.map(o=>o.title)).toEqual(['Portfolio 2']);
  d.calendarCategories = {[candidates[0].key]:{signature:categorySignature(candidates[0]),category:'task'}};
  expect(monthMarks(d,[now]).get('2026-09-24')).toEqual({events:1,deadlines:3});
  expect(homeSchedule(d,now).map(o=>o.title)).toEqual([titles[0]]);
  expect(todos(d).some(t=>t.title==='Portfolio 2')).toBe(true);
  d.googleAgenda.groups[0].events[2].title = 'Portfolio exhibition';
  expect(reviewCandidates(d,dayAgenda(d,now))[0].title).toBe('Portfolio exhibition');
});
