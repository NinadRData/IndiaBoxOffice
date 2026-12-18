'use strict';

// Retrospective approximation of the site's opening predictor.
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const { execFileSync } = require('child_process');
const root = __dirname;

function read(name) {
  const file = path.join(root, 'data', name);

  return JSON.parse(
    fs.readFileSync(file, 'utf8')
  );
}

function id(row) {
  return (
    String(row.url || '') + '|' +
    String(row.year || '')
  );
}

function isoDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) {
    return null;
  }

  const date = new Date(value + 'T00:00:00Z');

  if (
    Number.isNaN(date.getTime()) ||
    date.toISOString().slice(0, 10) !== value
  ) {
    return null;
  }

  return date;
}

function add(date, days) {
  return new Date(
    date.getTime() + days * 86400000
  );
}

function iso(date) {
  return date.toISOString().slice(0, 10);
}

// Calculate the first complete Friday–Sunday India-net total.
function weekend(row) {
  const release = isoDate(row.release);

  if (
    !release ||
    release.getUTCFullYear() !== Number(row.year)
  ) {
    return null;
  }

  const day = release.getUTCDay();

  // Wednesday, Thursday and Friday releases.
  if (
    ![3, 4, 5].includes(day) ||
    !Array.isArray(row.days)
  ) {
    return null;
  }

  const friday = add(release, 5 - day);
  let total = 0;

  for (let i = 0; i < 3; i++) {
    const current = add(friday, i);
    const expected = iso(current);

    const dayIndex =
      Math.round(
        (current - release) / 86400000
      ) + 1;

    const rows = row.days.filter(function (item) {
      return (
        item &&
        item.date === expected &&
        item.day === dayIndex
      );
    });

    if (
      rows.length !== 1 ||
      typeof rows[0].indiaNet !== 'number' ||
      !Number.isFinite(rows[0].indiaNet) ||
      rows[0].indiaNet < 0
    ) {
      return null;
    }

    total += rows[0].indiaNet;
  }

  if (total <= 0) return null;

  return {
    release: iso(release),
    end: iso(add(friday, 2)),
    amount: total
  };
}

const history = read('historical.json').films || [];
const discovered = read('discovered.json').films || [];
const saved = read('opening_history.json').films || [];
const reception = read('reception.json').films || [];

// Read the verified film seeds used by opening_lab.py.
// These provide cast, director and language information for
// historical films that may not have reception metadata yet.
const seeds = JSON.parse(
  execFileSync(
    'python',
    [
      '-c',
      'import json, opening_lab; print(json.dumps(opening_lab.SEEDS))'
    ],
    {
      cwd: root,
      encoding: 'utf8'
    }
  )
);

const seedById = new Map(
  seeds.map(function (row) {
    return [id(row), row];
  })
);
const industries =
  read('historical_totals.json').industryFilms || [];

const eligibleLanguages = new Set([
  'hindi',
  'tamil',
  'telugu',
  'malayalam',
  'kannada'
]);

// Combine existing language labels by source URL and year.
const languages = new Map();

for (
    const row of [
    ...history,
    ...discovered,
    ...saved,
    ...seeds,
    ...industries
  ]
) {
  if (!row || !row.url || !row.year) continue;

  const key = id(row);

  for (const value of [row.language, row.industry]) {
    const language = String(value || '')
      .toLowerCase()
      .trim();

    if (!eligibleLanguages.has(language)) continue;

    if (!languages.has(key)) {
      languages.set(key, new Set());
    }

    languages.get(key).add(language);
  }
}

const metadata = new Map();

for (const row of reception) {
  if (
    row &&
    row.url &&
    row.year &&
    !metadata.has(id(row))
  ) {
    metadata.set(id(row), row);
  }
}

const byId = new Map();
const conflicts = new Set();

for (
  const row of [
    ...history,
    ...discovered,
    ...saved
  ]
) {
  if (
    !row ||
    !row.url ||
    Number(row.year) < 2021
  ) {
    continue;
  }

  const result = weekend(row);

  if (!result) continue;

  const key = id(row);

  if (byId.has(key)) {
    const previous = byId.get(key);

    if (
      previous.release !== result.release ||
      Math.abs(previous.actual - result.amount) > 0.01
    ) {
      conflicts.add(key);
    }

    continue;
  }

  const meta = metadata.get(key) || {};
  const seed = seedById.get(key) || {};

  const cast =
    Array.isArray(seed.cast) && seed.cast.length
      ? seed.cast
      : (Array.isArray(meta.actors) ? meta.actors : []);

  const first = cast[0];

  const actor = typeof first === 'string'
    ? first
    : (first && first.name) || '';

  const votes = languages.get(key);

  const language = votes && votes.size === 1
    ? [...votes][0]
    : '';

  byId.set(key, {
    title: row.title,
    year: Number(row.year),
    url: row.url,
    release: result.release,
    end: result.end,
    actual: result.amount,
    actor: actor,

    director: typeof seed.director === 'string' && seed.director
      ? seed.director
      : (typeof meta.director === 'string' ? meta.director : ''),

    language: language,
    collectionId: meta.collectionId || null
  });
}

// Load the actual predictor functions from index.html.
const source = fs.readFileSync(
  path.join(root, 'index.html'),
  'utf8'
);

const begin = source.indexOf(
  'function schedulePredictionKey('
);

const end = source.indexOf(
  'function getUpcomingAutoPrediction(',
  begin
);

if (begin < 0 || end < 0) {
  throw new Error(
    'Could not locate the current site predictor in index.html'
  );
}

const context = vm.createContext({
  FILMS: [],
  Intl,
  Date,
  Number,
  Math,
  isFinite
});

vm.runInContext(
  source.slice(begin, end),
  context,
  {timeout: 2000}
);

if (
  typeof context.autoForecastFromFilmData !== 'function'
) {
  throw new Error(
    'Site predictor not available'
  );
}

// Shadow test only: when there are one or two direct actor or
// director comparisons, try adding similar same-language films.
const sitePredictorSource = source.slice(begin, end);

const poolMarker = 'var actorPeers = peers';
const guardMarker = 'if (peers.length < 3) return null;';

if (
  sitePredictorSource.split(poolMarker).length !== 2 ||
  sitePredictorSource.split(guardMarker).length !== 2
) {
  throw new Error(
    'Predictor structure changed; fallback test not run'
  );
}

const candidateSource = sitePredictorSource
  .replace(
    poolMarker,
    'var fallbackPool = peers.slice();\n  ' + poolMarker
  )
  .replace(
    guardMarker,
    `
    if (
      peers.length < 3 &&
      language &&
      peers.some(function (peer) {
        return peer.actorMatch || peer.directorMatch;
      })
    ) {
      var openings = peers
        .map(function (peer) {
          return peer.ow;
        })
        .sort(function (a, b) {
          return a - b;
        });

      var middle = Math.floor(openings.length / 2);

      var anchor = openings.length % 2
        ? openings[middle]
        : (openings[middle - 1] + openings[middle]) / 2;

      var extras = fallbackPool
        .filter(function (peer) {
          return (
            norm(peer.film.l) === language &&
            peers.indexOf(peer) === -1
          );
        })
        .sort(function (a, b) {
          // Prefer openings closest in scale to the direct
          // actor/director comparisons.
          var distance =
            Math.abs(Math.log(a.ow / anchor)) -
            Math.abs(Math.log(b.ow / anchor));

          if (distance) return distance;

          var years =
            Number(b.film.y) - Number(a.film.y);

          if (years) return years;

          return String(b.film.release || '')
            .localeCompare(
              String(a.film.release || '')
            );
        });

      for (
        var i = 0;
        i < extras.length && peers.length < 3;
        i++
      ) {
        peers.push(extras[i]);
      }
    }

    ${guardMarker}
    `
  );

const shadowContext = vm.createContext({
  FILMS: [],
  Intl,
  Date,
  Number,
  Math,
  isFinite
});

vm.runInContext(
  candidateSource,
  shadowContext,
  {timeout: 2000}
);

// Determine today's calendar date in India.
const today = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit'
}).formatToParts(new Date());

const parts = Object.fromEntries(
  today.map(function (part) {
    return [part.type, part.value];
  })
);

const todayIso =
  parts.year + '-' +
  parts.month + '-' +
  parts.day;

const films = [...byId.entries()]
  .filter(function (entry) {
    const key = entry[0];
    const row = entry[1];

    return (
      !conflicts.has(key) &&
      row.end < todayIso
    );
  })
  .map(function (entry) {
    return entry[1];
  })
  .sort(function (a, b) {
    return a.release.localeCompare(b.release);
  });

const cases = [];
const fallbackCases = [];
let attempted = 0;

for (const target of films) {
  if (!target.language || !target.actor) {
    continue;
  }

  attempted++;

  // Simulate making the forecast seven days before release.
  const cutoff = iso(
    add(isoDate(target.release), -7)
  );

  const prior = films.filter(function (film) {
    return film.end < cutoff;
  });

  // Do not use historical lifetime totals: those may not have
  // been known at the forecast date.
  context.FILMS = prior.map(function (film) {
    return {
      n: film.title,
      y: film.year,
      l: film.language,
      ow: film.actual,
      india: null,
      ww: null,
      ff: null,
      billedActors: film.actor ? [film.actor] : [],
      actors: film.actor ? [film.actor] : [],
      director: film.director,
      release: film.release,
      collectionId: film.collectionId
    };
  });

  let prediction = null;

  try {
    prediction = context.autoForecastFromFilmData({
      title: target.title,
      date: target.release,
      lang: target.language,
      leadActor: target.actor,
      director: target.director
    });
  } catch (error) {
    throw new Error(
      'Predictor failed for ' +
      target.title +
      ': ' +
      error.message
    );
  }

   // Test in a separate sandbox. This does not change
  // the predictor shown to visitors.
  shadowContext.FILMS = context.FILMS;

  let fallback;

  try {
    fallback = shadowContext.autoForecastFromFilmData({
      title: target.title,
      date: target.release,
      lang: target.language,
      leadActor: target.actor,
      director: target.director
    });
  } catch (error) {
    throw new Error(
      'Fallback test failed for ' +
      target.title +
      ': ' +
      error.message
    );
  }

  const baselineAvailable =
    prediction &&
    prediction.ow &&
    Number.isFinite(prediction.ow.mid) &&
    prediction.ow.mid > 0;

  if (
    !baselineAvailable &&
    fallback &&
    fallback.ow &&
    Number.isFinite(fallback.ow.mid) &&
    fallback.ow.mid > 0
  ) {
    const error = Math.abs(
      fallback.ow.mid - target.actual
    );

       // Reference: the median opening of up to eight recent
    // same-language films available before the forecast cutoff.
    const referenceFilms = prior
      .filter(function (film) {
        return film.language === target.language;
      })
      .sort(function (a, b) {
        return b.release.localeCompare(a.release);
      })
      .slice(0, 8);

    const referenceEstimate = referenceFilms.length >= 3
      ? median(
          referenceFilms.map(function (film) {
            return film.actual;
          })
        )
      : null;

    fallbackCases.push({
      referenceEstimate: referenceEstimate,

      referenceAbsoluteError:
        referenceEstimate === null
          ? null
          : Math.abs(
              referenceEstimate - target.actual
            ),
      title: target.title,
      release: target.release,
      language: target.language,

      actual:
        Math.round(target.actual * 100) / 100,

      estimate: fallback.ow.mid,

      absoluteError:
        Math.round(error * 100) / 100,

      percentageError:
        Math.round(
          error / target.actual * 1000
        ) / 10,

      comparisons:
        Array.isArray(fallback.autoComparableFilms)
          ? fallback.autoComparableFilms
          : []
    });
  }

  if (
    !prediction ||
    !prediction.ow ||
    !Number.isFinite(prediction.ow.mid) ||
    prediction.ow.mid <= 0
  ) {
    continue;
  }

  const estimate = prediction.ow.mid;
  const error = Math.abs(
    estimate - target.actual
  );

  cases.push({
    title: target.title,
    release: target.release,
    language: target.language,

    actual:
      Math.round(target.actual * 100) / 100,

    estimate: estimate,

    absoluteError:
      Math.round(error * 100) / 100,

    percentageError:
      Math.round(
        error / target.actual * 1000
      ) / 10,

    comparisons:
      Array.isArray(prediction.autoComparableFilms)
        ? prediction.autoComparableFilms
        : []
  });
}

function median(values) {
  if (!values.length) return null;

  values.sort(function (a, b) {
    return a - b;
  });

  const middle = Math.floor(values.length / 2);

  const value = values.length % 2
    ? values[middle]
    : (values[middle - 1] + values[middle]) / 2;

  return Math.round(value * 100) / 100;
}

// Compare both methods only where a reference estimate exists.
const matchedFallback = fallbackCases.filter(
  function (item) {
    return Number.isFinite(item.referenceEstimate);
  }
);

function meanError(items, field) {
  if (!items.length) return null;

  const total = items.reduce(
    function (sum, item) {
      return sum + item[field];
    },
    0
  );

  return Math.round(
    total / items.length * 100
  ) / 100;
}

const output = {
  generatedAt: new Date().toISOString(),

  method: 'site-js-historical-approximation-v1',

  metric: 'first Friday–Sunday India net, ₹ crore',

  attemptedFilms: attempted,

  predictedFilms: cases.length,

  meanAbsoluteErrorCr: cases.length
    ? Math.round(
        cases.reduce(function (sum, item) {
          return sum + item.absoluteError;
        }, 0) / cases.length * 100
      ) / 100
    : null,

  medianAbsolutePercentageError: median(
    cases.map(function (item) {
      return item.percentageError;
    })
  ),

  caveats: [
    'Retrospective approximation: current TMDB credits and languages may not have been known at the forecast date.',

    'Only earlier Friday–Sunday daily totals are used. Historical India and worldwide lifetime totals are omitted to prevent future-result leakage, so sequel weighting and lifetime estimates differ from the live predictor.',

    'Only films with a known language and first-billed actor are evaluated; the sample may not represent all releases.'
  ],

   cases: cases,

  fallbackExperiment: {
    description:
      'Same-language films supplement one or two direct ' +
      'actor/director matches; test only.',

      additionalFilms: fallbackCases.length,

    matchedReferenceFilms: matchedFallback.length,

    referenceMethod:
      'Median of up to eight most recent same-language ' +
      'openings, minimum three.',

    referenceMaeCr: meanError(
      matchedFallback,
      'referenceAbsoluteError'
    ),

    fallbackMaeOnSameFilmsCr: meanError(
      matchedFallback,
      'absoluteError'
    ),

    meanAbsoluteErrorCr: fallbackCases.length
      ? Math.round(
          fallbackCases.reduce(function (sum, item) {
            return sum + item.absoluteError;
          }, 0) / fallbackCases.length * 100
        ) / 100
      : null,

    medianAbsolutePercentageError: median(
      fallbackCases.map(function (item) {
        return item.percentageError;
      })
    ),

    cases: fallbackCases
  }
};

fs.writeFileSync(
  path.join(root, 'data', 'site_opening_backtest.json'),
  JSON.stringify(output, null, 2) + '\n'
);

console.log(
  JSON.stringify({
    attemptedFilms: attempted,
    predictedFilms: cases.length,
    meanAbsoluteErrorCr: output.meanAbsoluteErrorCr,
    medianAbsolutePercentageError:
      output.medianAbsolutePercentageError
  })
);
