import { expect, it } from 'vitest';
import { validGoogleUrl, validMoodleUrl } from './ncsu';
import { parseFeed } from './ics';
import { emptyData, readSaved } from './model';
import { dayAgenda } from './agenda';

it('accepts a WolfWare subscription and rejects a lookalike host or an insecure connection', () => {
  expect(validMoodleUrl(' https://moodle-courses2527.wolfware.ncsu.edu/calendar/export_execute.php?token=example ')).toBe(true);
  for (const value of ['http://wolfware.ncsu.edu/', 'https://ncsu.edu.example.com/', 'https://user@wolfware.ncsu.edu/', 'not a URL']) {
    expect(validMoodleUrl(value)).toBe(false);
  }
});

it('keeps the Moodle source after reopening and displays a changed date in the calendar', () => {
  const data = emptyData('en');
  data.feeds.push({ id: 'course-feed', source: 'moodle', host: 'wolfware.ncsu.edu', name: 'Course calendar', lastSync: null, error: null });
  const feedFor = (day: string) => parseFeed([
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'BEGIN:VEVENT', 'UID:fixture-42', 'SUMMARY:Project review',
    'DTSTART;VALUE=DATE:' + day, 'END:VEVENT', 'END:VCALENDAR',
  ].join('\r\n'), new Date(2026, 0, 1), new Date(2027, 0, 1), false).events;
  data.feedEvents['course-feed'] = feedFor('20261016');
  expect(dayAgenda(data, new Date(2026, 9, 16)).map((e) => e.title)).toEqual(['Project review']);
  data.feedEvents['course-feed'] = feedFor('20261019');
  const restored = readSaved(JSON.stringify(data), 'en')!;
  expect(restored.feeds[0].source).toBe('moodle');
  expect(dayAgenda(restored, new Date(2026, 9, 16))).toHaveLength(0);
  expect(dayAgenda(restored, new Date(2026, 9, 19)).map((e) => e.title)).toEqual(['Project review']);
});

it('accepts Google iCal feeds and catches browser share links before connecting', () => {
  expect(validGoogleUrl('https://calendar.google.com/calendar/ical/sample/private-example/basic.ics')).toBe(true);
  expect(validGoogleUrl('webcal://calendar.google.com/calendar/ical/sample/public/basic.ics')).toBe(true);
  expect(validGoogleUrl('https://calendar.google.com/calendar/u/0/r/month')).toBe(false);
  expect(validGoogleUrl('https://calendar.google.com.example.org/calendar/ical/sample/public/basic.ics')).toBe(false);
});
