export const CORE_FIVE_TEAMS = [
  { id: 'MAN', name: 'Mancheli', color: '#FF9500', players: [] },
  { id: 'SS', name: 'Super Strikers', color: '#B23A2E', players: [] },
  { id: 'RAN', name: 'Rangers', color: '#3F7A4E', players: [] },
  { id: 'MAS', name: 'Masters', color: '#FF9500', players: [] },
  { id: 'OXF', name: 'Oxford', color: '#2E5A8F', players: [] },
];

export const INITIAL_SHELL_STATE = {
  homepage: {
    carousel: [],
    jerseys: { u13: [], u15: [], u17: [], wazae: [] },
    upcoming_fixtures: [],
  },
  categories: {
    'ruiru-titans-league-oct-nov-2026': {
      label: 'Ruiru Titans League',
      mode: 'league',
      format: 'double',
      teams: CORE_FIVE_TEAMS,
      fixtures: [],
    },
  },
};
