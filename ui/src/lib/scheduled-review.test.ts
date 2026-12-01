import { expect, it } from 'vitest';
import { emptyData } from './model';
import { reviewUpcoming } from './scheduled-review';

it('reviews upcoming entries in batches, resumes failures and invalidates revised evidence', async () => {
  const data = emptyData('en');
  const now = new Date(2026,10,25);
  for (let i=0; i<25; i++) data.events[i] = {id:String(i),title:'Portfolio '+i,start:'2026-12-01',end:null,allDay:true,location:''};
  data.events.exam = {...data.events[0],id:'exam',title:'Final exam'};
  let calls = 0;
  await expect(reviewUpcoming(data,'v1', async entries => {
    if (++calls === 2) throw new Error('offline');
    return entries.map(()=>'task');
  },()=>{},now)).rejects.toThrow('offline');
  const sizes:number[] = [];
  const run = (version:string) => reviewUpcoming(data,version, async entries => {
    sizes.push(entries.length);
    return entries.map(()=>'unknown');
  },()=>{},now);
  await run('v1'); await run('v1'); await run('v2');
  expect(sizes).toEqual([1,24,1]);
  expect(Object.keys(data.calendarCategories ?? {})).toHaveLength(0);
});
