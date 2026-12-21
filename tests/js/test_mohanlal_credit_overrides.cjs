const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync('index.html', 'utf8');
const code = fs.readFileSync('film-catalog.js', 'utf8');
const context = { window: {}, console };
vm.createContext(context);
vm.runInContext(code, context);
context.FilmCatalog = context.window.FilmCatalog;
context.allowInFilmListings = () => true;
context.recordCreditName = name => name;
context.actorIndustryKey = name => String(name || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const start = html.indexOf('function countsAsActingCredit(');
const end = html.indexOf('\nfunction isRecordActress(', start);
assert(start !== -1 && end !== -1, 'credit functions must exist');
vm.runInContext(html.slice(start, end), context);
const guests = [['Khalifa: The Ruler',2026],['Khalifa',2026],['Haiwaan',2026],['Jailer 2',2026],['Bha. Bha. Ba.',2025],['Bha Bha Bha',2025],['Kannappa',2025]];
const voices = [['Pathonpatham Noottandu',2022],['Aakasha Mittayee',2017],['C/O Saira Banu',2017]];
for (const [n,y] of [...guests,...voices]) {
  const film = {n,y,actors:['Mohanlal','Other Actor'],billedActors:['Mohanlal','Other Actor']};
  assert.strictEqual(context.countsAsActingCredit(film,'Mohanlal'),false, n);
  assert.strictEqual(context.countsTowardCareerGross(film,'Mohanlal'),false, n);
  assert.strictEqual(context.countsAsActingCredit(film,'Other Actor'),true, n);
}
const mythri = {n:'Mythri',y:2015,actors:['Mohanlal','Puneeth Rajkumar'],billedActors:['Mohanlal','Puneeth Rajkumar']};
assert(context.countsTowardCareerGross(mythri,'Mohanlal'));
assert(context.countsTowardCareerGross(mythri,'Puneeth Rajkumar'));
console.log('Mohanlal guest/voice exclusions and Mythri acting credits passed');
