import { categorySignature, occurrences, reviewCandidates } from './agenda';
import { addDays, dayKey, startOfDay } from './time';
import type { Data } from './model';

type Category = 'task' | 'schedule' | 'unknown';
type Classify = (entries: {title: string; day: string}[]) => Promise<Category[]>;

export async function reviewUpcoming(data: Data, version: string, classify: Classify, save: () => void, now = new Date()) {
  const start = startOfDay(now);
  const candidates = reviewCandidates(data, occurrences(data, start, addDays(start, 60)), version);
  for (let offset = 0; offset < candidates.length; offset += 24) {
    const batch = candidates.slice(offset, offset + 24);
    const categories = await classify(batch.map(event => ({title: event.title, day: dayKey(event.start)})));
    if (categories.length !== batch.length || categories.some(c => !['task','schedule','unknown'].includes(c))) {
      throw new Error('Incomplete calendar classification.');
    }
    data.calendarCategories ??= {};
    data.calendarReviewVersions ??= {};
    for (const [i, event] of batch.entries()) {
      const category = categories[i];
      const signature = categorySignature(event);
      if (category === 'unknown') delete data.calendarCategories[event.key];
      else data.calendarCategories[event.key] = {signature, category};
      data.calendarReviewVersions[event.key] = version + signature;
    }
    save();
  }
}
