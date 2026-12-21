(function () {
  'use strict';

  function element(tag, text) {
    var node = document.createElement(tag);

    if (text != null) {
      node.textContent = text;
    }

    return node;
  }

  function formatMoney(value) {
    return (
      '₹' +
      Number(value).toLocaleString('en-IN', {
        maximumFractionDigits: 2
      }) +
      ' Cr'
    );
  }

  function formatTime(value) {
    var date = new Date(value);

    if (isNaN(date.getTime())) {
      return 'Unknown';
    }

    return (
      date.toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata',
        dateStyle: 'medium',
        timeStyle: 'short'
      }) +
      ' IST'
    );
  }

  function initArchive() {
    var container = document.getElementById(
      'weekend-box-office'
    );

    if (
      !container ||
      document.getElementById('ibo-weekend-archive')
    ) {
      return;
    }

    var box = element('details');

    box.id = 'ibo-weekend-archive';
    box.className = 'ibo-archive';

    box.appendChild(
      element('summary', 'Saved weekend snapshots')
    );

    var description = element(
      'p',
      'A dated view of the figures saved by your feeds. ' +
      'Totals may be partial, revised later, or missing films; ' +
      'they are India net in ₹ crore.'
    );

    var state = element(
      'p',
      'Open to load saved snapshots.'
    );

    var select = element('select');

    select.setAttribute(
      'aria-label',
      'Choose a saved weekend snapshot'
    );

    select.hidden = true;

    var results = element('div');

    box.append(
      description,
      state,
      select,
      results
    );

    container.appendChild(box);

    box.addEventListener('toggle', async function () {
      if (!box.open) {
        return;
      }

      state.textContent = 'Loading snapshots…';
      select.hidden = true;
      results.replaceChildren();

      try {
        var response = await fetch(
          'data/weekend_snapshots.json',
          {
            cache: 'no-cache'
          }
        );

        if (response.status === 404) {
          state.textContent =
            'No snapshots have been saved yet. ' +
            'The first will appear after a successful capture.';

          return;
        }

        if (!response.ok) {
          throw new Error(
            'HTTP ' + response.status
          );
        }

        var data = await response.json();

        if (
          data.schemaVersion !== 1 ||
          !Array.isArray(data.snapshots)
        ) {
          throw new Error(
            'Invalid archive format'
          );
        }

        var snapshots = data.snapshots
          .filter(function (snapshot) {
            return (
              snapshot &&
              Array.isArray(snapshot.films) &&
              snapshot.weekendStart &&
              snapshot.weekendEnd
            );
          })
          .slice()
          .reverse();

        if (!snapshots.length) {
          state.textContent =
            'No snapshots have been saved yet.';

          return;
        }

        state.textContent =
          'Select a saved observation. Feed times do not ' +
          'necessarily show when the source revised a figure.';

        select.replaceChildren();

        snapshots.forEach(function (snapshot, index) {
          var option = element(
            'option',
            snapshot.weekendStart +
              ' to ' +
              snapshot.weekendEnd +
              ' · saved ' +
              formatTime(snapshot.capturedAt)
          );

          option.value = String(index);

          select.appendChild(option);
        });

        select.hidden = false;

        function render() {
          results.replaceChildren();

          var snapshot = snapshots[
            Number(select.value)
          ];

          if (!snapshot) {
            return;
          }

          var table = element('table');
          var head = element('thead');
          var headerRow = element('tr');

          [
            'Rank',
            'Film',
            'India net',
            'Change',
            'Days',
            'Feed updated'
          ].forEach(function (label) {
            headerRow.appendChild(
              element('th', label)
            );
          });

          head.appendChild(headerRow);
          table.appendChild(head);

          var body = element('tbody');

          snapshot.films.forEach(function (film, index) {
            if (
              !film ||
              typeof film.indiaNet !== 'number' ||
              !Number.isFinite(film.indiaNet)
            ) {
              return;
            }

            var row = element('tr');

            row.appendChild(
              element('td', String(index + 1))
            );

            var title = element('td');

            if (
              typeof window.filmTitleHref === 'function'
            ) {
              var link = element(
                'a',
                film.title || 'Untitled'
              );

              link.href = window.filmTitleHref(
                film.title,
                film.year
              );

              title.appendChild(link);
            } else {
              title.textContent =
                film.title || 'Untitled';
            }

            row.appendChild(title);

            row.appendChild(
              element(
                'td',
                formatMoney(film.indiaNet)
              )
            );

            var change = 'N/A';

            if (
              typeof film.changePercent === 'number' &&
              Number.isFinite(film.changePercent)
            ) {
              change =
                (film.changePercent > 0 ? '+' : '') +
                film.changePercent +
                '%';
            }

            row.appendChild(
              element('td', change)
            );

            row.appendChild(
              element(
                'td',
                String(film.daysReported || 0) + '/3'
              )
            );

            row.appendChild(
              element(
                'td',
                formatTime(film.sourceUpdatedAt)
              )
            );

            body.appendChild(row);
          });

          table.appendChild(body);

          var scroll = element('div');

          scroll.className = 'ibo-archive-scroll';

          scroll.appendChild(table);
          results.appendChild(scroll);
        }

        select.onchange = render;

        render();

      } catch (error) {
        state.textContent =
          'The snapshot archive could not be loaded: ' +
          error.message;
      }
    });
  }

  function installSources() {
    var previous =
      window.mountFilmPagePresentation;

    if (
      typeof previous !== 'function' ||
      window.iboSourcePanelInstalled
    ) {
      return;
    }

    window.iboSourcePanelInstalled = true;

    function mount(root, page) {
      if (
        !root ||
        !page ||
        !window.FilmCatalog ||
        !FilmCatalog.current
      ) {
        return;
      }

      var record = FilmCatalog.current.find(
        page.title,
        Number(page.year)
      );

      if (!record) {
        return;
      }

      var old = root.querySelector(
        '.ibo-source-panel'
      );

      if (old) {
        old.remove();
      }

      var section = element('section');

      section.className = 'ibo-source-panel';

      section.appendChild(
        element(
          'h2',
          'Collections and sources'
        )
      );

      var shown = 0;

      [
        ['India net', 'indiaNet'],
        ['Worldwide gross', 'worldwideGross']
      ].forEach(function (pair) {
        var label = pair[0];
        var field = pair[1];
        var value = record[field];

        if (
          typeof value !== 'number' ||
          !Number.isFinite(value)
        ) {
          return;
        }

        var line = element('p');

        line.appendChild(
          element(
            'strong',
            label + ': ' + formatMoney(value)
          )
        );

        var manual =
          record.manual &&
          record.manual.collections &&
          record.manual.collections[field];

        var source =
          record.sources &&
          record.sources[field];

        if (
          typeof manual === 'number' &&
          Number.isFinite(manual) &&
          manual >= 0
        ) {
          line.appendChild(
            document.createTextNode(
              ' · Manual override; source not recorded here'
            )
          );

        } else if (
          source &&
          source.value === value &&
          typeof source.url === 'string' &&
          /^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(
            source.url
          )
        ) {
          line.appendChild(
            document.createTextNode(' · ')
          );

          var link = element(
            'a',
            'Source page'
          );

          link.href = source.url;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';

          line.appendChild(link);

          if (
            typeof source.time === 'number' &&
            Number.isFinite(source.time)
          ) {
            line.appendChild(
              document.createTextNode(
                ' · Feed updated ' +
                formatTime(source.time)
              )
            );
          }

        } else {
          line.appendChild(
            document.createTextNode(
              ' · Saved figure; source not recorded'
            )
          );
        }

        section.appendChild(line);
        shown++;
      });

      if (shown) {
        section.appendChild(
          element(
            'p',
            'Figures can be revised. Feed update times ' +
            'do not confirm when the source revised a value ' +
            'or whether it is final.'
          )
        );

        root.appendChild(section);
      }
    }

    window.mountFilmPagePresentation = function (
      root,
      page
    ) {
      var result = previous.apply(
        this,
        arguments
      );

      root._iboSourcePage = page;

      try {
        mount(root, page);
      } catch (error) {
        console.warn(
          'Film sources:',
          error
        );
      }

      return result;
    };

    document.addEventListener(
      'film-catalog-ready',
      function () {
        document
          .querySelectorAll(
            '.page[id^="page-film-"]'
          )
          .forEach(function (root) {
            if (root._iboSourcePage) {
              mount(
                root,
                root._iboSourcePage
              );
            }
          });
      }
    );
  }

  function init() {
    initArchive();
    installSources();
  }

  if (document.readyState === 'loading') {
    document.addEventListener(
      'DOMContentLoaded',
      init
    );
  } else {
    init();
  }
})();
