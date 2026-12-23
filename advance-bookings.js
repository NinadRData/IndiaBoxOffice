(function () {
  var status = document.getElementById('home-booking-status');
  var list = document.getElementById('home-booking-list');
  if (!status || !list) return;

  var root = '#/advance-bookings';
  var validSource = /^https:\/\/www\.sacnilk\.com\/livetracker\/([A-Za-z0-9_-]+_Advance-Booking-Live)$/;
  var datePattern = /^\d{4}-\d{2}-\d{2}$/;
  var today = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'
  }).format(new Date());
  var dates = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'
  });
  var timestamps = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'
  });

  function make(tag, text) {
    var node = document.createElement(tag);
    if (text != null) node.textContent = text;
    return node;
  }

  function link(text, href) {
    var node = make('a', text);
    node.href = href;
    return node;
  }

  function id(film) {
    var match = film && validSource.exec(film.source || '');
    return match && typeof film.title === 'string' && film.title.trim() ? match[1] : null;
  }

  function bookingLink(film) {
    return link(film.title, root + '/' + encodeURIComponent(id(film)));
  }

  function money(crore) {
    if (!Number.isFinite(crore)) return '—';
    var value = crore >= 1 ? crore : crore >= .01 ? crore * 100 : crore * 10000000;
    var unit = crore >= 1 ? ' Cr' : crore >= .01 ? ' L' : '';
    return '₹' + value.toLocaleString('en-IN', { maximumFractionDigits: 2 }) + unit;
  }

  function dateLabel(date) {
    var parsed = datePattern.test(date || '') ? Date.parse(date + 'T12:00:00Z') : NaN;
    return Number.isFinite(parsed) ? dates.format(parsed) : '—';
  }

  function table(host, label, headings, data) {
    var frame = make('div');
    frame.className = 'home-results-table';
    var grid = make('table');
    grid.setAttribute('aria-label', label);
    var header = grid.createTHead().insertRow();

    headings.forEach(function (heading) {
      var cell = make('th', heading);
      cell.scope = 'col';
      header.append(cell);
    });

    var body = grid.createTBody();
    data.forEach(function (values) {
      var row = body.insertRow();
      values.forEach(function (value) {
        var cell = row.insertCell();
        if (value instanceof Node) cell.append(value);
        else cell.textContent = value;
      });
    });

    frame.append(grid);
    host.append(frame);
    if (typeof paginateFilmRows === 'function') {
      paginateFilmRows(host, Array.from(body.rows), label);
    }
  }

  function renderGroup(label, films, released) {
    var group = make('section');
    group.className = 'booking-group';
    group.append(make('h3', label));
    list.append(group);
    if (!films.length) {
      group.append(make('p', 'No bookings reported.'));
      return;
    }

   table(group, label, [
  '#',
  'Film',
  'Without blocks',
  'With blocks',
  released ? 'Booking window' : 'Release'
],
  films.slice().sort(function(a, b) {
    return b.grossCr - a.grossCr;
  }).map(function(film, i) {

    var withoutBlocks =
      Number.isFinite(film.withoutBlocksCr)
        ? film.withoutBlocksCr
        : (
            film.withoutBlocks === true ||
            film.metric ===
              'india_total_advance_gross_without_blocks'
          )
          ? film.grossCr
          : null;

    var withBlocks =
      Number.isFinite(film.withBlocksCr)
        ? film.withBlocksCr
        : null;

    return [
      String(i + 1),
      bookingLink(film),

      withoutBlocks !== null
        ? money(withoutBlocks)
        : '—',

      withBlocks !== null
        ? money(withBlocks)
        : '—',

      released
        ? 'Next ' + film.windowDays +
          (film.windowDays === 1 ? ' day' : ' days')
        : dateLabel(film.releaseDate)
    ];
  })
);
  }

  var feedRequest = fetch('data/advance_bookings.json', { cache: 'no-cache' })
    .then(function (response) {
      if (!response.ok) throw new Error('Booking feed unavailable');
      return response.json();
    })
    .then(function (feed) {
      var updated = Date.parse(feed.updatedAt);
      if (!Array.isArray(feed.films) || !Number.isFinite(updated)) throw new Error('Invalid booking feed');
      var released = Array.isArray(feed.inRelease) ? feed.inRelease : [];
      var upcoming = feed.films.filter(function (film) {
        return id(film) && Number.isFinite(film.grossCr) && datePattern.test(film.releaseDate || '') &&
          film.releaseDate >= today;
      });
      var running = released.filter(function (film) {
        return id(film) && Number.isFinite(film.grossCr) && Number.isInteger(film.windowDays);
      });

      var pages = new Map();
      feed.films.concat(released, Object.values(feed.archive || {})).forEach(function (film) {
        if (id(film)) pages.set(id(film), film);
      });
      var live = new Set(upcoming.concat(running).map(id));

      status.textContent = 'Updated ' + timestamps.format(updated) + ' IST' +
        (Date.now() - updated > 86400000 ? ' · feed may be out of date' : '');

      list.replaceChildren();
      renderGroup('Upcoming releases', upcoming, false);
      renderGroup('Already released · future shows', running, true);

      var saved = Array.from(pages.values()).filter(function (film) { return !live.has(id(film)); });
      if (saved.length) {
        var archive = make('details');
        archive.className = 'booking-group';
        archive.append(make('summary', 'Past advance bookings'));
        saved.sort(function (a, b) { return (b.releaseDate || '').localeCompare(a.releaseDate || ''); });
        table(archive, 'Past advance bookings', ['Film', 'Release'],
          saved.map(function (film) { return [bookingLink(film), dateLabel(film.releaseDate)]; })
        );
        list.append(archive);
      }

      return pages;
    })
    .catch(function () {
      status.textContent = 'Advance bookings are currently unavailable.';
      return null;
    });

  function showDetail(hash, identity) {
    var page = document.getElementById('page-advance-booking');
    if (!page) {
      page = make('div');
      page.id = 'page-advance-booking';
      page.className = 'page';
      document.getElementById('page-main').after(page);
    }

    var hero = make('div');
       hero.className = 'page-hero booking-detail-hero';
    var heading = make('h1', 'Advance bookings');
    hero.append(
      link('← Advance bookings', root),
      make('p', 'India advance bookings'),
      heading
    );

    var content = make('section');
    content.className = 'booking-detail-content';

    page.replaceChildren(hero, content);
    content.append(make('p', 'Loading show dates…'));
    showPage('advance-booking', true);

    feedRequest.then(function (pages) {
      if (window.location.hash !== hash) return;
      var film = pages && pages.get(identity);
      content.replaceChildren();
      if (!film) {
        content.append(make('p', pages ? 'This booking record is unavailable.' : 'The booking feed could not be loaded.'));
        return;
      }

      heading.textContent = film.title;
      if (film.releaseDate) content.append(make('p', 'India release · ' + dateLabel(film.releaseDate)));
      if (Number.isFinite(Date.parse(film.splitUpdatedAt))) {
        content.append(make('p', 'Show-date table collected ' +
          timestamps.format(Date.parse(film.splitUpdatedAt)) + ' IST'));
      }
      if (!Array.isArray(film.days) || !film.days.length) {
        content.append(make('p', 'A show-date split is unavailable for this film.'));
        return;
      }

        var days = film.days;
      var peak = days.reduce(function (best, row) {
        return row.grossCr > best.grossCr ? row : best;
      });
      var cards = make('dl');
      cards.className = 'booking-summary';

      function addMetric(label, value, note) {
        var card = make('div');
        card.append(make('dt', label), make('dd', value), make('small', note));
        cards.append(card);
      }

      addMetric('Show dates', String(days.length),
        dateLabel(days[0].date) + ' to ' + dateLabel(days[days.length - 1].date));
      addMetric('Highest by show date', money(peak.grossCr), dateLabel(peak.date));
      addMetric('Excluding blocked seats', money(peak.withoutBlocksCr),
        'On the highest-grossing show date');
      content.append(cards);

      var breakdown = make('section');
      breakdown.className = 'booking-breakdown';
      breakdown.append(make('h2', 'Advance gross by show date'));
      var bars = make('ul');

      days.forEach(function (day) {
        var item = make('li');
        var scale = peak.grossCr > 0 ? day.grossCr / peak.grossCr : 0;
        var track = make('span');
        track.className = 'booking-bar-track';
        track.setAttribute('aria-hidden', 'true');
        var fill = make('span');
        fill.style.width = Math.max(0, Math.min(100, scale * 100)) + '%';
        track.append(fill);
        item.append(
          make('span', day.day + ' · ' + dateLabel(day.date)),
          track,
          make('strong', money(day.grossCr))
        );
        bars.append(item);
      });

      breakdown.append(bars);
      content.append(breakdown, make('h2', 'Show-date breakdown'));

      table(content, film.title + ' advance booking by show date',
        ['Show date', 'Day', 'India gross', 'Excl. blocked seats', 'Tickets booked', 'Shows', 'Status'],
        film.days.map(function (day) {
          return [dateLabel(day.date), day.day, money(day.grossCr), money(day.withoutBlocksCr),
            day.tickets || '—', day.shows || '—', day.status || '—'];
        })
      );
    });
  }

  window.restoreAdvanceBookingRoute = function () {
    var hash = window.location.hash;
    if (hash === root) {
      showPage('main', true);
      requestAnimationFrame(function () {
        if (window.location.hash !== root) return;
        var tab = document.getElementById('box-office-tab-advance-bookings');
        if (tab) {
          tab.click();
          tab.scrollIntoView({ block: 'start' });
        }
      });
      return true;
    }

    var match = /^#\/advance-bookings\/([A-Za-z0-9_-]+_Advance-Booking-Live)$/.exec(hash);
    if (!match) return false;
    showDetail(hash, match[1]);
    return true;
  };
})();
