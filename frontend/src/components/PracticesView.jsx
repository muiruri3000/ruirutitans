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

function previewScore({ sprintDistanceM, sprintTimeS, endurance, passesAttempted, passesCompleted, positioning, defensiveAbility, tracking, coachability }) {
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

  // Daily Measurement Form
  const [showForm, setShowForm] = useState(false);
  const [selectedPlayerPk, setSelectedPlayerPk] = useState('');
  const [dobInput, setDobInput] = useState('');
  const [sessionDate, setSessionDate] = useState(getTodayIso());
  const [sessionTitle, setSessionTitle] = useState('');
  const [attendanceStatus, setAttendanceStatus] = useState('present');
  const [sprintDistanceM, setSprintDistanceM] = useState('30');
  const [sprintTimeS, setSprintTimeS] = useState('4.2');
  const [endurance, setEndurance] = useState('7');
  const [passesAttempted, setPassesAttempted] = useState('30');
  const [passesCompleted, setPassesCompleted] = useState('24');
  const [positioning, setPositioning] = useState('7');
  const [defensiveAbility, setDefensiveAbility] = useState('7');
  const [tracking, setTracking] = useState('7');
  const [coachability, setCoachability] = useState('8');
  const [notes, setNotes] = useState('');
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

  const openFormForPlayer = (player = null) => {
    setError('');
    setSuccessMsg('');
    if (player) {
      setSelectedPlayerPk(String(player.player_pk));
      setDobInput(player.date_of_birth || '');
      if (player.latest) {
        setSprintDistanceM(String(player.latest.sprint_distance_m > 0 ? player.latest.sprint_distance_m : 30));
        setSprintTimeS(String(player.latest.sprint_time_s > 0 ? player.latest.sprint_time_s : 4.2));
        setEndurance(String(player.latest.endurance));
        setPassesAttempted(String(player.latest.passes_attempted || 30));
        setPassesCompleted(String(player.latest.passes_completed || 24));
        setPositioning(String(player.latest.positioning));
        setDefensiveAbility(String(player.latest.defensive_ability));
        setTracking(String(player.latest.tracking ?? 7));
        setCoachability(String(player.latest.coachability));
      }
    } else if (!selectedPlayerPk && players.length > 0) {
      setSelectedPlayerPk(String(players[0].player_pk));
      setDobInput(players[0].date_of_birth || '');
    }
    setSessionDate(getTodayIso());
    setShowForm(true);
  };

  const livePreview = useMemo(
    () =>
      previewScore({
        sprintDistanceM,
        sprintTimeS,
        endurance,
        passesAttempted,
        passesCompleted,
        positioning,
        defensiveAbility,
        tracking,
        coachability,
      }),
    [sprintDistanceM, sprintTimeS, endurance, passesAttempted, passesCompleted, positioning, defensiveAbility, tracking, coachability]
  );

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
      const res = await api.practices.create({
        player_pk: Number(selectedPlayerPk),
        date_of_birth: dobInput || undefined,
        session_date: sessionDate,
        session_title: sessionTitle.trim(),
        attendance_status: attendanceStatus,
        sprint_distance_m: Number(sprintDistanceM),
        sprint_time_s: Number(sprintTimeS),
        endurance: Number(endurance),
        passes_attempted: parseInt(passesAttempted, 10) || 0,
        passes_completed: parseInt(passesCompleted, 10) || 0,
        positioning: Number(positioning),
        defensive_ability: Number(defensiveAbility),
        tracking: Number(tracking),
        coachability: Number(coachability),
        notes: notes.trim(),
      });
      const updated = res.player_analytics;
      setSuccessMsg(
        `Saved ${updated?.name || 'player'} practice rating (${updated?.overall_score ?? livePreview.overall}/100).`
      );
      setNotes('');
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

  const handleDeleteMeasurement = async (measurementId) => {
    try {
      await api.practices.remove(measurementId);
      setSuccessMsg('Practice entry deleted.');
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
            <div style={{ fontSize: '15px', fontWeight: 800, color: '#FF9500' }}>
              Log Daily Practice Performance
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
              Live Score Preview: {livePreview.overall}/100 · Speed: {livePreview.topSpeed} km/h · Passing: {livePreview.passingRate}%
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

          {/* 7 Core Measurements */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '12px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Sprint Distance (m) *</label>
              <input type="number" step="0.5" min="1" max="2000" required className="form-input" value={sprintDistanceM} onChange={(e) => setSprintDistanceM(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Sprint Time (s) → {livePreview.topSpeed} km/h *
              </label>
              <input type="number" step="0.01" min="0.1" max="600" required className="form-input" value={sprintTimeS} onChange={(e) => setSprintTimeS(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Endurance (1–10) *</label>
              <input type="number" step="0.5" min="1" max="10" required className="form-input" value={endurance} onChange={(e) => setEndurance(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Passes Attempted *</label>
              <input type="number" min="0" required className="form-input" value={passesAttempted} onChange={(e) => setPassesAttempted(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Passes Completed ({livePreview.passingRate}%) *
              </label>
              <input
                type="number"
                min="0"
                max={passesAttempted || undefined}
                required
                className="form-input"
                value={passesCompleted}
                onChange={(e) => setPassesCompleted(e.target.value)}
              />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Positioning (1–10) *</label>
              <input type="number" step="0.5" min="1" max="10" required className="form-input" value={positioning} onChange={(e) => setPositioning(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Defensive Ability (1–10) *</label>
              <input type="number" step="0.5" min="1" max="10" required className="form-input" value={defensiveAbility} onChange={(e) => setDefensiveAbility(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Tracking (1–10) *</label>
              <input type="number" step="0.5" min="1" max="10" required className="form-input" value={tracking} onChange={(e) => setTracking(e.target.value)} />
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Coachability (1–10) *</label>
              <input type="number" step="0.5" min="1" max="10" required className="form-input" value={coachability} onChange={(e) => setCoachability(e.target.value)} />
            </div>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Coach Notes / Observations</label>
            <textarea
              className="form-input"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Specific feedback, tactical notes, or conditioning observations…"
            />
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
              {saving ? 'Saving…' : 'Save Daily Rating'}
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
                            <th style={{ padding: '6px 8px' }}>Speed</th>
                            <th style={{ padding: '6px 8px' }}>Endur.</th>
                            <th style={{ padding: '6px 8px' }}>Passing</th>
                            <th style={{ padding: '6px 8px' }}>Pos.</th>
                            <th style={{ padding: '6px 8px' }}>Def.</th>
                            <th style={{ padding: '6px 8px' }}>Track.</th>
                            <th style={{ padding: '6px 8px' }}>Coach.</th>
                            <th style={{ padding: '6px 8px' }}>Overall</th>
                            <th style={{ padding: '6px 8px' }}></th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...(p.history || [])].reverse().map((h) => (
                            <tr key={h.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                              <td style={{ padding: '6px 8px', color: '#FFFFFF', whiteSpace: 'nowrap' }}>{h.session_date}</td>
                              <td style={{ padding: '6px 8px', color: '#C7C7CC' }}>{h.session_title || h.notes || 'Daily Session'}</td>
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
                              <td style={{ padding: '6px 8px', color: '#E5E5EA' }}>{h.coachability}</td>
                              <td style={{ padding: '6px 8px', fontWeight: 800, color: '#30D158' }}>{h.overall_score}</td>
                              <td style={{ padding: '6px 8px', textAlign: 'right' }}>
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
                          ))}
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
