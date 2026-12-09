import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { api } from '../api/client';

const AGE_GROUP_TABS = [
  { key: 'all', label: 'All Players', color: '#FF9500' },
  { key: 'u13', label: 'U13 (<14)', color: '#5AC8FA' },
  { key: 'u15', label: 'U15 (<17)', color: '#30D158' },
  { key: 'u21', label: 'U21 (<23)', color: '#FF9500' },
  { key: 'wazae', label: 'Wazae (23+)', color: '#BF5AF2' },
  { key: 'unassigned', label: 'Age Unset', color: '#8E8E93' },
];

const MENTALITY_ICONS = {
  balanced: '⚖️',
  attacking: '🔥',
  defensive: '🛡️',
  high_press: '⚡',
  possession: '🎯',
};

const FORMAT_GROUPS = [
  { key: '11v11', label: '11-a-Side' },
  { key: '7v7', label: '7-a-Side (Youth)' },
  { key: '5v5', label: '5-a-Side' },
];

const FIT_BADGE_MAP = {
  preferred: { label: '★ Dashboard Pref', short: '★ Pref', bg: 'rgba(48, 209, 88, 0.22)', color: '#30D158', border: 'rgba(48, 209, 88, 0.5)' },
  natural: { label: '✓ Natural Pos', short: '✓ Nat', bg: 'rgba(10, 132, 255, 0.2)', color: '#5AC8FA', border: 'rgba(10, 132, 255, 0.45)' },
  adaptable: { label: '~ Adaptable', short: '~ Adapt', bg: 'rgba(255, 149, 0, 0.18)', color: '#FFB340', border: 'rgba(255, 149, 0, 0.45)' },
  unassigned: { label: '• Metric Fit', short: '• Metric', bg: 'rgba(142, 142, 147, 0.2)', color: '#D1D1D6', border: 'rgba(142, 142, 147, 0.4)' },
  out_of_position: { label: '! Out of Pos', short: '! OOP', bg: 'rgba(255, 69, 58, 0.2)', color: '#FF6961', border: 'rgba(255, 69, 58, 0.45)' },
};

const SUB_CATEGORY_COLORS = {
  'GK Cover': { bg: 'rgba(255, 214, 10, 0.16)', color: '#FFD60A', border: 'rgba(255, 214, 10, 0.4)' },
  'Defender Sub': { bg: 'rgba(10, 132, 255, 0.16)', color: '#5AC8FA', border: 'rgba(10, 132, 255, 0.4)' },
  'Midfield Sub': { bg: 'rgba(48, 209, 88, 0.16)', color: '#30D158', border: 'rgba(48, 209, 88, 0.4)' },
  'Attacking Sub': { bg: 'rgba(255, 69, 58, 0.16)', color: '#FF6961', border: 'rgba(255, 69, 58, 0.4)' },
  'Impact Sub': { bg: 'rgba(191, 90, 242, 0.16)', color: '#DA8FFF', border: 'rgba(191, 90, 242, 0.4)' },
};

function getRatingColor(score) {
  const n = Number(score) || 0;
  if (n >= 85) return '#30D158';
  if (n >= 72) return '#5AC8FA';
  if (n >= 58) return '#FF9500';
  return '#FF6961';
}

function getShortName(name = '') {
  const parts = String(name).trim().split(/\s+/);
  if (parts.length <= 1) return parts[0] || 'Player';
  return `${parts[0][0]}. ${parts.slice(1).join(' ')}`;
}

function formatFoot(foot) {
  const f = String(foot || 'right').toLowerCase();
  if (f === 'left') return 'L';
  if (f === 'both') return 'L/R';
  return 'R';
}

export default function UltimateTeamView({
  categories = {},
  cmsUser = null,
  onOpenPractices = null,
}) {
  const categoryList = useMemo(() => Object.values(categories || {}), [categories]);

  const [ageGroup, setAgeGroup] = useState('all');
  const [formatTab, setFormatTab] = useState('11v11');
  const [formation, setFormation] = useState('4-3-3');
  const [mentality, setMentality] = useState('balanced');
  const [ratingBasis, setRatingBasis] = useState('latest');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [includeUnassessed, setIncludeUnassessed] = useState(true);
  const [excludedPks, setExcludedPks] = useState([]);
  const [lockedSlots, setLockedSlots] = useState({});

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState(null);
  const [selectedSlotId, setSelectedSlotId] = useState(null);

  const loadUltimateTeam = useCallback(async () => {
    if (!cmsUser) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.ultimateTeam.build({
        ageGroup,
        formation,
        mentality,
        ratingBasis,
        category: categoryFilter,
        includeUnassessed,
        excludedPks,
        lockedSlots,
      });
      setData(res);
    } catch (err) {
      setError(err.message || 'Could not generate Ultimate Team.');
    } finally {
      setLoading(false);
    }
  }, [
    cmsUser,
    ageGroup,
    formation,
    mentality,
    ratingBasis,
    categoryFilter,
    includeUnassessed,
    excludedPks,
    lockedSlots,
  ]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadUltimateTeam();
    }, 100);
    return () => clearTimeout(timer);
  }, [loadUltimateTeam]);

  // Keep selectedSlotId valid when formation changes
  useEffect(() => {
    if (!data?.starters?.length) return;
    const exists = data.starters.some((s) => s.slot_id === selectedSlotId);
    if (!exists) {
      const firstFilled = data.starters.find((s) => s.player) || data.starters[0];
      setSelectedSlotId(firstFilled?.slot_id || null);
    }
  }, [data, selectedSlotId]);

  const handleSelectFormat = (fmtKey) => {
    setFormatTab(fmtKey);
    setLockedSlots({});
    if (fmtKey === '11v11') setFormation('4-3-3');
    else if (fmtKey === '7v7') setFormation('2-3-1');
    else if (fmtKey === '5v5') setFormation('1-2-1');
  };

  const handleSelectFormation = (fKey) => {
    setFormation(fKey);
    setLockedSlots({});
  };

  const handleSelectAgeGroup = (agKey) => {
    setAgeGroup(agKey);
    setLockedSlots({});
    setExcludedPks([]);
  };

  const handleLockPlayerToSlot = (slotId, playerPk) => {
    if (!slotId || !playerPk) return;
    setLockedSlots((prev) => {
      const next = { ...prev };
      // Remove playerPk from any other locked slot first
      Object.keys(next).forEach((k) => {
        if (next[k] === playerPk) delete next[k];
      });
      next[slotId] = playerPk;
      return next;
    });
    setSelectedSlotId(slotId);
  };

  const handleUnlockSlot = (slotId) => {
    setLockedSlots((prev) => {
      const next = { ...prev };
      delete next[slotId];
      return next;
    });
  };

  const handleExcludePlayer = (playerPk) => {
    if (!playerPk) return;
    setLockedSlots((prev) => {
      const next = { ...prev };
      Object.keys(next).forEach((k) => {
        if (next[k] === playerPk) delete next[k];
      });
      return next;
    });
    setExcludedPks((prev) => (prev.includes(playerPk) ? prev : [...prev, playerPk]));
  };

  const handleRestorePlayer = (playerPk) => {
    setExcludedPks((prev) => prev.filter((id) => id !== playerPk));
  };

  const handleResetOverrides = () => {
    setLockedSlots({});
    setExcludedPks([]);
  };

  const formationsInFormat = useMemo(() => {
    const all = data?.available_formations || [];
    return all.filter((f) => f.format === formatTab);
  }, [data, formatTab]);

  const formationScoreMap = useMemo(() => {
    const map = {};
    (data?.formation_comparison || []).forEach((fc) => {
      map[fc.key] = fc;
    });
    return map;
  }, [data]);

  const selectedSlot = useMemo(() => {
    if (!data?.starters) return null;
    return data.starters.find((s) => s.slot_id === selectedSlotId) || data.starters[0] || null;
  }, [data, selectedSlotId]);

  const hasOverrides = Object.keys(lockedSlots).length > 0 || excludedPks.length > 0;
  const mentalityAccent = data?.mentality_meta?.accent || '#FF9500';
  const ratings = data?.team_ratings || {};

  if (!cmsUser) {
    return (
      <div
        style={{
          background: '#1C1C1E',
          border: '1px solid rgba(255, 255, 255, 0.1)',
          borderRadius: '14px',
          padding: '28px',
          textAlign: 'center',
          color: '#EBEBF5',
        }}
      >
        <div style={{ fontSize: '28px', marginBottom: '8px' }}>🔒</div>
        <h3 style={{ margin: '0 0 6px', fontSize: '18px' }}>Admin Access Required</h3>
        <p style={{ margin: 0, color: '#8E8E93', fontSize: '13px' }}>
          Sign in with your CMS Manager account to build Ultimate Teams from Practice analytics.
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', color: '#FFFFFF' }}>
      {/* Header Banner */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(255, 149, 0, 0.14) 0%, rgba(18, 18, 22, 0.96) 55%, rgba(48, 209, 88, 0.12) 100%)',
          border: '1px solid rgba(255, 149, 0, 0.3)',
          borderRadius: '16px',
          padding: '18px 20px',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span
              style={{
                background: '#FF9500',
                color: '#16201B',
                fontWeight: 900,
                fontSize: '10.5px',
                padding: '3px 8px',
                borderRadius: '999px',
                letterSpacing: '0.06em',
                textTransform: 'uppercase',
              }}
            >
              Admin Tactical Engine
            </span>
            <span style={{ fontSize: '12px', color: '#AEAEB2', fontWeight: 600 }}>
              Powered by Practices Lab &amp; Player Dashboard Preferences
            </span>
          </div>
          <h2 style={{ margin: '6px 0 4px', fontSize: '22px', fontWeight: 900, letterSpacing: '-0.02em' }}>
            ⚡ Ultimate Team Auto-Builder
          </h2>
          <p style={{ margin: 0, fontSize: '13px', color: '#AEAEB2' }}>
            Automatically selects the optimal starting lineup and positional substitutes bench for each age category, formation, and tactical mentality.
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          {hasOverrides && (
            <button
              type="button"
              onClick={handleResetOverrides}
              style={{
                background: 'rgba(255, 69, 58, 0.16)',
                color: '#FF6961',
                border: '1px solid rgba(255, 69, 58, 0.4)',
                borderRadius: '10px',
                padding: '8px 12px',
                fontSize: '12px',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              ↺ Reset Locks &amp; Exclusions ({Object.keys(lockedSlots).length + excludedPks.length})
            </button>
          )}
          {onOpenPractices && (
            <button
              type="button"
              onClick={onOpenPractices}
              style={{
                background: 'rgba(255, 255, 255, 0.08)',
                color: '#FFFFFF',
                border: '1px solid rgba(255, 255, 255, 0.18)',
                borderRadius: '10px',
                padding: '8px 14px',
                fontSize: '12.5px',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              🏃 Log Practice Stats
            </button>
          )}
          <button
            type="button"
            onClick={loadUltimateTeam}
            disabled={loading}
            style={{
              background: '#FF9500',
              color: '#16201B',
              border: 'none',
              borderRadius: '10px',
              padding: '8px 14px',
              fontSize: '12.5px',
              fontWeight: 900,
              cursor: loading ? 'wait' : 'pointer',
            }}
          >
            {loading ? 'Optimizing…' : '⟳ Recalculate XI'}
          </button>
        </div>
      </div>

      {/* Age Group Tabs */}
      <div
        style={{
          display: 'flex',
          gap: '8px',
          flexWrap: 'wrap',
          background: '#161618',
          border: '1px solid rgba(255, 255, 255, 0.08)',
          borderRadius: '14px',
          padding: '10px',
        }}
      >
        {AGE_GROUP_TABS.map((tab) => {
          const active = ageGroup === tab.key;
          const totalCount = data?.age_group_counts?.[tab.key] ?? 0;
          const assessedCount = data?.age_group_assessed_counts?.[tab.key] ?? 0;
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => handleSelectAgeGroup(tab.key)}
              style={{
                flex: '1 1 120px',
                padding: '9px 12px',
                borderRadius: '10px',
                border: active ? `1.5px solid ${tab.color}` : '1px solid rgba(255, 255, 255, 0.08)',
                background: active ? `${tab.color}22` : '#1F1F23',
                color: active ? '#FFFFFF' : '#AEAEB2',
                cursor: 'pointer',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'flex-start',
                gap: '2px',
                transition: 'all 0.15s ease',
              }}
            >
              <span style={{ fontWeight: 800, fontSize: '13px', color: active ? tab.color : '#FFFFFF' }}>
                {tab.label}
              </span>
              <span style={{ fontSize: '11px', color: '#8E8E93' }}>
                {totalCount} players · {assessedCount} rated
              </span>
            </button>
          );
        })}
      </div>

      {/* Tactical Mentality + Formation Controls */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
          gap: '14px',
        }}
      >
        {/* Mentality Selector */}
        <div
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '14px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '11.5px', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.07em', color: '#AEAEB2' }}>
              Tactical Mentality (Swaps Players by Profile)
            </span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: '8px' }}>
            {(data?.mentality_comparison || [
              { key: 'balanced', short_label: 'Balanced', accent: '#FF9500' },
              { key: 'attacking', short_label: 'Attacking', accent: '#FF453A' },
              { key: 'defensive', short_label: 'Defensive', accent: '#0A84FF' },
              { key: 'high_press', short_label: 'High Press', accent: '#30D158' },
              { key: 'possession', short_label: 'Possession', accent: '#BF5AF2' },
            ]).map((m) => {
              const isActive = mentality === m.key;
              return (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => setMentality(m.key)}
                  style={{
                    padding: '10px',
                    borderRadius: '10px',
                    border: isActive ? `1.5px solid ${m.accent}` : '1px solid rgba(255, 255, 255, 0.08)',
                    background: isActive ? `${m.accent}24` : '#1F1F23',
                    color: '#FFFFFF',
                    cursor: 'pointer',
                    textAlign: 'left',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '3px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '13px', fontWeight: 800 }}>
                      {MENTALITY_ICONS[m.key] || '⚽'} {m.short_label}
                    </span>
                    {m.overall != null && (
                      <span style={{ fontSize: '11px', fontWeight: 900, color: m.accent }}>
                        {m.overall}
                      </span>
                    )}
                  </div>
                  <span style={{ fontSize: '10.5px', color: '#8E8E93' }}>
                    {isActive
                      ? 'Active tactic'
                      : m.player_changes_vs_current > 0
                      ? `${m.player_changes_vs_current} starter${m.player_changes_vs_current !== 1 ? 's' : ''} change`
                      : 'Same XI'}
                  </span>
                </button>
              );
            })}
          </div>
          {data?.mentality_meta?.description && (
            <div style={{ fontSize: '12px', color: '#AEAEB2', background: 'rgba(255,255,255,0.03)', padding: '8px 10px', borderRadius: '8px' }}>
              <strong style={{ color: mentalityAccent }}>{data.mentality_meta.label}:</strong> {data.mentality_meta.description}
            </div>
          )}
        </div>

        {/* Formation & Filter Controls */}
        <div
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '14px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
            <span style={{ fontSize: '11.5px', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.07em', color: '#AEAEB2' }}>
              Formation &amp; Format
            </span>
            <div style={{ display: 'flex', gap: '4px', background: '#111113', padding: '3px', borderRadius: '8px' }}>
              {FORMAT_GROUPS.map((fg) => (
                <button
                  key={fg.key}
                  type="button"
                  onClick={() => handleSelectFormat(fg.key)}
                  style={{
                    padding: '4px 9px',
                    borderRadius: '6px',
                    border: 'none',
                    background: formatTab === fg.key ? '#FF9500' : 'transparent',
                    color: formatTab === fg.key ? '#16201B' : '#AEAEB2',
                    fontWeight: 800,
                    fontSize: '11px',
                    cursor: 'pointer',
                  }}
                >
                  {fg.label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
            {formationsInFormat.map((f) => {
              const isActive = formation === f.key;
              const isRec = data?.recommended_formation === f.key;
              const comp = formationScoreMap[f.key];
              return (
                <button
                  key={f.key}
                  type="button"
                  onClick={() => handleSelectFormation(f.key)}
                  style={{
                    flex: '1 1 100px',
                    padding: '9px 10px',
                    borderRadius: '10px',
                    border: isActive ? '1.5px solid #FF9500' : '1px solid rgba(255, 255, 255, 0.1)',
                    background: isActive ? 'rgba(255, 149, 0, 0.2)' : '#1F1F23',
                    color: '#FFFFFF',
                    cursor: 'pointer',
                    textAlign: 'left',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '2px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px' }}>
                    <span style={{ fontWeight: 900, fontSize: '13.5px' }}>{f.key}</span>
                    {comp && (
                      <span style={{ fontSize: '11px', fontWeight: 800, color: getRatingColor(comp.overall) }}>
                        {comp.overall}
                      </span>
                    )}
                  </div>
                  {isRec ? (
                    <span style={{ fontSize: '10px', color: '#30D158', fontWeight: 800 }}>★ Best Fit</span>
                  ) : (
                    <span style={{ fontSize: '10px', color: '#8E8E93' }}>{f.format}</span>
                  )}
                </button>
              );
            })}
          </div>

          {/* Secondary Filters Row */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center', paddingTop: '4px', borderTop: '1px solid rgba(255,255,255,0.06)' }}>
            <select
              value={ratingBasis}
              onChange={(e) => setRatingBasis(e.target.value)}
              style={{
                background: '#1F1F23',
                color: '#FFFFFF',
                border: '1px solid rgba(255,255,255,0.12)',
                borderRadius: '8px',
                padding: '6px 10px',
                fontSize: '12px',
                fontWeight: 700,
              }}
            >
              <option value="latest">Stats: Latest Session</option>
              <option value="form_weighted">Stats: Form Weighted (65/35)</option>
              <option value="average">Stats: All-Time Average</option>
            </select>

            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              style={{
                background: '#1F1F23',
                color: '#FFFFFF',
                border: '1px solid rgba(255,255,255,0.12)',
                borderRadius: '8px',
                padding: '6px 10px',
                fontSize: '12px',
                fontWeight: 700,
              }}
            >
              <option value="all">All Competitions</option>
              {categoryList.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.label}
                </option>
              ))}
            </select>

            <label
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                fontSize: '12px',
                color: '#EBEBF5',
                fontWeight: 700,
                cursor: 'pointer',
                marginLeft: 'auto',
              }}
            >
              <input
                type="checkbox"
                checked={!includeUnassessed}
                onChange={(e) => setIncludeUnassessed(!e.target.checked)}
              />
              Practice-Rated Only
            </label>
          </div>
        </div>
      </div>

      {error && (
        <div
          style={{
            background: 'rgba(255, 69, 58, 0.15)',
            border: '1px solid rgba(255, 69, 58, 0.4)',
            color: '#FF6961',
            padding: '10px 14px',
            borderRadius: '10px',
            fontSize: '13px',
            fontWeight: 700,
          }}
        >
          ⚠️ {error}
        </div>
      )}

      {/* Team Ratings Summary Strip */}
      {data && (
        <div
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '14px 16px',
            display: 'flex',
            alignItems: 'center',
            gap: '16px',
            flexWrap: 'wrap',
          }}
        >
          {/* OVR Badge */}
          <div
            style={{
              minWidth: '88px',
              padding: '10px 14px',
              borderRadius: '12px',
              background: `linear-gradient(135deg, ${mentalityAccent}33, rgba(28,28,30,0.9))`,
              border: `1.5px solid ${mentalityAccent}`,
              textAlign: 'center',
            }}
          >
            <div style={{ fontSize: '28px', fontWeight: 900, lineHeight: 1, color: '#FFFFFF' }}>
              {ratings.overall ?? 0}
            </div>
            <div style={{ fontSize: '10px', fontWeight: 800, color: mentalityAccent, letterSpacing: '0.08em', marginTop: '3px' }}>
              TEAM OVR
            </div>
          </div>

          {/* Core Line & Attribute Meters */}
          <div style={{ flex: 1, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(105px, 1fr))', gap: '10px' }}>
            {[
              { label: 'Attack', val: ratings.attack, color: '#FF453A' },
              { label: 'Midfield', val: ratings.midfield, color: '#FF9500' },
              { label: 'Defense', val: ratings.defense, color: '#0A84FF' },
              { label: 'Pace', val: ratings.pace, color: '#FFD60A' },
              { label: 'Stamina', val: ratings.stamina, color: '#30D158' },
              { label: 'Passing', val: ratings.passing, color: '#BF5AF2' },
              { label: 'Chemistry', val: ratings.chemistry, color: '#5AC8FA' },
            ].map((stat) => (
              <div key={stat.label} style={{ background: '#1F1F23', padding: '8px 10px', borderRadius: '10px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', marginBottom: '4px' }}>
                  <span style={{ color: '#AEAEB2', fontWeight: 700 }}>{stat.label}</span>
                  <span style={{ color: stat.color, fontWeight: 900 }}>{stat.val ?? 0}</span>
                </div>
                <div style={{ height: '5px', background: 'rgba(255,255,255,0.08)', borderRadius: '999px', overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${Math.min(100, Math.max(0, Number(stat.val) || 0))}%`,
                      height: '100%',
                      background: stat.color,
                      borderRadius: '999px',
                      transition: 'width 0.3s ease',
                    }}
                  />
                </div>
              </div>
            ))}
          </div>

          <div style={{ fontSize: '11.5px', color: '#AEAEB2', display: 'flex', flexDirection: 'column', gap: '3px', minWidth: '140px' }}>
            <span>
              XI Filled: <strong style={{ color: '#FFFFFF' }}>{ratings.filled_slots}/{ratings.total_slots}</strong>
            </span>
            <span>
              Practice Rated: <strong style={{ color: '#30D158' }}>{ratings.assessed_starters}/{ratings.filled_slots}</strong>
            </span>
            <span>
              Dashboard / Nat Fit: <strong style={{ color: '#5AC8FA' }}>{ratings.natural_fits}/{ratings.filled_slots}</strong>
            </span>
            <span>
              Subs Bench: <strong style={{ color: '#FF9500' }}>{ratings.bench_count ?? 0}</strong>
            </span>
          </div>
        </div>
      )}

      {/* Main Split: Tactical Pitch + Selected Slot Inspector */}
      {data && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
            gap: '16px',
            alignItems: 'start',
          }}
        >
          {/* Football Pitch Visualization */}
          <div
            style={{
              background: '#161618',
              border: '1px solid rgba(255, 255, 255, 0.08)',
              borderRadius: '16px',
              padding: '14px',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px', flexWrap: 'wrap', gap: '6px' }}>
              <div>
                <span style={{ fontWeight: 900, fontSize: '14.5px', color: '#FFFFFF' }}>
                  {data.formation_meta?.name}
                </span>
                <span style={{ marginLeft: '8px', fontSize: '11.5px', color: mentalityAccent, fontWeight: 800 }}>
                  • {data.mentality_meta?.label}
                </span>
              </div>
              <span style={{ fontSize: '11px', color: '#8E8E93' }}>
                Click any player to inspect, lock, or swap
              </span>
            </div>

            {/* Pitch Canvas */}
            <div
              style={{
                position: 'relative',
                width: '100%',
                minHeight: '560px',
                borderRadius: '14px',
                overflow: 'hidden',
                border: '2px solid rgba(255, 255, 255, 0.22)',
                background:
                  'repeating-linear-gradient(180deg, #164A2C 0px, #164A2C 46px, #1A5634 46px, #1A5634 92px)',
                boxShadow: 'inset 0 0 40px rgba(0, 0, 0, 0.45)',
              }}
            >
              {/* Pitch Lines SVG */}
              <svg
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
              >
                {/* Outer border */}
                <rect x="2" y="2" width="96" height="96" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                {/* Halfway line */}
                <line x1="2" y1="50" x2="98" y2="50" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                {/* Center circle */}
                <circle cx="50" cy="50" r="10" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                <circle cx="50" cy="50" r="0.7" fill="rgba(255,255,255,0.45)" />
                {/* Top penalty box (Attack) */}
                <rect x="24" y="2" width="52" height="15" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                <rect x="36" y="2" width="28" height="6" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                {/* Bottom penalty box (GK) */}
                <rect x="24" y="83" width="52" height="15" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
                <rect x="36" y="92" width="28" height="6" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.4" />
              </svg>

              {/* Positioned Starter Tokens */}
              {(data.starters || []).map((slot) => {
                const isSelected = selectedSlot?.slot_id === slot.slot_id;
                const p = slot.player;
                const ratingColor = getRatingColor(slot.slot_rating);
                const fitMeta = FIT_BADGE_MAP[slot.fit_type] || FIT_BADGE_MAP.unassigned;

                return (
                  <button
                    key={slot.slot_id}
                    type="button"
                    onClick={() => setSelectedSlotId(slot.slot_id)}
                    style={{
                      position: 'absolute',
                      left: `${slot.x}%`,
                      top: `${slot.y}%`,
                      transform: 'translate(-50%, -50%)',
                      background: isSelected
                        ? 'rgba(28, 28, 32, 0.98)'
                        : 'rgba(18, 20, 24, 0.9)',
                      border: isSelected
                        ? `2px solid ${mentalityAccent}`
                        : slot.is_locked
                        ? '1.5px solid #FFD60A'
                        : '1px solid rgba(255, 255, 255, 0.22)',
                      borderRadius: '11px',
                      padding: '5px 7px',
                      minWidth: '88px',
                      maxWidth: '116px',
                      color: '#FFFFFF',
                      cursor: 'pointer',
                      boxShadow: isSelected
                        ? `0 0 0 4px ${mentalityAccent}44, 0 8px 20px rgba(0,0,0,0.6)`
                        : '0 4px 12px rgba(0, 0, 0, 0.45)',
                      zIndex: isSelected ? 20 : 10,
                      textAlign: 'center',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    {/* Top Row: Slot Role + Rating */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '4px', marginBottom: '2px' }}>
                      <span
                        style={{
                          fontSize: '9.5px',
                          fontWeight: 900,
                          color: '#16201B',
                          background: slot.line === 'GK' ? '#FFD60A' : slot.line === 'DEF' ? '#5AC8FA' : slot.line === 'MID' ? '#30D158' : '#FF9500',
                          padding: '1px 5px',
                          borderRadius: '4px',
                        }}
                      >
                        {slot.slot_label}
                      </span>
                      <span style={{ fontSize: '11px', fontWeight: 900, color: p ? ratingColor : '#8E8E93' }}>
                        {p ? Math.round(slot.slot_rating) : '--'}
                      </span>
                    </div>

                    {/* Player Name */}
                    <div
                      style={{
                        fontSize: '11px',
                        fontWeight: 800,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        color: p ? '#FFFFFF' : '#8E8E93',
                      }}
                    >
                      {slot.is_locked ? '🔒 ' : ''}
                      {p ? getShortName(p.name) : 'Unfilled'}
                    </div>

                    {/* Fit & Foot Mini Row */}
                    {p && (
                      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '4px', marginTop: '2px' }}>
                        <span
                          style={{
                            fontSize: '8.5px',
                            fontWeight: 800,
                            padding: '1px 4px',
                            borderRadius: '4px',
                            background: fitMeta.bg,
                            color: fitMeta.color,
                          }}
                        >
                          {fitMeta.short}
                        </span>
                        <span style={{ fontSize: '8.5px', color: '#AEAEB2', fontWeight: 700 }}>
                          {formatFoot(p.active_foot)}
                        </span>
                        {!slot.is_assessed && (
                          <span title="No practice sessions recorded yet (baseline estimate)" style={{ fontSize: '8.5px', color: '#FFD60A' }}>
                            •Est
                          </span>
                        )}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right Panel: Selected Slot Inspector & Alternatives */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {selectedSlot && (
              <div
                style={{
                  background: '#161618',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  borderRadius: '16px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '12px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '10px' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                      <span
                        style={{
                          background: mentalityAccent,
                          color: '#16201B',
                          fontWeight: 900,
                          fontSize: '11px',
                          padding: '2px 8px',
                          borderRadius: '6px',
                        }}
                      >
                        {selectedSlot.slot_id} ({selectedSlot.role})
                      </span>
                      {selectedSlot.player && (
                        <span
                          style={{
                            fontSize: '11px',
                            fontWeight: 800,
                            padding: '2px 8px',
                            borderRadius: '6px',
                            background: (FIT_BADGE_MAP[selectedSlot.fit_type] || FIT_BADGE_MAP.unassigned).bg,
                            color: (FIT_BADGE_MAP[selectedSlot.fit_type] || FIT_BADGE_MAP.unassigned).color,
                          }}
                        >
                          {(FIT_BADGE_MAP[selectedSlot.fit_type] || FIT_BADGE_MAP.unassigned).label}
                        </span>
                      )}
                    </div>
                    <h3 style={{ margin: '6px 0 2px', fontSize: '18px', fontWeight: 900 }}>
                      {selectedSlot.player ? selectedSlot.player.name : 'Empty Slot'}
                    </h3>
                    {selectedSlot.player && (
                      <div style={{ fontSize: '12px', color: '#AEAEB2' }}>
                        {selectedSlot.player.team_name} · {selectedSlot.player.age_group_label}
                        {selectedSlot.player.jersey_number ? ` · #${selectedSlot.player.jersey_number}` : ''} · 👟{' '}
                        {String(selectedSlot.player.active_foot || 'right').toUpperCase()} foot
                      </div>
                    )}
                  </div>

                  {selectedSlot.player && (
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontSize: '26px', fontWeight: 900, lineHeight: 1, color: getRatingColor(selectedSlot.slot_rating) }}>
                        {selectedSlot.slot_rating}
                      </div>
                      <div style={{ fontSize: '10px', color: '#8E8E93', fontWeight: 800 }}>SLOT RATING</div>
                    </div>
                  )}
                </div>

                {/* Dashboard Preferences Pill Row */}
                {selectedSlot.player && (
                  <div
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      gap: '6px',
                      alignItems: 'center',
                      background: '#1F1F23',
                      padding: '8px 10px',
                      borderRadius: '10px',
                      fontSize: '11.5px',
                    }}
                  >
                    <span style={{ color: '#8E8E93', fontWeight: 700 }}>Dashboard Prefs:</span>
                    {selectedSlot.player.preferred_positions?.length > 0 ? (
                      selectedSlot.player.preferred_positions.map((pos) => (
                        <span
                          key={pos}
                          style={{
                            background: 'rgba(48, 209, 88, 0.18)',
                            color: '#30D158',
                            border: '1px solid rgba(48, 209, 88, 0.35)',
                            padding: '1px 7px',
                            borderRadius: '999px',
                            fontWeight: 800,
                            fontSize: '11px',
                          }}
                        >
                          {pos}
                        </span>
                      ))
                    ) : (
                      <span style={{ color: '#AEAEB2' }}>
                        Primary: <strong>{selectedSlot.player.position || 'Unassigned'}</strong>
                      </span>
                    )}
                  </div>
                )}

                {/* Practice Metrics Breakdown */}
                {selectedSlot.player && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '11px', fontWeight: 800, color: '#AEAEB2', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                        Practice Stats Profile ({selectedSlot.player.sessions_count} session{selectedSlot.player.sessions_count !== 1 ? 's' : ''})
                      </span>
                      {!selectedSlot.is_assessed && (
                        <span style={{ fontSize: '10.5px', color: '#FFD60A', fontWeight: 700 }}>
                          Baseline estimate
                        </span>
                      )}
                    </div>
                    {[
                      { k: 'top_speed', label: 'Top Speed' },
                      { k: 'endurance', label: 'Endurance' },
                      { k: 'passing_rate', label: 'Passing Rate' },
                      { k: 'positioning', label: 'Positioning' },
                      { k: 'defensive_ability', label: 'Defensive Ability' },
                      { k: 'tracking', label: 'Tracking' },
                      { k: 'tackling', label: 'Tackling' },
                      { k: 'coachability', label: 'Coachability' },
                    ].map((m) => {
                      const val = selectedSlot.normalized_metrics?.[m.k] ?? 0;
                      const isTopFactor = (selectedSlot.top_factors || []).some((tf) => tf.metric === m.k);
                      return (
                        <div key={m.k} style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px' }}>
                          <span style={{ width: '116px', color: isTopFactor ? '#FFFFFF' : '#AEAEB2', fontWeight: isTopFactor ? 800 : 600 }}>
                            {isTopFactor ? '★ ' : ''}
                            {m.label}
                          </span>
                          <div style={{ flex: 1, height: '6px', background: 'rgba(255,255,255,0.08)', borderRadius: '999px', overflow: 'hidden' }}>
                            <div
                              style={{
                                width: `${Math.min(100, Math.max(0, val))}%`,
                                height: '100%',
                                background: getRatingColor(val),
                                borderRadius: '999px',
                              }}
                            />
                          </div>
                          <span style={{ width: '34px', textAlign: 'right', fontWeight: 800, color: getRatingColor(val) }}>
                            {Math.round(val)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Lock / Exclude Actions */}
                {selectedSlot.player && (
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    {selectedSlot.is_locked ? (
                      <button
                        type="button"
                        onClick={() => handleUnlockSlot(selectedSlot.slot_id)}
                        style={{
                          flex: 1,
                          padding: '8px 10px',
                          borderRadius: '9px',
                          border: '1px solid rgba(255, 214, 10, 0.45)',
                          background: 'rgba(255, 214, 10, 0.16)',
                          color: '#FFD60A',
                          fontWeight: 800,
                          fontSize: '12px',
                          cursor: 'pointer',
                        }}
                      >
                        🔓 Unpin from {selectedSlot.slot_id}
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleLockPlayerToSlot(selectedSlot.slot_id, selectedSlot.player.player_pk)}
                        style={{
                          flex: 1,
                          padding: '8px 10px',
                          borderRadius: '9px',
                          border: '1px solid rgba(255, 255, 255, 0.16)',
                          background: '#26262A',
                          color: '#FFFFFF',
                          fontWeight: 800,
                          fontSize: '12px',
                          cursor: 'pointer',
                        }}
                      >
                        🔒 Pin to {selectedSlot.slot_id}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleExcludePlayer(selectedSlot.player.player_pk)}
                      style={{
                        flex: 1,
                        padding: '8px 10px',
                        borderRadius: '9px',
                        border: '1px solid rgba(255, 69, 58, 0.35)',
                        background: 'rgba(255, 69, 58, 0.12)',
                        color: '#FF6961',
                        fontWeight: 800,
                        fontSize: '12px',
                        cursor: 'pointer',
                      }}
                    >
                      ✕ Exclude (Absent/Injured)
                    </button>
                  </div>
                )}

                {/* Top Alternatives for This Slot */}
                {selectedSlot.alternatives?.length > 0 && (
                  <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px' }}>
                    <div style={{ fontSize: '11px', fontWeight: 800, color: '#AEAEB2', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: '8px' }}>
                      Best Alternatives for {selectedSlot.slot_id}
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                      {selectedSlot.alternatives.map((alt) => (
                        <div
                          key={alt.player_pk}
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: '8px',
                            background: '#1F1F23',
                            padding: '8px 10px',
                            borderRadius: '9px',
                          }}
                        >
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontSize: '12.5px', fontWeight: 800, color: '#FFFFFF', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                              {alt.name}
                              {alt.is_starting_elsewhere && (
                                <span style={{ marginLeft: '6px', fontSize: '10px', color: '#FF9500' }}>(In XI)</span>
                              )}
                            </div>
                            <div style={{ fontSize: '11px', color: '#8E8E93' }}>
                              {alt.preferred_positions?.length ? `Prefs: ${alt.preferred_positions.join(', ')}` : (alt.position || 'Unassigned')} · {alt.team_name}
                            </div>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
                            <span style={{ fontWeight: 900, fontSize: '13px', color: getRatingColor(alt.slot_rating) }}>
                              {alt.slot_rating}
                            </span>
                            <button
                              type="button"
                              onClick={() => handleLockPlayerToSlot(selectedSlot.slot_id, alt.player_pk)}
                              style={{
                                background: 'rgba(255, 149, 0, 0.18)',
                                color: '#FF9500',
                                border: '1px solid rgba(255, 149, 0, 0.4)',
                                borderRadius: '7px',
                                padding: '4px 9px',
                                fontSize: '11px',
                                fontWeight: 800,
                                cursor: 'pointer',
                              }}
                            >
                              Swap In
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Tactical Insights */}
            {data.insights?.length > 0 && (
              <div
                style={{
                  background: '#161618',
                  border: '1px solid rgba(255, 255, 255, 0.08)',
                  borderRadius: '14px',
                  padding: '14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '8px',
                }}
              >
                <span style={{ fontSize: '11px', fontWeight: 800, color: '#AEAEB2', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Coaching Insights
                </span>
                {data.insights.map((ins, idx) => {
                  const color =
                    ins.type === 'warning' ? '#FF6961' : ins.type === 'strength' ? '#30D158' : ins.type === 'tip' ? '#5AC8FA' : '#FFD60A';
                  return (
                    <div
                      key={idx}
                      style={{
                        background: '#1F1F23',
                        borderLeft: `3px solid ${color}`,
                        borderRadius: '8px',
                        padding: '8px 10px',
                      }}
                    >
                      <div style={{ fontSize: '12.5px', fontWeight: 800, color }}>{ins.title}</div>
                      <div style={{ fontSize: '11.5px', color: '#AEAEB2', marginTop: '2px' }}>{ins.detail}</div>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Excluded Players Chips */}
            {data.excluded_players?.length > 0 && (
              <div
                style={{
                  background: '#161618',
                  border: '1px solid rgba(255, 69, 58, 0.25)',
                  borderRadius: '14px',
                  padding: '12px 14px',
                }}
              >
                <div style={{ fontSize: '11px', fontWeight: 800, color: '#FF6961', textTransform: 'uppercase', marginBottom: '8px' }}>
                  Excluded Players (Click to Restore)
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                  {data.excluded_players.map((ep) => (
                    <button
                      key={ep.player_pk}
                      type="button"
                      onClick={() => handleRestorePlayer(ep.player_pk)}
                      style={{
                        background: 'rgba(255, 69, 58, 0.14)',
                        color: '#FFFFFF',
                        border: '1px solid rgba(255, 69, 58, 0.35)',
                        borderRadius: '999px',
                        padding: '4px 10px',
                        fontSize: '11.5px',
                        fontWeight: 700,
                        cursor: 'pointer',
                      }}
                    >
                      + {ep.name} ({ep.position || '—'})
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Matchday Substitutes Bench */}
      {data && (
        <div
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '16px',
            padding: '16px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
            <div>
              <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 900 }}>
                🪑 Matchday Substitutes Bench ({data.bench?.length || 0})
              </h3>
              <p style={{ margin: '2px 0 0', fontSize: '12px', color: '#8E8E93' }}>
                Balanced positional cover across GK, Defense, Midfield, Attack &amp; Impact roles — click Sub In to bring a player directly into the XI.
              </p>
            </div>
          </div>

          {data.bench?.length > 0 ? (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: '10px' }}>
              {data.bench.map((sub) => {
                const catStyle = SUB_CATEGORY_COLORS[sub.sub_category] || SUB_CATEGORY_COLORS['Impact Sub'];
                return (
                  <div
                    key={sub.player_pk}
                    style={{
                      background: '#1F1F23',
                      border: '1px solid rgba(255, 255, 255, 0.08)',
                      borderRadius: '12px',
                      padding: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                      <span
                        style={{
                          fontSize: '10.5px',
                          fontWeight: 800,
                          padding: '2px 7px',
                          borderRadius: '999px',
                          background: catStyle.bg,
                          color: catStyle.color,
                          border: `1px solid ${catStyle.border}`,
                        }}
                      >
                        {sub.sub_category}
                      </span>
                      <span style={{ fontSize: '15px', fontWeight: 900, color: getRatingColor(sub.slot_rating) }}>
                        {sub.slot_rating}
                      </span>
                    </div>

                    <div>
                      <div style={{ fontSize: '14px', fontWeight: 800, color: '#FFFFFF' }}>
                        {sub.name} {sub.jersey_number ? `#${sub.jersey_number}` : ''}
                      </div>
                      <div style={{ fontSize: '11.5px', color: '#8E8E93' }}>
                        {sub.team_name} · {sub.age_group_label} · 👟 {formatFoot(sub.active_foot)}
                      </div>
                    </div>

                    <div style={{ fontSize: '11px', color: '#AEAEB2', display: 'flex', flexWrap: 'wrap', gap: '4px', alignItems: 'center' }}>
                      <span>Covers:</span>
                      {(sub.can_cover_slots || [sub.best_slot_id]).map((sid) => (
                        <span
                          key={sid}
                          style={{
                            background: 'rgba(255,255,255,0.07)',
                            color: '#FFFFFF',
                            padding: '1px 6px',
                            borderRadius: '4px',
                            fontWeight: 700,
                            fontSize: '10.5px',
                          }}
                        >
                          {sid}
                        </span>
                      ))}
                      {sub.preferred_positions?.length > 0 && (
                        <span style={{ color: '#30D158', fontWeight: 700 }}>
                          (Pref: {sub.preferred_positions.join('/')})
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => handleLockPlayerToSlot(sub.best_slot_id, sub.player_pk)}
                      style={{
                        marginTop: 'auto',
                        width: '100%',
                        padding: '7px 10px',
                        borderRadius: '8px',
                        border: '1px solid rgba(255, 149, 0, 0.35)',
                        background: 'rgba(255, 149, 0, 0.14)',
                        color: '#FF9500',
                        fontWeight: 800,
                        fontSize: '11.5px',
                        cursor: 'pointer',
                      }}
                    >
                      ⇄ Sub In at {sub.best_slot_id}
                    </button>
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ fontSize: '13px', color: '#8E8E93', padding: '10px 0' }}>
              No additional bench players available in this age group filter.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
