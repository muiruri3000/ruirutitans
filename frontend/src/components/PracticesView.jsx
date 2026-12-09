import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { api } from '../api/client';

const AGE_GROUP_TABS = [
  { key: 'all', label: 'All Players' },
  { key: 'u13', label: 'U13 (<14)' },
  { key: 'u15', label: 'U15 (<17)' },
  { key: 'u21', label: 'U21 (<23)' },
  { key: 'wazae', label: 'Wazae (23+)' },
  { key: 'unassigned', label: 'Age Unset' },
];

const AGE_GROUP_COLORS = {
  u13: '#5AC8FA',
  u15: '#30D158',
  u21: '#FF9500',
  wazae: '#BF5AF2',
  unassigned: '#8E8E93',
};

function getTodayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function previewScore({ sprintDistanceM, sprintTimeS, endurance, passesAttempted, passesCompleted, positioning, defensiveAbility, tracking, tackling, coachability }) {
  const dist = Math.max(0, Number(sprintDistanceM) || 0);
  const timeS = Math.max(0, Number(sprintTimeS) || 0);
  const computedSpeed = dist > 0 && timeS > 0 ? Math.round(((dist / timeS) * 3.6) * 100) / 100 : 0;
  const speedNorm = Math.min(Math.max(computedSpeed, 0) / 35.0, 1.0) * 100;
  const att = Math.max(0, parseInt(passesAttempted, 10) || 0);
  const comp = Math.min(att, Math.max(0, parseInt(passesCompleted, 10) || 0));
  const passPct = att > 0 ? (comp / att) * 100 : 0;
  const parts = [
    speedNorm,
    Math.min(10, Math.max(0, Number(endurance) || 0)) * 10,
    passPct,
    Math.min(10, Math.max(0, Number(positioning) || 0)) * 10,
    Math.min(10, Math.max(0, Number(defensiveAbility) || 0)) * 10,
    Math.min(10, Math.max(0, Number(tracking) || 0)) * 10,
    Math.min(10, Math.max(0, Number(tackling) || 0)) * 10,
    Math.min(10, Math.max(0, Number(coachability) || 0)) * 10,
  ];
  return {
    topSpeed: computedSpeed,
    passingRate: Math.round(passPct * 10) / 10,
    overall: Math.round((parts.reduce((a, b) => a + b, 0) / parts.length) * 10) / 10,
  };
}

export default function PracticesView({
  categories = {},
  cmsUser = null,
  onOpenUltimateTeam = null,
}) {
  const categoryList = useMemo(() => Object.values(categories || {}), [categories]);
  const [ageGroup, setAgeGroup] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [players, setPlayers] = useState([]);
  const [ageGroupCounts, setAgeGroupCounts] = useState({});
  const [summary, setSummary] = useState(null);
  const [expandedPlayerPk, setExpandedPlayerPk] = useState(null);

  // Daily Measurement Form (supports 1 to 5 admin assessors averaged into one consolidated record)
  const makeDefaultAssessorRow = useCallback(
    (name = '', seed = null) => ({
      assessor: name || cmsUser?.username || 'Admin 1',
      sprintDistanceM: String(seed?.sprint_distance_m > 0 ? seed.sprint_distance_m : 30),
      sprintTimeS: String(seed?.sprint_time_s > 0 ? seed.sprint_time_s : 4.2),
      endurance: String(seed?.endurance ?? 7),
      passesAttempted: String(seed?.passes_attempted || 30),
      passesCompleted: String(seed?.passes_completed || 24),
      positioning: String(seed?.positioning ?? 7),
      defensiveAbility: String(seed?.defensive_ability ?? 7),
      tracking: String(seed?.tracking ?? 7),
      tackling: String(seed?.tackling ?? 7),
      coachability: String(seed?.coachability ?? 8),
      notes: '',
    }),
    [cmsUser]
  );

  const [showForm, setShowForm] = useState(false);
  const [selectedPlayerPk, setSelectedPlayerPk] = useState('');
  const [dobInput, setDobInput] = useState('');
  const [sessionDate, setSessionDate] = useState(getTodayIso());
  const [sessionTitle, setSessionTitle] = useState('');
  const [attendanceStatus, setAttendanceStatus] = useState('present');
  const [panelRows, setPanelRows] = useState(() => [makeDefaultAssessorRow()]);
  const [saving, setSaving] = useState(false);

  const loadPractices = useCallback(async () => {
    if (!cmsUser) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.practices.list({
        ageGroup,
        category: categoryFilter,
        q: search,
      });
      setPlayers(Array.isArray(res.players) ? res.players : []);
      setAgeGroupCounts(res.age_group_counts || {});
      setSummary(res.summary || null);
    } catch (err) {
      setError(err.message || 'Could not load practice measurements.');
    } finally {
      setLoading(false);
    }
  }, [cmsUser, ageGroup, categoryFilter, search]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadPractices();
    }, 150);
    return () => clearTimeout(timer);
  }, [loadPractices]);

  const selectedPlayerObj = useMemo(
    () => players.find((p) => String(p.player_pk) === String(selectedPlayerPk)) || null,
    [players, selectedPlayerPk]
  );

  const openFormForPlayer = (player = null, existingSession = null) => {
    setError('');
    setSuccessMsg('');
    const baseAdmin = cmsUser?.username || 'Admin 1';
    if (player) {
      setSelectedPlayerPk(String(player.player_pk));
      setDobInput(player.date_of_birth || '');
      const seed = existingSession || player.latest || null;
      if (existingSession) {
        const existingCount = existingSession.assessors_count || 1;
        const alreadyUsed = (existingSession.assessors || []).map((a) => String(a).toLowerCase());
        const suggestedName = alreadyUsed.includes(baseAdmin.toLowerCase())
          ? `Admin ${Math.min(5, existingCount + 1)}`
          : baseAdmin;
        setSessionDate(existingSession.session_date || getTodayIso());
        setSessionTitle(existingSession.session_title || '');
        setPanelRows([makeDefaultAssessorRow(suggestedName, seed)]);
      } else {
        setSessionDate(getTodayIso());
        setPanelRows([makeDefaultAssessorRow(baseAdmin, seed)]);
      }
    } else {
      if (!selectedPlayerPk && players.length > 0) {
        setSelectedPlayerPk(String(players[0].player_pk));
        setDobInput(players[0].date_of_birth || '');
      }
      setSessionDate(getTodayIso());
      setPanelRows([makeDefaultAssessorRow(baseAdmin, null)]);
    }
    setShowForm(true);
  };

  const updatePanelRow = (idx, field, value) => {
    setPanelRows((prev) => prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row)));
  };

  const addPanelAssessor = () => {
    setPanelRows((prev) => {
      if (prev.length >= 5) return prev;
      const last = prev[prev.length - 1];
      return [
        ...prev,
        {
          ...last,
          assessor: `Admin ${prev.length + 1}`,
          notes: '',
        },
      ];
    });
  };

  const removePanelAssessor = (idx) => {
    setPanelRows((prev) => (prev.length <= 1 ? prev : prev.filter((_, i) => i !== idx)));
  };

  const livePreview = useMemo(() => {
    const rowPreviews = panelRows.map((row) => previewScore(row));
    const n = rowPreviews.length || 1;
    return {
      count: n,
      topSpeed: Math.round((rowPreviews.reduce((a, b) => a + b.topSpeed, 0) / n) * 100) / 100,
      passingRate: Math.round((rowPreviews.reduce((a, b) => a + b.passingRate, 0) / n) * 10) / 10,
      overall: Math.round((rowPreviews.reduce((a, b) => a + b.overall, 0) / n) * 10) / 10,
      perRow: rowPreviews,
    };
  }, [panelRows]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!selectedPlayerPk) {
      setError('Please select a player.');
      return;
    }
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      const payload = {
        player_pk: Number(selectedPlayerPk),
        date_of_birth: dobInput || undefined,
        session_date: sessionDate,
        session_title: sessionTitle.trim(),
        attendance_status: attendanceStatus,
        panel_assessments: panelRows.map((row, idx) => ({
          assessor: (row.assessor || `Admin ${idx + 1}`).trim(),
          sprint_distance_m: Number(row.sprintDistanceM),
          sprint_time_s: Number(row.sprintTimeS),
          endurance: Number(row.endurance),
          passes_attempted: parseInt(row.passesAttempted, 10) || 0,
          passes_completed: parseInt(row.passesCompleted, 10) || 0,
          positioning: Number(row.positioning),
          defensive_ability: Number(row.defensiveAbility),
          tracking: Number(row.tracking),
          tackling: Number(row.tackling),
          coachability: Number(row.coachability),
          notes: (row.notes || '').trim(),
        })),
      };
      const res = await api.practices.create(payload);
      const updated = res.player_analytics;
      const m = res.measurement;
      const adminCount = m?.assessors_count || panelRows.length;
      setSuccessMsg(
        `Saved ${updated?.name || 'player'} consolidated score (${m?.overall_score ?? livePreview.overall}/100) averaged from ${adminCount}/5 admin${adminCount !== 1 ? 's' : ''}.`
      );
      setSessionTitle('');
      setShowForm(false);
      if (updated?.player_pk) {
        setExpandedPlayerPk(updated.player_pk);
      }
      await loadPractices();
    } catch (err) {
      setError(err.message || 'Failed to save practice measurement.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteMeasurement = async (measurementId, assessor = '') => {
    try {
      await api.practices.remove(measurementId, assessor);
      setSuccessMsg(assessor ? `Removed ${assessor}'s rating and recalculated player average.` : 'Practice entry deleted.');
      await loadPractices();
    } catch (err) {
      setError(err.message || 'Failed to delete entry.');
    }
  };

  if (!cmsUser) {
    return (
      <section style={{ maxWidth: '720px', margin: '40px auto', padding: '24px', textAlign: 'center', color: '#8E8E93' }}>
        <h2 style={{ color: '#FFFFFF' }}>Admin Access Required</h2>
        <p>The Practices performance tracker is restricted to club administrators and coaches.</p>
      </section>
    );
  }

  return (
    <section
      style={{
        maxWidth: '1200px',
        margin: '0 auto',
        padding: '16px',
        display: 'flex',
        flexDirection: 'column',
        gap: '16px',
      }}
    >
      {/* Header */}
      <div
        style={{
          background: '#161618',
          border: '1px solid rgba(255,255,255,0.1)',
          borderRadius: '14px',
          padding: '18px',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '12px',
        }}
      >
        <div>
          <h2 className="scoreboard" style={{ margin: 0, fontSize: '24px', color: '#FFFFFF' }}>
            🏃 PRACTICES &amp; PLAYER PERFORMANCE LAB
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '12.5px', color: '#8E8E93' }}>
            Admin-only daily training ratings by age group (U13, U15, U21, Wazae) with automatic progression &amp; coaching insights.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
          {onOpenUltimateTeam && (
            <button
              type="button"
              className="stat-btn"
              onClick={onOpenUltimateTeam}
              style={{
                background: 'rgba(255, 149, 0, 0.16)',
                color: '#FF9500',
                border: '1px solid rgba(255, 149, 0, 0.45)',
                fontWeight: 800,
                padding: '9px 14px',
                fontSize: '13px',
              }}
            >
              ⚡ Build Ultimate Team
            </button>
          )}
          <button
            type="button"
            className="stat-btn"
            onClick={() => (showForm ? setShowForm(false) : openFormForPlayer(null))}
            style={{
              background: showForm ? '#2C2C2E' : '#FF9500',
              color: showForm ? '#FFFFFF' : '#16201B',
              fontWeight: 800,
              padding: '9px 16px',
              fontSize: '13px',
            }}
          >
            {showForm ? '✕ Close Rating Form' : '+ Record Daily Rating'}
          </button>
        </div>
      </div>

      {/* Age-Group Categorization Tabs */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
        {AGE_GROUP_TABS.map((tab) => {
          const active = ageGroup === tab.key;
          const count = ageGroupCounts[tab.key] ?? 0;
          const accent = AGE_GROUP_COLORS[tab.key] || '#FF9500';
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setAgeGroup(tab.key)}
              style={{
                background: active ? accent : '#161618',
                color: active ? '#111111' : '#E5E5EA',
                border: `1px solid ${active ? accent : 'rgba(255,255,255,0.12)'}`,
                borderRadius: '999px',
                padding: '6px 14px',
                fontSize: '12.5px',
                fontWeight: 800,
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
              }}
            >
              <span>{tab.label}</span>
              <span
                style={{
                  background: active ? 'rgba(0,0,0,0.2)' : 'rgba(255,255,255,0.08)',
                  borderRadius: '999px',
                  padding: '1px 7px',
                  fontSize: '11px',
                }}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {/* KPI Summary Strip */}
      {summary && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px' }}>
          <div style={{ background: '#121212', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Players in View</div>
            <div style={{ fontSize: '20px', fontWeight: 800, color: '#FFFFFF', marginTop: '2px' }}>
              {summary.total_players}{' '}
              <span style={{ fontSize: '12px', color: '#30D158', fontWeight: 600 }}>({summary.assessed_players} rated)</span>
            </div>
          </div>
          <div style={{ background: '#121212', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Sessions Logged</div>
            <div style={{ fontSize: '20px', fontWeight: 800, color: '#5AC8FA', marginTop: '2px' }}>{summary.total_sessions}</div>
          </div>
          <div style={{ background: '#121212', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Avg Performance</div>
            <div style={{ fontSize: '20px', fontWeight: 800, color: '#FF9500', marginTop: '2px' }}>
              {summary.avg_overall_score != null ? `${summary.avg_overall_score}/100` : '—'}
            </div>
          </div>
          <div style={{ background: '#121212', border: '1px solid rgba(48,209,88,0.25)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Most Improved</div>
            <div style={{ fontSize: '14px', fontWeight: 800, color: '#30D158', marginTop: '4px' }}>
              {summary.most_improved_player
                ? `${summary.most_improved_player.name} (+${summary.most_improved_player.overall_delta})`
                : 'Needs 2+ sessions'}
            </div>
          </div>
        </div>
      )}

      {/* Search & Category Filter */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', alignItems: 'center' }}>
        <input
          type="text"
          className="form-input"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search player, team, position, or ID…"
          style={{ flex: '1 1 240px', padding: '8px 12px', fontSize: '13px' }}
        />
        <select
          className="form-input"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          style={{ minWidth: '180px', padding: '8px 10px', fontSize: '13px' }}
        >
          <option value="all">All Tournament Categories</option>
          {categoryList.map((c) => (
            <option key={c.key} value={c.key}>
              {c.label}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div style={{ background: 'rgba(239,68,68,0.15)', border: '1px solid #EF4444', color: '#FCA5A5', borderRadius: '10px', padding: '10px 14px', fontSize: '13px' }}>
          {error}
        </div>
      )}
      {successMsg && (
        <div style={{ background: 'rgba(48,209,88,0.15)', border: '1px solid #30D158', color: '#86EFAC', borderRadius: '10px', padding: '10px 14px', fontSize: '13px' }}>
          {successMsg}
        </div>
      )}

      {/* Daily Practice Measurement Form */}
      {showForm && (
        <form
          onSubmit={handleSave}
          style={{
            background: '#161618',
            border: '1px solid rgba(255,149,0,0.4)',
            borderRadius: '14px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '14px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
            <div>
              <div style={{ fontSize: '15px', fontWeight: 800, color: '#FF9500' }}>
                Log Daily Practice Performance (1–5 Admin Panel)
              </div>
              <div style={{ fontSize: '11.5px', color: '#8E8E93', marginTop: '2px' }}>
                Add up to 5 admins now or let other admins submit later for the same date — scores are automatically averaged into one record for this player.
              </div>
            </div>
            <div
              style={{
                background: 'rgba(48,209,88,0.15)',
                border: '1px solid #30D158',
                color: '#30D158',
                borderRadius: '8px',
                padding: '5px 12px',
                fontSize: '13px',
                fontWeight: 800,
              }}
            >
              {livePreview.count > 1 ? `Panel Avg (${livePreview.count}/5): ` : 'Live Score Preview: '}
              {livePreview.overall}/100 · Speed: {livePreview.topSpeed} km/h · Passing: {livePreview.passingRate}%
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Player *</label>
              <select
                className="form-input"
                required
                value={selectedPlayerPk}
                onChange={(e) => {
                  const pk = e.target.value;
                  setSelectedPlayerPk(pk);
                  const found = players.find((p) => String(p.player_pk) === pk);
                  setDobInput(found?.date_of_birth || '');
                }}
              >
                <option value="">Select player…</option>
                {players.map((p) => (
                  <option key={p.player_pk} value={p.player_pk}>
                    {p.name} ({p.team_name}) — {p.age != null ? `${p.age}y · ${p.age_group_label}` : 'Age Unset'}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Session Date *
              </label>
              <input type="date" className="form-input" required value={sessionDate} onChange={(e) => setSessionDate(e.target.value)} />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Player Date of Birth {selectedPlayerObj?.age != null ? `(Age ${selectedPlayerObj.age} · ${selectedPlayerObj.age_group_label})` : '(sets age group)'}
              </label>
              <input type="date" className="form-input" value={dobInput} onChange={(e) => setDobInput(e.target.value)} />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Session / Drill Focus</label>
              <input
                type="text"
                className="form-input"
                value={sessionTitle}
                onChange={(e) => setSessionTitle(e.target.value)}
                placeholder="e.g. Sprint & Passing Drill"
              />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Attendance</label>
              <select className="form-input" value={attendanceStatus} onChange={(e) => setAttendanceStatus(e.target.value)}>
                <option value="present">Present</option>
                <option value="late">Late</option>
                <option value="light_duty">Light Duty</option>
              </select>
            </div>
          </div>

          {/* 1 to 5 Admin Assessor Score Cards */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <span style={{ fontSize: '12px', fontWeight: 800, color: '#EBEBF5', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                Admin Assessors ({panelRows.length} / 5)
              </span>
              <button
                type="button"
                onClick={addPanelAssessor}
                disabled={panelRows.length >= 5}
                style={{
                  background: panelRows.length >= 5 ? '#2C2C2E' : 'rgba(90, 200, 250, 0.16)',
                  color: panelRows.length >= 5 ? '#8E8E93' : '#5AC8FA',
                  border: `1px solid ${panelRows.length >= 5 ? 'rgba(255,255,255,0.1)' : 'rgba(90, 200, 250, 0.45)'}`,
                  borderRadius: '8px',
                  padding: '6px 12px',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: panelRows.length >= 5 ? 'not-allowed' : 'pointer',
                }}
              >
                {panelRows.length >= 5 ? 'Max 5 Admins Reached' : '+ Add Another Admin Assessor'}
              </button>
            </div>

            {panelRows.map((row, idx) => {
              const rowPrev = livePreview.perRow?.[idx] || { topSpeed: 0, passingRate: 0, overall: 0 };
              return (
                <div
                  key={idx}
                  style={{
                    background: '#121214',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: '12px',
                    padding: '12px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '10px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: '1 1 220px' }}>
                      <span
                        style={{
                          background: '#FF9500',
                          color: '#16201B',
                          fontWeight: 900,
                          fontSize: '11px',
                          padding: '2px 8px',
                          borderRadius: '999px',
                        }}
                      >
                        Admin {idx + 1}
                      </span>
                      <input
                        type="text"
                        required
                        className="form-input"
                        value={row.assessor}
                        onChange={(e) => updatePanelRow(idx, 'assessor', e.target.value)}
                        placeholder={`Admin ${idx + 1} name / username`}
                        style={{ maxWidth: '240px', padding: '5px 10px', fontSize: '12.5px' }}
                      />
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <span style={{ fontSize: '12px', fontWeight: 800, color: '#30D158' }}>
                        Score: {rowPrev.overall}/100
                      </span>
                      {panelRows.length > 1 && (
                        <button
                          type="button"
                          onClick={() => removePanelAssessor(idx)}
                          style={{
                            background: 'rgba(255,69,58,0.15)',
                            color: '#FF6961',
                            border: '1px solid rgba(255,69,58,0.35)',
                            borderRadius: '6px',
                            padding: '3px 8px',
                            fontSize: '11px',
                            fontWeight: 800,
                            cursor: 'pointer',
                          }}
                        >
                          ✕ Remove
                        </button>
                      )}
                    </div>
                  </div>

                  {/* 7 Core Measurements */}
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))', gap: '10px' }}>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Sprint Distance (m) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="2000"
                        required
                        className="form-input"
                        value={row.sprintDistanceM}
                        onChange={(e) => updatePanelRow(idx, 'sprintDistanceM', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                        Sprint Time (s) → {rowPrev.topSpeed} km/h *
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        min="0.1"
                        max="600"
                        required
                        className="form-input"
                        value={row.sprintTimeS}
                        onChange={(e) => updatePanelRow(idx, 'sprintTimeS', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Endurance (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.endurance}
                        onChange={(e) => updatePanelRow(idx, 'endurance', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Passes Attempted *</label>
                      <input
                        type="number"
                        min="0"
                        required
                        className="form-input"
                        value={row.passesAttempted}
                        onChange={(e) => updatePanelRow(idx, 'passesAttempted', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                        Passes Completed ({rowPrev.passingRate}%) *
                      </label>
                      <input
                        type="number"
                        min="0"
                        max={row.passesAttempted || undefined}
                        required
                        className="form-input"
                        value={row.passesCompleted}
                        onChange={(e) => updatePanelRow(idx, 'passesCompleted', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Positioning (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.positioning}
                        onChange={(e) => updatePanelRow(idx, 'positioning', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Defensive Ability (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.defensiveAbility}
                        onChange={(e) => updatePanelRow(idx, 'defensiveAbility', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Tracking (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.tracking}
                        onChange={(e) => updatePanelRow(idx, 'tracking', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Tackling (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.tackling}
                        onChange={(e) => updatePanelRow(idx, 'tackling', e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Coachability (1–10) *</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1"
                        max="10"
                        required
                        className="form-input"
                        value={row.coachability}
                        onChange={(e) => updatePanelRow(idx, 'coachability', e.target.value)}
                      />
                    </div>
                  </div>

                  <div>
                    <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                      Notes from {row.assessor || `Admin ${idx + 1}`}
                    </label>
                    <input
                      type="text"
                      className="form-input"
                      value={row.notes}
                      onChange={(e) => updatePanelRow(idx, 'notes', e.target.value)}
                      placeholder="Specific feedback, tactical notes, or conditioning observations…"
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.15)', color: '#C7C7CC', borderRadius: '8px', padding: '8px 14px', cursor: 'pointer' }}
            >
              Cancel
            </button>
            <button type="submit" disabled={saving} className="stat-btn" style={{ background: '#30D158', color: '#16201B', fontWeight: 800, padding: '8px 18px' }}>
              {saving ? 'Saving…' : panelRows.length > 1 ? `Save Averaged Rating (${panelRows.length} Admins)` : 'Save Daily Rating'}
            </button>
          </div>
        </form>
      )}

      {/* Players Performance Cards */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: '32px', color: '#8E8E93' }}>Loading practice data…</div>
      ) : players.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '36px', background: '#161618', borderRadius: '14px', border: '1px dashed rgba(255,255,255,0.12)', color: '#8E8E93' }}>
          No players match this age group or search filter.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {players.map((p) => {
            const isExpanded = expandedPlayerPk === p.player_pk;
            const latest = p.latest;
            const groupColor = AGE_GROUP_COLORS[p.age_group] || '#8E8E93';
            const delta = p.overall_delta;

            return (
              <div
                key={p.player_pk}
                style={{
                  background: '#161618',
                  border: `1px solid ${isExpanded ? 'rgba(255,149,0,0.4)' : 'rgba(255,255,255,0.09)'}`,
                  borderRadius: '12px',
                  padding: '14px 16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '10px',
                }}
              >
                {/* Top Summary Row */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: '15.5px', fontWeight: 800, color: '#FFFFFF' }}>{p.name}</span>
                    {p.position && (
                      <span style={{ fontSize: '11px', fontWeight: 700, padding: '2px 7px', borderRadius: '6px', background: '#2C2C2E', color: '#E5E5EA' }}>
                        {p.position}
                      </span>
                    )}
                    <span
                      style={{
                        fontSize: '11px',
                        fontWeight: 800,
                        padding: '2px 8px',
                        borderRadius: '999px',
                        background: `${groupColor}22`,
                        border: `1px solid ${groupColor}`,
                        color: groupColor,
                      }}
                    >
                      {p.age != null ? `${p.age} yrs · ${p.age_group_label}` : p.age_group_label}
                    </span>
                    <span style={{ fontSize: '12px', color: '#8E8E93' }}>
                      {p.team_name} · {p.sessions_count} session{p.sessions_count === 1 ? '' : 's'}
                    </span>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                    {p.overall_score != null ? (
                      <>
                        <span
                          style={{
                            fontSize: '13.5px',
                            fontWeight: 800,
                            padding: '4px 10px',
                            borderRadius: '8px',
                            background: p.overall_score >= 75 ? 'rgba(48,209,88,0.18)' : p.overall_score >= 55 ? 'rgba(255,149,0,0.18)' : 'rgba(255,69,58,0.18)',
                            color: p.overall_score >= 75 ? '#30D158' : p.overall_score >= 55 ? '#FF9500' : '#FF453A',
                          }}
                        >
                          {p.overall_score}/100 · {p.performance_tier}
                        </span>
                        {delta != null && (
                          <span
                            style={{
                              fontSize: '12px',
                              fontWeight: 800,
                              color: delta > 0 ? '#30D158' : delta < 0 ? '#FF453A' : '#8E8E93',
                            }}
                          >
                            {delta > 0 ? `▲ +${delta}` : delta < 0 ? `▼ ${delta}` : '● 0.0'}
                          </span>
                        )}
                      </>
                    ) : (
                      <span style={{ fontSize: '12px', color: '#8E8E93', fontStyle: 'italic' }}>Not rated yet</span>
                    )}

                    <button
                      type="button"
                      onClick={() => openFormForPlayer(p)}
                      style={{
                        background: '#FF9500',
                        color: '#16201B',
                        border: 'none',
                        borderRadius: '7px',
                        padding: '5px 10px',
                        fontSize: '12px',
                        fontWeight: 800,
                        cursor: 'pointer',
                      }}
                    >
                      + Rate
                    </button>

                    {p.sessions_count > 0 && (
                      <button
                        type="button"
                        onClick={() => setExpandedPlayerPk(isExpanded ? null : p.player_pk)}
                        style={{
                          background: '#1C1C1E',
                          border: '1px solid rgba(255,255,255,0.15)',
                          color: '#FFFFFF',
                          borderRadius: '7px',
                          padding: '5px 10px',
                          fontSize: '12px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {isExpanded ? 'Hide Report ▴' : 'Progress Report ▾'}
                      </button>
                    )}
                  </div>
                </div>

                {/* Compact Latest Metrics Strip */}
                {latest && (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: '6px' }}>
                    {[
                      { k: 'top_speed', label: 'Speed', val: `${latest.top_speed} km/h` },
                      { k: 'endurance', label: 'Endurance', val: `${latest.endurance}/10` },
                      { k: 'passing_rate', label: 'Passing', val: `${latest.passing_rate}%` },
                      { k: 'positioning', label: 'Positioning', val: `${latest.positioning}/10` },
                      { k: 'defensive_ability', label: 'Defense', val: `${latest.defensive_ability}/10` },
                      { k: 'tracking', label: 'Tracking', val: `${latest.tracking}/10` },
                      { k: 'tackling', label: 'Tackling', val: `${latest.tackling ?? 5}/10` },
                      { k: 'coachability', label: 'Coachability', val: `${latest.coachability}/10` },
                    ].map((m) => {
                      const d = p.deltas_vs_previous?.[m.k];
                      return (
                        <div key={m.k} style={{ background: '#121212', borderRadius: '8px', padding: '6px 9px' }}>
                          <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>{m.label}</div>
                          <div style={{ fontSize: '13px', fontWeight: 700, color: '#FFFFFF', display: 'flex', justifyContent: 'space-between' }}>
                            <span>{m.val}</span>
                            {d != null && Math.abs(d) > 0.05 && (
                              <span style={{ fontSize: '11px', color: d > 0 ? '#30D158' : '#FF453A' }}>
                                {d > 0 ? `+${d}` : d}
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Expanded Progression & Coaching Insights */}
                {isExpanded && (
                  <div
                    style={{
                      borderTop: '1px solid rgba(255,255,255,0.08)',
                      paddingTop: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '12px',
                    }}
                  >
                    {/* Improvements & Declines */}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '10px' }}>
                      <div style={{ background: '#121212', borderRadius: '10px', padding: '12px', border: '1px solid rgba(48,209,88,0.2)' }}>
                        <div style={{ fontSize: '12px', fontWeight: 800, color: '#30D158', marginBottom: '6px' }}>
                          ▲ IMPROVEMENTS (VS PREVIOUS SESSION)
                        </div>
                        {p.improvements?.length ? (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                            {p.improvements.map((imp) => (
                              <span
                                key={imp.metric}
                                style={{
                                  fontSize: '11.5px',
                                  fontWeight: 700,
                                  padding: '3px 8px',
                                  borderRadius: '6px',
                                  background: 'rgba(48,209,88,0.16)',
                                  color: '#86EFAC',
                                }}
                              >
                                {imp.display}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <div style={{ fontSize: '12px', color: '#8E8E93' }}>
                            {p.sessions_count < 2 ? 'Record a second daily session to track improvements.' : 'No metric gains since last session.'}
                          </div>
                        )}
                      </div>

                      <div style={{ background: '#121212', borderRadius: '10px', padding: '12px', border: '1px solid rgba(255,149,0,0.25)' }}>
                        <div style={{ fontSize: '12px', fontWeight: 800, color: '#FF9500', marginBottom: '6px' }}>
                          🎯 AREAS OF IMPROVEMENT &amp; COACHING FOCUS
                        </div>
                        {p.areas_of_improvement?.length ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            {p.areas_of_improvement.map((area) => (
                              <div key={area.metric} style={{ fontSize: '12px', color: '#E5E5EA' }}>
                                <strong style={{ color: '#FF9500' }}>{area.label}</strong> ({area.reason}):{' '}
                                <span style={{ color: '#A1A1AA' }}>{area.recommendation}</span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div style={{ fontSize: '12px', color: '#30D158' }}>All metrics are performing at elite levels.</div>
                        )}
                      </div>
                    </div>

                    {/* Session History Table */}
                    <div style={{ overflowX: 'auto' }}>
                      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                        <thead>
                          <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.1)', color: '#8E8E93', textAlign: 'left' }}>
                            <th style={{ padding: '6px 8px' }}>Date</th>
                            <th style={{ padding: '6px 8px' }}>Focus</th>
                            <th style={{ padding: '6px 8px' }}>Admins</th>
                            <th style={{ padding: '6px 8px' }}>Speed</th>
                            <th style={{ padding: '6px 8px' }}>Endur.</th>
                            <th style={{ padding: '6px 8px' }}>Passing</th>
                            <th style={{ padding: '6px 8px' }}>Pos.</th>
                            <th style={{ padding: '6px 8px' }}>Def.</th>
                            <th style={{ padding: '6px 8px' }}>Track.</th>
                            <th style={{ padding: '6px 8px' }}>Tack.</th>
                            <th style={{ padding: '6px 8px' }}>Coach.</th>
                            <th style={{ padding: '6px 8px' }}>Overall</th>
                            <th style={{ padding: '6px 8px' }}></th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...(p.history || [])].reverse().map((h) => {
                            const panelList = Array.isArray(h.panel_assessments) ? h.panel_assessments : [];
                            const adminCount = h.assessors_count || panelList.length || 1;
                            const maxAdmins = h.max_assessors || 5;
                            return (
                              <React.Fragment key={h.id}>
                                <tr style={{ borderBottom: panelList.length > 1 ? 'none' : '1px solid rgba(255,255,255,0.05)' }}>
                                  <td style={{ padding: '6px 8px', color: '#FFFFFF', whiteSpace: 'nowrap' }}>{h.session_date}</td>
                                  <td style={{ padding: '6px 8px', color: '#C7C7CC' }}>{h.session_title || h.notes || 'Daily Session'}</td>
                                  <td style={{ padding: '6px 8px', whiteSpace: 'nowrap' }}>
                                    <span
                                      style={{
                                        fontSize: '11px',
                                        fontWeight: 800,
                                        padding: '2px 7px',
                                        borderRadius: '999px',
                                        background: adminCount > 1 ? 'rgba(90,200,250,0.18)' : 'rgba(255,255,255,0.08)',
                                        color: adminCount > 1 ? '#5AC8FA' : '#C7C7CC',
                                      }}
                                    >
                                      {adminCount > 1 ? `👥 ${adminCount}/${maxAdmins} Avg` : `👤 1/${maxAdmins}`}
                                    </span>
                                  </td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>
                                    {h.top_speed} km/h {h.sprint_distance_m > 0 && h.sprint_time_s > 0 ? `(${h.sprint_distance_m}m/${h.sprint_time_s}s)` : ''}
                                  </td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.endurance}</td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>
                                    {h.passing_rate}% {h.passes_attempted > 0 ? `(${h.passes_completed}/${h.passes_attempted})` : ''}
                                  </td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.positioning}</td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.defensive_ability}</td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.tracking}</td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.tackling ?? 5}</td>
                                  <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.coachability}</td>
                                  <td style={{ padding: '6px 8px', fontWeight: 800, color: '#30D158' }}>{h.overall_score}</td>
                                  <td style={{ padding: '6px 8px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                                    {adminCount < maxAdmins && (
                                      <button
                                        type="button"
                                        onClick={() => openFormForPlayer(p, h)}
                                        style={{
                                          background: 'rgba(90,200,250,0.14)',
                                          border: '1px solid rgba(90,200,250,0.35)',
                                          color: '#5AC8FA',
                                          borderRadius: '6px',
                                          padding: '2px 7px',
                                          fontSize: '11px',
                                          fontWeight: 800,
                                          cursor: 'pointer',
                                          marginRight: '8px',
                                        }}
                                      >
                                        + Admin
                                      </button>
                                    )}
                                    <button
                                      type="button"
                                      onClick={() => handleDeleteMeasurement(h.id)}
                                      style={{
                                        background: 'none',
                                        border: 'none',
                                        color: '#FF453A',
                                        fontSize: '11.5px',
                                        cursor: 'pointer',
                                      }}
                                    >
                                      Delete
                                    </button>
                                  </td>
                                </tr>
                                {panelList.length > 1 && (
                                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', background: 'rgba(255,255,255,0.02)' }}>
                                    <td colSpan={13} style={{ padding: '6px 10px 8px' }}>
                                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', alignItems: 'center' }}>
                                        <span style={{ fontSize: '10.5px', fontWeight: 800, color: '#8E8E93', textTransform: 'uppercase' }}>
                                          Admin Panel Breakdown:
                                        </span>
                                        {panelList.map((entry) => (
                                          <span
                                            key={entry.assessor}
                                            style={{
                                              display: 'inline-flex',
                                              alignItems: 'center',
                                              gap: '5px',
                                              background: '#1C1C1E',
                                              border: '1px solid rgba(255,255,255,0.1)',
                                              borderRadius: '999px',
                                              padding: '2px 8px',
                                              fontSize: '11px',
                                              color: '#E5E5EA',
                                            }}
                                          >
                                            <strong style={{ color: '#5AC8FA' }}>{entry.assessor}</strong>: {entry.overall_score}/100
                                            <button
                                              type="button"
                                              title={`Remove ${entry.assessor}'s score`}
                                              onClick={() => handleDeleteMeasurement(h.id, entry.assessor)}
                                              style={{
                                                background: 'none',
                                                border: 'none',
                                                color: '#FF6961',
                                                cursor: 'pointer',
                                                padding: '0 2px',
                                                fontSize: '11px',
                                                fontWeight: 900,
                                              }}
                                            >
                                              ×
                                            </button>
                                          </span>
                                        ))}
                                      </div>
                                    </td>
                                  </tr>
                                )}
                              </React.Fragment>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
