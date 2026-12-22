const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync('index.html', 'utf8');
const start = html.indexOf('var TMDB_KEY =');
const end = html.indexOf('  var peoplePosterObserver', start);
assert(start >= 0 && end > start, 'poster lookup code exists');
const records = [
  {title:'Local Film',year:2020,language:'Hindi',master:{tmdbId:999}},
  {title:'Shared',year:2020,language:'Hindi',master:{tmdbId:10}},
  {title:'Shared',year:2020,language:'Hindi',master:{tmdbId:11}},
  {title:'Collision One',year:2020,language:'Hindi',master:{tmdbId:33}},
  {title:'Collision Two',year:2020,language:'Hindi',master:{tmdbId:33}},
  {title:'Jailer',year:2023,language:'Tamil',master:{}},
  {title:'Avengers: Endgame',year:2019,language:'English',master:{}}
];
function identity(name, year) {
  const n = String(name || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  return year + ':' + (n === 'gadar2thekathacontinues' ? 'gadar2' : n);
}
const catalog = {
  records: new Map(records.map((record, index) => [index, record])),
  find: (name, year) => records.find(record => identity(record.title, record.year) === identity(name, year))
};
const FilmCatalog = {identity, current: catalog};
const storage = new Map();
const localStorage = {
  getItem: key => storage.get(key) || null,
  setItem: (key, value) => storage.set(key, value),
  removeItem: key => storage.delete(key)
};
const ctx = {FilmCatalog, localStorage, console: {warn() {}}, Date, URLSearchParams, AbortController, setTimeout, clearTimeout};
vm.createContext(ctx);
vm.runInContext(html.slice(start, end), ctx);
function search(name, year) { return new Promise(resolve => ctx.tmdbSearch(name, year, resolve)); }
(async () => {
  const gadar = await search('Gadar 2: The Katha Continues', 2023);
  assert.equal(gadar.id, 885331);
  assert.equal(ctx.iboFindPosterId('Adipurush', 2023), 734253);
  assert.equal(ctx.iboFindPosterId('Ponniyin Selvan I', 2022), 660046);
  assert(!html.includes('window.loadObservedFilmArtwork = function'), 'the shared loader must not be replaced by an older retry wrapper');
  assert(gadar.poster.includes('brCBYKGQaxZZcwmFF6OIxZLdKVU'));
  assert.equal(ctx.iboFindPosterId('Local Film', 2020), 999);
  assert.equal(ctx.iboFindPosterId('Shared', 2020), null);
  assert.equal(ctx.iboFindPosterId('Collision One', 2020), null);
  let attempts = 0;
  ctx.fetch = () => {
    attempts++;
    return Promise.resolve(attempts === 1
      ? {status:503,ok:false}
      : {status:200,ok:true,json:() => Promise.resolve({ok:true})});
  };
  assert.equal((await ctx.tmdbRequest('https://example.invalid/test')).ok, true);
  assert.equal(attempts, 2, 'a temporary server failure should be retried');
  attempts = 0;
  ctx.fetch = () => { attempts++; return Promise.resolve({status:404,ok:false}); };
  await assert.rejects(ctx.tmdbRequest('https://example.invalid/missing'));
  assert.equal(attempts, 1, 'a permanent 404 should not be retried');
  let calls = [];
  ctx.tmdbRequest = url => {
    calls.push(url);
    if (url.includes('/movie/999')) return Promise.reject(new Error('temporary'));
    if (url.includes('/search/movie')) return Promise.resolve({results:[
      {id:999,title:'Local Film',release_date:'2020-01-01',original_language:'hi',poster_path:'/good.jpg'}
    ]});
    return Promise.reject(new Error('no details'));
  };
  const fallback = await search('Local Film', 2020);
  assert.equal(fallback.id, 999);
  assert(fallback.poster.endsWith('/good.jpg'));
  assert(calls.some(url => url.includes('/search/movie')));
  ctx.tmdbRequest = url => url.includes('/search/movie') ? Promise.resolve({results:[
    {id:1,title:'Jailer',release_date:'2023-08-10',original_language:'ta',poster_path:'/tamil.jpg'},
    {id:2,title:'Jailer',release_date:'2023-08-10',original_language:'ml',poster_path:'/malayalam.jpg'},
    {id:3,title:'Jailer',release_date:'2023-08-10',original_language:'en',poster_path:'/english.jpg'}
  ]}) : Promise.reject(new Error('no details'));
  const jailer = await search('Jailer', 2023);
  assert.equal(jailer.id, 1);
  console.log('Poster aliases, safe IDs, fallback and language matching passed');
})().catch(error => { console.error(error); process.exit(1); });
