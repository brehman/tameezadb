const prayerNames = ['Fajr', 'Dhuhr', 'Asr', 'Maghrib', 'Isha'];

export function getPrayerTimes(timetable, dateKey) {
  const times = timetable[dateKey];
  if (!times) return [];
  return prayerNames.map((name, index) => ({ name, time: times[index] }));
}
