const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thur', 'Fri', 'Sat'];

const MONTH_INDEX_MAP = {
  jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
  jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12,
};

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

export const formatDateWithTime = (dateStr, timeStr = '15:00') => {
  if (!dateStr) return '';
  const parts = dateStr.split('-');
  if (parts.length === 3) {
    const y = parseInt(parts[0], 10);
    const m = parseInt(parts[1], 10) - 1;
    const d = parseInt(parts[2], 10);
    const dt = new Date(y, m, d);
    const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return `${dayNames[dt.getDay()]}, ${String(d).padStart(2, '0')} ${monthNames[m]} · ${timeStr}`;
  }
  return `${dateStr} · ${timeStr}`;
};

export const getFixtureDateSortValue = (dateStr) => {
  if (!dateStr) return Number.MAX_SAFE_INTEGER;
  const s = String(dateStr).trim();
  if (!s || /^tbd/i.test(s) || /upcoming/i.test(s)) return Number.MAX_SAFE_INTEGER;

  const timeMatch = s.match(/(\d{1,2}):(\d{2})/);
  const hour = timeMatch ? parseInt(timeMatch[1], 10) : 0;
  const minute = timeMatch ? parseInt(timeMatch[2], 10) : 0;

  const isoMatch = s.match(/(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (isoMatch) {
    const yr = parseInt(isoMatch[1], 10);
    const mon = parseInt(isoMatch[2], 10);
    const day = parseInt(isoMatch[3], 10);
    return new Date(yr, mon - 1, day, hour, minute).getTime();
  }

  const dmMatch = s.match(/\b(\d{1,2})\s+([A-Za-z]{3})[a-z]*\b(?:\s+(\d{4}))?/);
  if (dmMatch) {
    const day = parseInt(dmMatch[1], 10);
    const mon = MONTH_INDEX_MAP[dmMatch[2].toLowerCase()] || 0;
    const yr = dmMatch[3] ? parseInt(dmMatch[3], 10) : 2026;
    if (mon > 0) {
      return new Date(yr, mon - 1, day, hour, minute).getTime();
    }
  }

  const mdMatch = s.match(/\b([A-Za-z]{3})[a-z]*\s+(\d{1,2})\b(?:,?\s*(\d{4}))?/);
  if (mdMatch) {
    const mon = MONTH_INDEX_MAP[mdMatch[1].toLowerCase()] || 0;
    const day = parseInt(mdMatch[2], 10);
    const yr = mdMatch[3] ? parseInt(mdMatch[3], 10) : 2026;
    if (mon > 0) {
      return new Date(yr, mon - 1, day, hour, minute).getTime();
    }
  }

  return Number.MAX_SAFE_INTEGER;
};

export const compareFixturesByDate = (a, b) => {
  const da = getFixtureDateSortValue(a?.date);
  const db = getFixtureDateSortValue(b?.date);
  if (da !== db) return da - db;

  const ra = Number(a?.round ?? a?.round_index ?? 999999);
  const rb = Number(b?.round ?? b?.round_index ?? 999999);
  if (ra !== rb) return ra - rb;

  const na = parseInt(String(a?.id || '').replace(/\D+/g, ''), 10) || 999999;
  const nb = parseInt(String(b?.id || '').replace(/\D+/g, ''), 10) || 999999;
  return na - nb;
};

export const parseDaysConfig = (rawDays, defaultTime = '15:00', defaultCount = 1) => {
  const config = {
    1: { enabled: false, matches: defaultCount, time: defaultTime },
    2: { enabled: false, matches: defaultCount, time: defaultTime },
    3: { enabled: false, matches: defaultCount, time: defaultTime },
    4: { enabled: false, matches: defaultCount, time: defaultTime },
    5: { enabled: false, matches: defaultCount, time: defaultTime },
    6: { enabled: true, matches: Math.max(1, defaultCount), time: defaultTime },
    0: { enabled: true, matches: Math.max(1, defaultCount), time: defaultTime },
  };
  if (Array.isArray(rawDays)) {
    rawDays.forEach((item) => {
      if (typeof item === 'number' && config[item]) {
        config[item].enabled = true;
      } else if (item && typeof item === 'object') {
        const dNum = Number(item.day ?? item.num ?? item.dayNum);
        if (config[dNum]) {
          config[dNum] = {
            enabled: item.enabled !== false,
            matches: Math.max(1, parseInt(item.matches || item.count || defaultCount, 10)),
            time: item.time || defaultTime,
          };
        }
      }
    });
  } else if (rawDays && typeof rawDays === 'object') {
    Object.entries(rawDays).forEach(([k, v]) => {
      const dNum = Number(k);
      if (config[dNum]) {
        if (typeof v === 'number') {
          config[dNum] = { enabled: v > 0, matches: Math.max(1, v), time: defaultTime };
        } else if (typeof v === 'boolean') {
          config[dNum] = { enabled: v, matches: defaultCount, time: defaultTime };
        } else if (v && typeof v === 'object') {
          config[dNum] = {
            enabled: v.enabled !== false,
            matches: Math.max(1, parseInt(v.matches || v.count || defaultCount, 10)),
            time: v.time || defaultTime,
          };
        }
      }
    });
  }
  return config;
};

export function getOptimizedMediaUrl(url, width = 640) {
  if (!url || typeof url !== 'string') return url;
  if (!url.startsWith('/media/') || /\.svg(?:$|\?)/i.test(url)) return url;
  if (url.includes('fmt=webp') || url.includes('w=')) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}w=${width}&fmt=webp`;
}
