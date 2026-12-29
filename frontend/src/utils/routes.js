export const SITE_ORIGIN = 'https://ruirutitans.com';

export const VIEW_TO_PATH = {
  home: '/',
  about: '/about/',
  championship: '/championship/',
  table: '/standings/',
  fixtures: '/fixtures/',
  results: '/results/',
  friendlies: '/friendlies/',
  duty: '/duty-roster/',
  cup: '/cup/',
  stats: '/stats/',
  predictions: '/predictions/',
  transfers: '/transfers/',
  highlights: '/highlights/',
  archives: '/archives/',
};

export const PATH_TO_VIEW = {
  '/': 'home',
  '/about/': 'about',
  '/championship/': 'championship',
  '/categories/': 'championship',
  '/standings/': 'table',
  '/table/': 'table',
  '/fixtures/': 'fixtures',
  '/results/': 'results',
  '/friendlies/': 'friendlies',
  '/duty-roster/': 'duty',
  '/cup/': 'cup',
  '/stats/': 'stats',
  '/predictions/': 'predictions',
  '/transfers/': 'transfers',
  '/highlights/': 'highlights',
  '/archives/': 'archives',
};

export const VIEW_SEO_META = {
  home: {
    title: 'Ruiru Titans FC — Official Club Portal, Fixtures, Results & Standings',
    description:
      'Official portal of Ruiru Titans FC in Ruiru, Kiambu County, Kenya. Follow live league standings, upcoming fixtures, completed match results, friendlies, and player stats.',
    canonicalPath: '/',
  },
  about: {
    title: 'About Ruiru Titans FC — History, Home Ground & Club Info',
    description:
      'Learn about Ruiru Titans FC — our community football club in Ruiru, home ground at Thoome Primary, league and cup competitions, U13–Wazae pathways, club history, and contact details.',
    canonicalPath: '/about/',
  },
  fixtures: {
    title: 'Fixtures | Ruiru Titans FC',
    description:
      'Upcoming Ruiru Titans FC matchdays, kickoff times, venues at Thoome Primary, and full league schedule.',
    canonicalPath: '/fixtures/',
  },
  results: {
    title: 'Match Results | Ruiru Titans FC',
    description:
      'Completed match scores, goalscorers, assists, cards, and match reports for Ruiru Titans FC.',
    canonicalPath: '/results/',
  },
  table: {
    title: 'League Standings | Ruiru Titans FC',
    description:
      'Live Ruiru Titans FC league table with points, goal difference, recent form, and qualification spots.',
    canonicalPath: '/standings/',
  },
  friendlies: {
    title: 'Friendly Fixtures & Results | Ruiru Titans FC',
    description:
      'External club friendlies and internal Ruiru Titans test matches across senior and youth squads.',
    canonicalPath: '/friendlies/',
  },
  championship: {
    title: 'Championship Hub | Ruiru Titans FC',
    description:
      'Ruiru Titans FC Championship Hub featuring live league leaders, recent results, cup brackets, and upcoming matches.',
    canonicalPath: '/championship/',
  },
  cup: {
    title: 'Cup Progression & Brackets | Ruiru Titans FC',
    description:
      'Follow Ruiru Titans FC knockout cup stages, group standings, and tournament progression.',
    canonicalPath: '/cup/',
  },
  stats: {
    title: 'Player Stats & Top Scorers | Ruiru Titans FC',
    description:
      'Golden Boot top scorers, assist leaders, clean sheets, and discipline statistics for Ruiru Titans FC.',
    canonicalPath: '/stats/',
  },
  highlights: {
    title: 'Match Highlights & Media | Ruiru Titans FC',
    description:
      'Watch Ruiru Titans FC match highlights, goals, and club moments from Thoome Primary.',
    canonicalPath: '/highlights/',
  },
  archives: {
    title: 'Season Archives & Past Champions | Ruiru Titans FC',
    description:
      'Historical seasons, past league winners, cup champions, and archived tables of Ruiru Titans FC.',
    canonicalPath: '/archives/',
  },
  transfers: {
    title: 'Squad Transfers & Free Agents | Ruiru Titans FC',
    description:
      'Official Ruiru Titans FC transfer window updates, squad moves, and free agent signings.',
    canonicalPath: '/transfers/',
  },
  duty: {
    title: 'Matchday Duty Roster | Ruiru Titans FC',
    description:
      'Scheduled matchday pitch setup and clean-up duty roster for Ruiru Titans FC teams.',
    canonicalPath: '/duty-roster/',
  },
  predictions: {
    title: 'Season Predictions | Ruiru Titans FC',
    description:
      'Fan and player season predictions and accuracy leaderboard for Ruiru Titans FC.',
    canonicalPath: '/predictions/',
  },
};

export function getPathForView(viewKey) {
  return VIEW_TO_PATH[viewKey] || `/#${viewKey}`;
}

export function resolveViewFromLocation() {
  if (typeof window === 'undefined') return 'home';
  const params = new URLSearchParams(window.location.search);
  if (
    params.get('tactics_standalone') === 'true' ||
    window.location.hash === '#tactics-standalone' ||
    window.location.hash === '#tactics'
  ) {
    return 'tactics';
  }

  let pathname = window.location.pathname || '/';
  if (pathname !== '/' && !pathname.endsWith('/')) {
    pathname = `${pathname}/`;
  }
  if (PATH_TO_VIEW[pathname]) {
    return PATH_TO_VIEW[pathname];
  }

  const hashKey = (window.location.hash || '').replace(/^#/, '');
  if (hashKey === 'duty-roster') return 'duty';
  if (hashKey && VIEW_TO_PATH[hashKey]) return hashKey;

  return 'home';
}

export function applyPageSeo(viewKey) {
  if (typeof document === 'undefined') return;
  const meta = VIEW_SEO_META[viewKey] || VIEW_SEO_META.home;
  document.title = meta.title;

  const descEl = document.querySelector('meta[name="description"]');
  if (descEl) descEl.setAttribute('content', meta.description);

  const canonicalUrl = `${SITE_ORIGIN}${meta.canonicalPath}`;
  let canonEl = document.querySelector('link[rel="canonical"]');
  if (!canonEl) {
    canonEl = document.createElement('link');
    canonEl.setAttribute('rel', 'canonical');
    document.head.appendChild(canonEl);
  }
  canonEl.setAttribute('href', canonicalUrl);

  const ogTitle = document.querySelector('meta[property="og:title"]');
  if (ogTitle) ogTitle.setAttribute('content', meta.title);
  const ogDesc = document.querySelector('meta[property="og:description"]');
  if (ogDesc) ogDesc.setAttribute('content', meta.description);
  const ogUrl = document.querySelector('meta[property="og:url"]');
  if (ogUrl) ogUrl.setAttribute('content', canonicalUrl);
}
