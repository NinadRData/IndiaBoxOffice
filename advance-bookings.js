(function () {
  var status = document.getElementById('home-booking-status');
  var list = document.getElementById('home-booking-list');
  if (!status || !list) return;

  var validSource = /^https:\/\/www\.sacnilk\.com\/livetracker\/[A-Za-z0-9_-]+_Advance-Booking-Live$/;

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function money(crore) {
    var value = crore >= 1 ? crore : crore >= .01 ? crore * 100 : crore * 10000000;
    var unit = crore >= 1 ? ' Cr' : crore >= .01 ? ' L' : '';
    return '₹' + value.toLocaleString('en-IN', { maximumFractionDigits: 2 }) + unit;
  }

  function validFilm(film) {
    return film && typeof film.title === 'string' && film.title.trim() &&
      Number.isFinite(film.grossCr) && film.grossCr > 0 &&
      validSource.test(film.source);
  }

  function renderGroup(label, films, released) {
    var group = make('section', 'booking-group');
    if (released) group.setAttribute('data-released', '');

    var heading = make('h3', '', label);
    group.append(heading);
    list.append(group);

    if (!films.length) {
      group.append(make('p', 'booking-detail', 'No bookings reported in this group.'));
      return;
    }

    var grid = make('div', 'booking-grid');
    group.append(grid);

    var cards = films.map(function (film) {
      var card = make('article', 'booking-card');
      var title = make('a', 'booking-title', film.title);
      var year = film.releaseDate ? Number(film.releaseDate.slice(0, 4)) : null;
      title.href = typeof filmTitleHref === 'function'
        ? filmTitleHref(film.title, year)
        : film.source;

      var period = released
        ? 'Next ' + film.windowDays + (film.windowDays === 1 ? ' day' : ' days')
        : 'Releases ' + new Date(film.releaseDate + 'T12:00:00Z').toLocaleDateString(
            'en-IN', { timeZone: 'UTC', day: 'numeric', month: 'short' }
          );

      var metric = released && !film.withoutBlocks
        ? 'Reported gross'
        : 'Excludes blocked seats';

      var source = make('a', 'booking-source', 'Booking details ↗');
      source.href = film.source;

      card.append(
        title,
        make('div', 'booking-value', money(film.grossCr)),
        make('p', 'booking-detail', period + ' · ' + metric),
        source
      );

      grid.append(card);
      return card;
    });

    if (typeof paginateFilmRows === 'function') {
      paginateFilmRows(group, cards, label + ' advance bookings');
    }
  }

  fetch('data/advance_bookings.json', { cache: 'no-cache' })
    .then(function (response) {
      if (!response.ok) throw new Error('Booking feed unavailable');
      return response.json();
    })
    .then(function (feed) {
      var updated = Date.parse(feed.updatedAt);
      if (!Array.isArray(feed.films) || !Number.isFinite(updated)) {
        throw new Error('Invalid booking feed');
      }

      var today = new Intl.DateTimeFormat('sv-SE', {
        timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'
      }).format(new Date());

      var upcoming = feed.films.filter(function (film) {
        return validFilm(film) &&
          /^\d{4}-\d{2}-\d{2}$/.test(film.releaseDate || '') &&
          film.releaseDate >= today;
      });

      var released = (Array.isArray(feed.inRelease) ? feed.inRelease : [])
        .filter(function (film) {
          return validFilm(film) &&
            Number.isInteger(film.windowDays) && film.windowDays > 0;
        });

      var time = new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'
      }).format(new Date(updated));

      status.textContent = 'Updated ' + time + ' IST' +
        (Date.now() - updated > 24 * 3600000 ? ' · feed may be out of date' : '');

      list.replaceChildren();
      renderGroup('Upcoming releases', upcoming, false);
      renderGroup('Already released · future shows', released, true);
    })
    .catch(function () {
      status.textContent = 'Advance bookings are currently unavailable.';
    });
})();
