(function () {
  'use strict';
  var page = document.createElement('section');
  page.id = 'page-progression'; page.className = 'page';
  page.innerHTML = '<div class="progression-shell"><header class="progression-hero"><span class="progression-eyebrow">EXPLORE THE ARCHIVE</span><h1>Box Office Progression</h1><p>See the latest recorded collections available through a month of your choice.</p></header><div class="progression-controls"><label>Through the end of <input type="month" id="progression-month"></label><label>Metric <select id="progression-metric"><option value="india">India net</option><option value="ww">Worldwide gross</option></select></label></div><p id="progression-status" role="status"></p><div class="progression-table-wrap"><table><thead><tr><th>Rank</th><th>Film</th><th>Collection</th><th>Latest data date</th></tr></thead><tbody id="progression-rows"></tbody></table></div><p class="progression-footnote">Each amount is the latest dated figure we have, which may be only an opening-day figure and may be earlier than the selected month. Films with missing or incomplete daily records may be excluded. These are not complete all-time rankings.</p></div>';
  document.body.appendChild(page);
  var input = page.querySelector('#progression-month');
  var metric = page.querySelector('#progression-metric');
  var status = page.querySelector('#progression-status');
  var tbody = page.querySelector('#progression-rows');
  function indiaToday() {
    var parts = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
    var get = function (type) { return parts.find(function (p) { return p.type === type; }).value; };
    return get('year') + '-' + get('month') + '-' + get('day');
  }
  input.value = indiaToday().slice(0,7); input.max = input.value;
  var pending = null;
  function read(path) { return fetch(path, {cache:'no-cache'}).then(function (r) { if (!r.ok) throw Error(path); return r.json(); }); }
  function getData() {
    if (!pending) pending = Promise.allSettled([read('data/tracker.json'),read('data/discovered.json'),read('data/historical.json'),read('data/worldwide.json')]).then(function (results) {
      if (results.every(function (r) { return r.status !== 'fulfilled'; }) && (typeof FILM_PAGES !== 'object' || !FILM_PAGES)) throw Error('Daily files unavailable');
      return results.map(function (r) { return r.status === 'fulfilled' ? r.value : null; });
    }).catch(function (error) { pending = null; throw error; });
    return pending;
  }
  function key(film) { return film && typeof film.url === 'string' && Number.isInteger(film.year) ? film.url + '|' + film.year : ''; }
  function validDate(v) { if (!/^\d{4}-\d{2}-\d{2}$/.test(v || '')) return false; var d = new Date(v + 'T00:00:00Z'); return Number.isFinite(d.getTime()) && d.toISOString().slice(0,10) === v; }
  // Convert the manually curated page's labelled dates without guessing
  // missing days or treating a final lifetime figure as a dated value.
  function manualDate(row, release) {
    if (!row || !validDate(release)) return null;
    var value = typeof row.date === 'string' ? row.date.trim() : '';
    if (validDate(value)) return value;
    var m = /^(?:(Sun|Mon|Tue|Wed|Thu|Fri|Sat)\s+)?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})$/i.exec(value);
    if (!m) return null;
    var months = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];
    var weekdays = ['sun','mon','tue','wed','thu','fri','sat'];
    var month = months.indexOf(m[2].toLowerCase());
    var released = Date.parse(release + 'T00:00:00Z');
    var year = Number(release.slice(0,4)), candidates = [];
    for (var y=year-1; y<=year+2; y++) {
      var date = new Date(Date.UTC(y, month, Number(m[3])));
      var diff = (date.getTime() - released) / 86400000;
      if (date.getUTCMonth() !== month || date.getUTCDate() !== Number(m[3]) || diff < -1 || diff > 730) continue;
      if (m[1] && weekdays[date.getUTCDay()] !== m[1].toLowerCase()) continue;
      candidates.push(date.toISOString().slice(0,10));
    }
    return candidates.length === 1 ? candidates[0] : null;
  }
  function collect(data, cutoff, selectedMetric) {
    var groups = new Map();
    data.slice(0,3).forEach(function (feed) { ((feed && feed.films) || []).forEach(function (film) {
      var k = key(film); if (!k || !film.title || !Array.isArray(film.days) || (typeof allowInFilmListings === 'function' && !allowInFilmListings(film))) return;
      var dates = new Map(), duplicates = new Set();
      film.days.forEach(function (row) {
        if (!row || !Number.isInteger(row.day) || row.day < 1 || !validDate(row.date)) return;
        if (dates.has(row.day)) duplicates.add(row.day); else dates.set(row.day,row);
      });
      var first = dates.get(1);
      var release = validDate(film.release) ? film.release : (first && !duplicates.has(1) ? first.date : null);
      if (!release || (first && !duplicates.has(1) && first.date !== release)) return;
      var start = Date.parse(release + 'T00:00:00Z'), total = 0, last = null, calendar = new Map();
      // A dated worldwide point can be used even if an unrelated net day is missing.
      dates.forEach(function (row, dayNumber) {
        if (duplicates.has(dayNumber)) return;
        var expected = new Date(start + (dayNumber - 1) * 86400000).toISOString().slice(0,10);
        if (row.date === expected) calendar.set(dayNumber, row.date);
      });
      // India net is a sum, so stop at the first missing or inconsistent day.
      for (var n=1; dates.has(n) && !duplicates.has(n); n++) {
        var day = dates.get(n), expected = new Date(start + (n-1)*86400000).toISOString().slice(0,10);
        if (day.date !== expected) break;
        if (day.date <= cutoff && typeof day.indiaNet === 'number' && Number.isFinite(day.indiaNet) && day.indiaNet >= 0 && (n === 1 || last && last.day === n-1)) { total += day.indiaNet; last = {day:n,date:day.date,gross:total}; }
      }
      if (!groups.has(k)) groups.set(k,[]);
      groups.get(k).push({title:film.title,year:film.year,last:last,calendar:calendar,release:release});
    }); });
    var output = [];
    if (selectedMetric === 'india') {
      groups.forEach(function (items) {
        var candidates=items.filter(function (x) { return x.last; }).sort(function(a,b){return b.last.date.localeCompare(a.last.date);});
        if (!candidates.length) return;
        var best=candidates[0];
        if (candidates.some(function(x){return x.last.date===best.last.date && Math.abs(x.last.gross-best.last.gross)>0.02;})) return;
        output.push({title:best.title,year:best.year,date:best.last.date,gross:best.last.gross});
      });
    } else {
      ((data[3] && data[3].films) || []).forEach(function(film){
        var candidates=groups.get(key(film)); if (!candidates || !Array.isArray(film.points)) return;
        var best=null;
        film.points.forEach(function(point){
          if (!point || !Number.isInteger(point.day) || typeof point.worldwideGross !== 'number' || !Number.isFinite(point.worldwideGross) || point.worldwideGross <= 0) return;
          if (point.day < 1 || point.day > 1000) return;
          var dates=Array.from(new Set(candidates.map(function(c){
            if (c.calendar.has(point.day)) return c.calendar.get(point.day);
            if (!validDate(c.release)) return null;
            return new Date(Date.parse(c.release + 'T00:00:00Z') + (point.day - 1) * 86400000).toISOString().slice(0,10);
          }).filter(Boolean)));
          if (dates.length !== 1 || dates[0] > cutoff) return;
          if (!best || dates[0] > best.date) best={title:film.title,year:film.year,date:dates[0],gross:point.worldwideGross};
          else if (best.date === dates[0] && best.gross !== point.worldwideGross) best.conflict=true;
        });
        if (best && !best.conflict) output.push(best);
      });
    }
    if (selectedMetric === 'india' && typeof FILM_PAGES === 'object' && FILM_PAGES) {
      var seenPages = new Set();
      Object.values(FILM_PAGES).forEach(function (film) {
        if (!film || seenPages.has(film) || !film.title || !Number.isInteger(Number(film.year)) || !validDate(film.release) || !Array.isArray(film.daily) || (typeof allowInFilmListings === 'function' && !allowInFilmListings(film))) return;
        seenPages.add(film);
        var values = new Map(), conflicts = new Set();
        film.daily.forEach(function (row) {
          if (!row || row.bucket || typeof row.total !== 'number' || !Number.isFinite(row.total) || row.total < 0) return;
          var date = manualDate(row, film.release);
          if (!date || date > cutoff) return;
          if (values.has(date) && values.get(date) !== row.total) conflicts.add(date);
          else values.set(date, row.total);
        });
        var last = null;
        values.forEach(function (value, date) {
          if (!conflicts.has(date) && (!last || date > last.date)) last = {title:film.title,year:Number(film.year),date:date,gross:value,manual:true};
        });
        if (last) output.push(last);
      });
    }
    // Optional India-net opening-day observations in manually maintained film entries.
    // They establish a point on the release day, never a later lifetime total.
    if (selectedMetric === 'india' && Array.isArray(window.FILMS)) {
      FILMS.forEach(function (film) {
        if (!film || !film.n || !Number.isInteger(Number(film.y)) || !validDate(film.release) || film.release > cutoff ||
            typeof film.day1IndiaNet !== 'number' || !Number.isFinite(film.day1IndiaNet) || film.day1IndiaNet <= 0 ||
            (typeof allowInFilmListings === 'function' && !allowInFilmListings(film))) return;
        output.push({title:film.n,year:Number(film.y),date:film.release,gross:film.day1IndiaNet,manual:true});
      });
    }
    // Manual film-page cumulative series are already part of the site's data.
    // Use their release dates and day numbers; never infer missing daily values.
    if (selectedMetric === 'ww' && typeof FILM_PAGES === 'object' && FILM_PAGES) {
      Object.values(FILM_PAGES).forEach(function (film) {
        if (!film || !film.title || !Number.isInteger(Number(film.year)) || !validDate(film.release) || !Array.isArray(film.wwCum) || (typeof allowInFilmListings === 'function' && !allowInFilmListings(film))) return;
        var start = Date.parse(film.release + 'T00:00:00Z');
        var latest = null, byDay = new Map(), conflicts = new Set();
        film.wwCum.forEach(function (point) {
          if (!point || !Number.isInteger(point.d) || point.d < 1 || typeof point.v !== 'number' || !Number.isFinite(point.v) || point.v <= 0) return;
          if (byDay.has(point.d) && byDay.get(point.d) !== point.v) conflicts.add(point.d);
          else byDay.set(point.d, point.v);
        });
        byDay.forEach(function(value,day) {
          if (conflicts.has(day)) return;
          var date = new Date(start + (day - 1) * 86400000).toISOString().slice(0,10);
          if (date <= cutoff && (!latest || date > latest.date)) latest = {title:film.title,year:Number(film.year),date:date,gross:value,manual:true};
        });
        if (latest) output.push(latest);
      });
    }
    // Merge the same film across saved feeds and curated pages, preferring
    // the later dated point and a manual point on a tie.
    var unique = new Map();
    output.forEach(function (row) {
      var id = typeof FilmCatalog !== 'undefined' ? FilmCatalog.identity(row.title,row.year) : row.year + ':' + row.title.toLowerCase();
      var old = unique.get(id);
      if (!old || row.date > old.date || (row.date === old.date && row.manual && !old.manual)) unique.set(id,row);
    });
    return Array.from(unique.values()).sort(function(a,b){return b.gross-a.gross || a.title.localeCompare(b.title);});
  }
  async function render() {
    var selected=input.value, mode=metric.value; tbody.replaceChildren();
    var match=/^(\d{4})-(0[1-9]|1[0-2])$/.exec(selected);
    if (!match) { status.textContent='Choose a month and year.'; return; }
    var endOfMonth=new Date(Date.UTC(Number(match[1]),Number(match[2]),0)).toISOString().slice(0,10);
    var today=indiaToday();
    if (selected > today.slice(0,7)) { status.textContent='Choose the current month or an earlier month.'; return; }
    var cutoff=endOfMonth > today ? today : endOfMonth;
    status.textContent='Loading saved box-office data…';
    try {
      var data=await getData(); if (input.value!==selected || metric.value!==mode) return;
      var rows=collect(data,cutoff,mode);
      status.textContent=rows.length ? 'Showing the top ' + Math.min(rows.length,100) + ' of ' + rows.length + ' films with usable data through ' + cutoff + '. Coverage is incomplete; compare the latest data dates.' : 'No usable records are available through ' + cutoff + '.';
      rows.slice(0,100).forEach(function(row,index){
        var tr=document.createElement('tr');
        function td(text){var node=document.createElement('td'); node.textContent=text;tr.appendChild(node);return node;}
        td(String(index+1)); var title=td('');
        if (typeof filmTitleHref==='function'){var a=document.createElement('a');a.href=filmTitleHref(row.title,row.year);a.textContent=row.title+' · '+row.year;title.appendChild(a);} else title.textContent=row.title+' · '+row.year;
        td('₹'+row.gross.toLocaleString('en-IN',{maximumFractionDigits:2})+' Cr');td(row.date);tbody.appendChild(tr);
      });
    } catch (error) { if (input.value===selected && metric.value===mode) status.textContent='Unable to load the saved data. Try again later.'; }
  }
  input.addEventListener('change',render); metric.addEventListener('change',render);
  document.addEventListener('DOMContentLoaded',function(){
    var previousShowPage = window.showPage;
    if (typeof previousShowPage === 'function') window.showPage = function (section) { var result = previousShowPage.apply(this, arguments); if (section === 'progression') render(); return result; };
    var back=document.getElementById('site-back');
    if (back) back.addEventListener('click',function(){if(history.state && (history.state.openedOnSite || history.state.section)) history.back(); else showPage('main');});
    var results=document.getElementById('gs-results');
    if(results) results.addEventListener('click',function(event){if(!event.target.closest('a,[onclick],button')) return; setTimeout(function(){var search=document.getElementById('global-search');if(search) search.value='';results.replaceChildren();results.style.display='none';},0);});
    var footer=document.createElement('footer'); footer.className='site-source-footer';
    footer.innerHTML='Box-office figures and verdicts include estimates from <a href="https://www.sacnilk.com/" target="_blank" rel="noopener noreferrer">Sacnilk</a> and site entries. <a href="#/about">About the data</a>.';
    document.body.appendChild(footer);
    var initial=window.location.hash; if(initial==='#/progression') render();
  });
  window.addEventListener('hashchange',function(){if(window.location.hash==='#/progression') render();});
})();
