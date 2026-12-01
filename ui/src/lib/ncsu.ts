/** Localist’s public subscription, also used by the NC State University Calendar. */
export const CAMPUS_FEED = 'https://calendar.ncsu.edu/calendar/0.ics';

export function validMoodleUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return url.protocol === 'https:' && !url.username && !url.password &&
      !url.port && (url.hostname === 'ncsu.edu' || url.hostname.endsWith('.ncsu.edu'));
  } catch {
    return false;
  }
}

/** Google publishes private and public iCal feeds under the same Calendar endpoint. */
export function validGoogleUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return (url.protocol === 'https:' || url.protocol === 'webcal:') &&
      ['calendar.google.com', 'www.google.com'].includes(url.hostname) &&
      !url.username && !url.password && !url.port &&
      /^\/calendar\/ical\/.+\.ics$/i.test(url.pathname);
  } catch {
    return false;
  }
}
