const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thur', 'Fri', 'Sat'];

function getOrdinal(day) {
  const mod100 = day % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${day}th`;
  const mod10 = day % 10;
  if (mod10 === 1) return `${day}st`;
  if (mod10 === 2) return `${day}nd`;
  if (mod10 === 3) return `${day}rd`;
  return `${day}th`;
}

export function formatFriendlyDate(iso) {
  if (!iso) return 'TBD';
  const parts = String(iso).split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return iso;
  const [year, month, day] = parts;
  const dt = new Date(year, month - 1, day);
  const weekday = DAY_LABELS[dt.getDay()] || '';
  const currentYear = new Date().getFullYear();
  const base = `${weekday} ${getOrdinal(day)}`;
  return year !== currentYear ? `${base} ${year}` : base;
}
