// Job tools, card 5: daylight planner (plan tool 11). The next 14 days of working daylight at the house, from js/solar.js
// (the sun code the Sun tab uses): sunrise and sunset, civil dawn and dusk (sun 6 degrees below the horizon), hours of each.
import * as Solar from './solar.js';
import { daylightDays, hm } from './jobtools-math.js';
import { el, card, chip, fmt } from './jobtools-ui.js';

export function daylightCard(ctx) {
  const root = card('jtDaylight', 'Daylight planner', 'Working daylight for the next 14 days at the house: civil dawn to civil dusk, with sunrise and sunset inside it.');
  root.classList.add('jt-internal');
  const note = el('p', { class: 'hint jt-daynote' });
  const table = el('table', { class: 'jt-table jt-days', id: 'jtDays' });
  const src = el('p', { class: 'hint jt-src' });
  root.append(note, table, src);
  const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  function update() {
    const S = ctx.S, now = ctx.now?.() ?? Date.now();
    const { lat, lon, tz } = S.sun || {};
    table.replaceChildren(); src.replaceChildren();
    const days = daylightDays(now, 14, lat, lon, tz);
    if (!days.length) { note.textContent = 'No place for the sun yet: the house has no latitude, longitude and time zone. Set them under Project, Sun.'; return; }
    const time = (ms) => (ms == null ? 'none' : Solar.formatLocal(ms, tz).time.replace(/ (AM|PM)$/, ' $1'));
    const abbr = Solar.formatLocal(days[0].dayStart, tz).abbr, abbrEnd = Solar.formatLocal(days[days.length - 1].dayEnd - 60000, tz).abbr;
    note.replaceChildren(`At ${fmt(lat, 3)}, ${fmt(lon, 3)}, times in ${abbr}${abbrEnd !== abbr ? ` (the clocks change to ${abbrEnd} in this window)` : ''}. `, chip('Inferred'));
    table.append(el('thead', {}, el('tr', {}, ...['Day', 'Dawn', 'Rise', 'Set', 'Dusk', 'Work'].map((h) => el('th', { scope: 'col' }, h)))));
    const body = el('tbody');
    for (const d of days) {
      const span = d.dayEnd - d.dayStart;
      const pos = (ms) => (ms == null ? null : Math.min(100, Math.max(0, ((ms - d.dayStart) / span) * 100)));
      const bar = el('span', { class: 'jt-daybar', 'aria-hidden': 'true' });
      if (d.dawn != null && d.dusk != null) {
        bar.append(el('i', { class: 'jt-twi', style: `left:${pos(d.dawn).toFixed(1)}%;width:${(pos(d.dusk) - pos(d.dawn)).toFixed(1)}%` }));
        if (d.sunrise != null && d.sunset != null) bar.append(el('i', { class: 'jt-sun', style: `left:${pos(d.sunrise).toFixed(1)}%;width:${(pos(d.sunset) - pos(d.sunrise)).toFixed(1)}%` }));
      }
      body.append(el('tr', { 'data-day': `${d.y}-${String(d.m).padStart(2, '0')}-${String(d.d).padStart(2, '0')}` },
        el('th', { scope: 'row' }, `${DOW[d.dow]} ${d.m}/${d.d}`), el('td', { class: 'mono' }, time(d.dawn)), el('td', { class: 'mono' }, time(d.sunrise)), el('td', { class: 'mono' }, time(d.sunset)), el('td', { class: 'mono' }, time(d.dusk)),
        el('td', {}, el('span', { class: 'mono' }, hm(d.workMin) ?? 'unknown'), bar)));
    }
    table.append(body);
    const first = days[0], last = days[days.length - 1];
    src.replaceChildren(`Working daylight goes from ${hm(first.workMin)} hours today to ${hm(last.workMin)} on ${last.m}/${last.d}. Source: NOAA solar calculator equations (js/solar.js, the Sun tab’s code), good to about a minute. Flat horizon: hills and weather are not applied. The dark bar is sunrise to sunset, the lighter bar adds civil twilight.`);
  }
  return { el: root, update, rebuild: update };
}
