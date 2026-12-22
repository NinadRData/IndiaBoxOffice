const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync('index.html', 'utf8');
const start = html.indexOf('function upcomingFullPageStart(');
const end = html.indexOf('\nfunction showUpcomingFilmPage(', start);
assert(start >= 0 && end > start, 'upcoming release-date helper exists');
const context = {};
vm.createContext(context);
vm.runInContext(html.slice(start, end), context);
const cases = [
  ['2027-01-21', '2026-12-21'],
  ['2027-01-31', '2026-12-31'],
  ['2027-03-31', '2027-02-28'],
  ['2028-03-31', '2028-02-29'],
  ['2027-02-30', ''],
  ['2027-13-01', ''],
  ['', '']
];
for (const [release, expected] of cases) {
  assert.strictEqual(context.upcomingFullPageStart(release), expected, release);
}
console.log('Upcoming page calendar-month boundary and invalid dates passed');
