import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { api } from '../api/client';

const AGE_GROUP_OPTIONS = [
  { key: 'all', label: 'Senior / Open', squad: 'Ruiru Titans FC', color: '#FF9500' },
  { key: 'u13', label: 'U13 (<14)', squad: 'Ruiru Titans U13', color: '#5AC8FA' },
  { key: 'u15', label: 'U15 (<17)', squad: 'Ruiru Titans U15', color: '#30D158' },
  { key: 'u21', label: 'U21 (<23)', squad: 'Ruiru Titans U21', color: '#FF9500' },
  { key: 'wazae', label: 'Wazae (23+)', squad: 'Ruiru Titans Wazae', color: '#BF5AF2' },
];

const EVENT_META = {
  goal: { icon: '⚽', label: 'Goal', color: '#30D158' },
  assist: { icon: '🎯', label: 'Assist', color: '#5AC8FA' },
  owngoal: { icon: '⚽', label: 'Own Goal', color: '#FF6961' },
  yellow: { icon: '🟨', label: 'Yellow Card', color: '#FFD60A' },
  red: { icon: '🟥', label: 'Red Card', color: '#FF453A' },
  sub: { icon: '🔄', label: 'Sub', color: '#AEAEB2' },
};

const STATUS_STYLE = {
  upcoming: { label: 'UPCOMING', bg: 'rgba(10, 132, 255, 0.16)', color: '#5AC8FA', border: 'rgba(10, 132, 255, 0.4)' },
  completed: { label: 'FULL TIME', bg: 'rgba(48, 209, 88, 0.16)', color: '#30D158', border: 'rgba(48, 209, 88, 0.4)' },
  postponed: { label: 'POSTPONED', bg: 'rgba(255, 149, 0, 0.16)', color: '#FF9500', border: 'rgba(255, 149, 0, 0.4)' },
  cancelled: { label: 'CANCELLED', bg: 'rgba(255, 69, 58, 0.16)', color: '#FF6961', border: 'rgba(255, 69, 58, 0.4)' },
};

function getTodayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function formatDateNice(iso) {
  if (!iso) return 'TBD';
  const parts = iso.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return iso;
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return dt.toLocaleDateString('en-US', { weekday: 'short' });
}

export default function FriendliesView({
  categories = {},
  cmsUser = null,
}) {
  const isAdmin = Boolean(cmsUser);

  // Deduplicated list of internal club teams across categories
  const internalTeams = useMemo(() => {
    const map = new Map();
    Object.values(categories || {}).forEach((cat) => {
      (cat?.teams || []).forEach((t) => {
        if (t?.name && !map.has(t.name.toLowerCase())) {
          map.set(t.name.toLowerCase(), { id: t.id || '', name: t.name });
        }
      });
    });
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [categories]);

  const [matchTypeFilter, setMatchTypeFilter] = useState('all');
  const [ageGroupFilter, setAgeGroupFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');

  const [fixtures, setFixtures] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Schedule Friendly Form state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [formType, setFormType] = useState('external'); // 'external' | 'internal'
  const [formAgeGroup, setFormAgeGroup] = useState('all');
  const [formTitle, setFormTitle] = useState('Club Friendly');
  const [formTitansVenueSide, setFormTitansVenueSide] = useState('home'); // 'home' | 'away'
  const [formTitansSquad, setFormTitansSquad] = useState('Ruiru Titans FC');
  const [formOpponentName, setFormOpponentName] = useState('');
  const [formInternalHome, setFormInternalHome] = useState('');
  const [formInternalAway, setFormInternalAway] = useState('');
  const [formDate, setFormDate] = useState(getTodayIso());
  const [formKickoff, setFormKickoff] = useState('15:00');
  const [formVenue, setFormVenue] = useState('Thoome Pri.');
  const [formReferee, setFormReferee] = useState('');
  const [formNotes, setFormNotes] = useState('');
  const [saving, setSaving] = useState(false);

  // Inline Match Editor (supports both full fixture edit & match result/events) + Quick Move Date
  const [editingId, setEditingId] = useState(null);
  const [editMode, setEditMode] = useState('result'); // 'details' | 'result'
  const [editMatchType, setEditMatchType] = useState('external');
  const [editTitle, setEditTitle] = useState('');
  const [editHomeName, setEditHomeName] = useState('');
  const [editAwayName, setEditAwayName] = useState('');
  const [editMatchDate, setEditMatchDate] = useState('');
  const [editKickoff, setEditKickoff] = useState('');
  const [editVenue, setEditVenue] = useState('');
  const [editReferee, setEditReferee] = useState('');
  const [editHomeScore, setEditHomeScore] = useState('0');
  const [editAwayScore, setEditAwayScore] = useState('0');
  const [editStatus, setEditStatus] = useState('completed');
  const [editNotes, setEditNotes] = useState('');
  const [editEvents, setEditEvents] = useState([]);
  const [newEvType, setNewEvType] = useState('goal');
  const [newEvSide, setNewEvSide] = useState('home');
  const [newEvPlayer, setNewEvPlayer] = useState('');
  const [newEvMinute, setNewEvMinute] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  // Quick Move Date state
  const [movingDateId, setMovingDateId] = useState(null);
  const [moveDateVal, setMoveDateVal] = useState('');
  const [moveTimeVal, setMoveTimeVal] = useState('');
  const [moveVenueVal, setMoveVenueVal] = useState('');
  const [savingMove, setSavingMove] = useState(false);

  const loadFriendlies = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.friendlies.list({
        matchType: matchTypeFilter,
        ageGroup: ageGroupFilter,
        status: statusFilter,
      });
      setFixtures(Array.isArray(res.fixtures) ? res.fixtures : []);
      setSummary(res.summary || null);
    } catch (err) {
      setError(err.message || 'Could not load friendly fixtures.');
    } finally {
      setLoading(false);
    }
  }, [matchTypeFilter, ageGroupFilter, statusFilter]);

  useEffect(() => {
    loadFriendlies();
  }, [loadFriendlies]);

  const handleAgeGroupChangeInForm = (ag) => {
    setFormAgeGroup(ag);
    const meta = AGE_GROUP_OPTIONS.find((o) => o.key === ag);
    if (meta && formType === 'external') {
      setFormTitansSquad(meta.squad);
    }
  };

  const handleCreateFriendly = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    let homeName = '';
    let awayName = '';
    let homeId = '';
    let awayId = '';

    if (formType === 'external') {
      if (!formOpponentName.trim()) {
        setError('Please enter the external opponent name.');
        return;
      }
      if (formTitansVenueSide === 'home') {
        homeName = formTitansSquad.trim() || 'Ruiru Titans FC';
        awayName = formOpponentName.trim();
      } else {
        homeName = formOpponentName.trim();
        awayName = formTitansSquad.trim() || 'Ruiru Titans FC';
      }
    } else {
      if (!formInternalHome || !formInternalAway) {
        setError('Please select both Home and Away club teams.');
        return;
      }
      if (formInternalHome === formInternalAway) {
        setError('Home and Away teams must be different.');
        return;
      }
      const hObj = internalTeams.find((t) => t.name === formInternalHome);
      const aObj = internalTeams.find((t) => t.name === formInternalAway);
      homeName = formInternalHome;
      awayName = formInternalAway;
      homeId = hObj?.id || '';
      awayId = aObj?.id || '';
    }

    setSaving(true);
    try {
      await api.friendlies.create({
        match_type: formType,
        age_group: formAgeGroup,
        title: formTitle.trim() || (formType === 'internal' ? 'Internal Club Friendly' : 'Club Friendly'),
        home_team_name: homeName,
        away_team_name: awayName,
        home_team_id: homeId,
        away_team_id: awayId,
        match_date: formDate,
        kickoff_time: formKickoff.trim() || '15:00',
        venue: formVenue.trim() || 'Thoome Pri.',
        referee: formReferee.trim(),
        notes: formNotes.trim(),
        status: 'upcoming',
      });
      setSuccessMsg(`Scheduled friendly: ${homeName} vs ${awayName} on ${formatDateNice(formDate)}.`);
      setFormOpponentName('');
      setFormNotes('');
      setShowCreateForm(false);
      await loadFriendlies();
    } catch (err) {
      setError(err.message || 'Failed to schedule friendly fixture.');
    } finally {
      setSaving(false);
    }
  };

  const openMatchEditor = (f, mode = 'result') => {
    setError('');
    setSuccessMsg('');
    setMovingDateId(null);
    setEditingId(f.id);
    setEditMode(mode);
    setEditMatchType(f.match_type || 'external');
    setEditTitle(f.title || '');
    setEditHomeName(f.home_team_name || '');
    setEditAwayName(f.away_team_name || '');
    setEditMatchDate(f.match_date || getTodayIso());
    setEditKickoff(f.kickoff_time || '');
    setEditVenue(f.venue || 'Thoome Pri.');
    setEditReferee(f.referee || '');
    setEditHomeScore(String(f.home_score ?? 0));
    setEditAwayScore(String(f.away_score ?? 0));
    setEditStatus(mode === 'result' && f.status === 'upcoming' ? 'completed' : (f.status || 'upcoming'));
    setEditNotes(f.notes || '');
    setEditEvents(Array.isArray(f.events) ? f.events : []);
    setNewEvPlayer('');
    setNewEvMinute('');
  };

  const openMoveDate = (f) => {
    setError('');
    setSuccessMsg('');
    setEditingId(null);
    setMovingDateId(f.id);
    setMoveDateVal(f.match_date || getTodayIso());
    setMoveTimeVal(f.kickoff_time || '15:00');
    setMoveVenueVal(f.venue || 'Thoome Pri.');
  };

  const handleSaveMoveDate = async (fixtureId) => {
    if (!moveDateVal) {
      setError('Please pick a valid date.');
      return;
    }
    setSavingMove(true);
    setError('');
    setSuccessMsg('');
    try {
      await api.friendlies.update(fixtureId, {
        match_date: moveDateVal,
        kickoff_time: moveTimeVal.trim(),
        venue: moveVenueVal.trim() || 'Thoome Pri.',
      });
      setSuccessMsg(`Moved fixture to ${formatDateNice(moveDateVal)}${moveTimeVal.trim() ? ` · ${moveTimeVal.trim()}` : ''}.`);
      setMovingDateId(null);
      await loadFriendlies();
    } catch (err) {
      setError(err.message || 'Failed to move friendly date.');
    } finally {
      setSavingMove(false);
    }
  };

  const handleAddEvent = () => {
    if (!newEvPlayer.trim()) return;
    const ev = {
      id: `ev-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      type: newEvType,
      side: newEvSide,
      player_name: newEvPlayer.trim(),
      minute: newEvMinute.trim(),
    };
    setEditEvents((prev) => [...prev, ev]);
    // Auto-increment score when adding a goal or own goal
    if (newEvType === 'goal') {
      if (newEvSide === 'home') setEditHomeScore((s) => String((parseInt(s, 10) || 0) + 1));
      else setEditAwayScore((s) => String((parseInt(s, 10) || 0) + 1));
    } else if (newEvType === 'owngoal') {
      if (newEvSide === 'home') setEditAwayScore((s) => String((parseInt(s, 10) || 0) + 1));
      else setEditHomeScore((s) => String((parseInt(s, 10) || 0) + 1));
    }
    setNewEvPlayer('');
    setNewEvMinute('');
  };

  const handleRemoveEvent = (evId) => {
    setEditEvents((prev) => prev.filter((e) => e.id !== evId));
  };

  const handleSaveMatchUpdate = async (fixtureId) => {
    if (!editHomeName.trim() || !editAwayName.trim()) {
      setError('Both Home and Away team names are required.');
      return;
    }
    setSavingEdit(true);
    setError('');
    setSuccessMsg('');
    try {
      await api.friendlies.update(fixtureId, {
        match_type: editMatchType,
        title: editTitle.trim() || 'Club Friendly',
        home_team_name: editHomeName.trim(),
        away_team_name: editAwayName.trim(),
        match_date: editMatchDate || undefined,
        kickoff_time: editKickoff.trim(),
        venue: editVenue.trim() || 'Thoome Pri.',
        referee: editReferee.trim(),
        home_score: parseInt(editHomeScore, 10) || 0,
        away_score: parseInt(editAwayScore, 10) || 0,
        status: editStatus,
        events: editEvents,
        notes: editNotes.trim(),
      });
      setSuccessMsg('Friendly fixture updated.');
      setEditingId(null);
      await loadFriendlies();
    } catch (err) {
      setError(err.message || 'Failed to update friendly fixture.');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteFriendly = async (fixtureId) => {
    if (!window.confirm('Delete this friendly fixture?')) return;
    try {
      await api.friendlies.remove(fixtureId);
      setSuccessMsg('Friendly fixture deleted.');
      if (editingId === fixtureId) setEditingId(null);
      await loadFriendlies();
    } catch (err) {
      setError(err.message || 'Failed to delete friendly fixture.');
    }
  };

  return (
    <section style={{ maxWidth: '1160px', margin: '0 auto', padding: '16px', display: 'flex', flexDirection: 'column', gap: '16px', color: '#FFFFFF' }}>
      {/* Header */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(79, 168, 255, 0.14) 0%, rgba(20, 20, 24, 0.96) 55%, rgba(255, 149, 0, 0.12) 100%)',
          border: '1px solid rgba(79, 168, 255, 0.3)',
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
          <h2 className="scoreboard" style={{ margin: 0, fontSize: '24px', color: '#FFFFFF' }}>
            🤝 FRIENDLY FIXTURES &amp; RESULTS
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '12.5px', color: '#AEAEB2' }}>
            External club friendlies and internal Ruiru Titans test matches — tracked independently from official league standings.
          </p>
        </div>

        {isAdmin && (
          <button
            type="button"
            className="stat-btn"
            onClick={() => {
              setShowCreateForm((v) => !v);
              setError('');
              setSuccessMsg('');
            }}
            style={{
              background: showCreateForm ? '#2C2C2E' : '#FF9500',
              color: showCreateForm ? '#FFFFFF' : '#16201B',
              fontWeight: 800,
              padding: '9px 16px',
              fontSize: '13px',
            }}
          >
            {showCreateForm ? '✕ Close Form' : '+ Schedule Friendly'}
          </button>
        )}
      </div>

      {/* KPI Summary Strip */}
      {summary && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '10px' }}>
          <div style={{ background: '#161618', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase', fontWeight: 700 }}>Upcoming</div>
            <div style={{ fontSize: '22px', fontWeight: 900, color: '#5AC8FA', marginTop: '2px' }}>{summary.upcoming}</div>
          </div>
          <div style={{ background: '#161618', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase', fontWeight: 700 }}>Completed</div>
            <div style={{ fontSize: '22px', fontWeight: 900, color: '#30D158', marginTop: '2px' }}>{summary.completed}</div>
          </div>
          <div style={{ background: '#161618', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase', fontWeight: 700 }}>External vs Internal</div>
            <div style={{ fontSize: '18px', fontWeight: 900, color: '#FFFFFF', marginTop: '4px' }}>
              {summary.external_count} <span style={{ fontSize: '12px', color: '#5AC8FA' }}>Ext</span> · {summary.internal_count}{' '}
              <span style={{ fontSize: '12px', color: '#FF9500' }}>Int</span>
            </div>
          </div>
          <div style={{ background: '#161618', border: '1px solid rgba(48,209,88,0.22)', borderRadius: '12px', padding: '12px 14px' }}>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase', fontWeight: 700 }}>External Record (W-D-L)</div>
            <div style={{ fontSize: '18px', fontWeight: 900, color: '#30D158', marginTop: '4px' }}>
              {summary.wins}-{summary.draws}-{summary.losses}{' '}
              <span style={{ fontSize: '12px', color: '#AEAEB2', fontWeight: 700 }}>
                ({summary.goals_for}:{summary.goals_against})
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
          {[
            { key: 'all', label: 'All Friendlies' },
            { key: 'external', label: '🌍 External Opponents' },
            { key: 'internal', label: '🏟️ Internal Club' },
          ].map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setMatchTypeFilter(tab.key)}
              style={{
                padding: '6px 12px',
                borderRadius: '999px',
                border: matchTypeFilter === tab.key ? '1px solid #FF9500' : '1px solid rgba(255,255,255,0.12)',
                background: matchTypeFilter === tab.key ? '#FF9500' : '#161618',
                color: matchTypeFilter === tab.key ? '#16201B' : '#E5E5EA',
                fontWeight: 800,
                fontSize: '12px',
                cursor: 'pointer',
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
          <select
            className="form-input"
            value={ageGroupFilter}
            onChange={(e) => setAgeGroupFilter(e.target.value)}
            style={{ padding: '6px 10px', fontSize: '12.5px' }}
          >
            <option value="all">All Age Groups</option>
            {AGE_GROUP_OPTIONS.filter((o) => o.key !== 'all').map((o) => (
              <option key={o.key} value={o.key}>{o.label}</option>
            ))}
          </select>

          <select
            className="form-input"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{ padding: '6px 10px', fontSize: '12.5px' }}
          >
            <option value="all">All Statuses</option>
            <option value="upcoming">Upcoming</option>
            <option value="completed">Completed</option>
            <option value="postponed">Postponed</option>
          </select>
        </div>
      </div>

      {error && (
        <div style={{ background: 'rgba(255,69,58,0.15)', border: '1px solid #FF453A', color: '#FCA5A5', borderRadius: '10px', padding: '10px 14px', fontSize: '13px' }}>
          {error}
        </div>
      )}
      {successMsg && (
        <div style={{ background: 'rgba(48,209,88,0.15)', border: '1px solid #30D158', color: '#86EFAC', borderRadius: '10px', padding: '10px 14px', fontSize: '13px' }}>
          {successMsg}
        </div>
      )}

      {/* Admin Schedule Friendly Form */}
      {isAdmin && showCreateForm && (
        <form
          onSubmit={handleCreateFriendly}
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 149, 0, 0.4)',
            borderRadius: '14px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '14px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
            <span style={{ fontSize: '15px', fontWeight: 900, color: '#FF9500' }}>Schedule New Friendly Fixture</span>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                type="button"
                onClick={() => setFormType('external')}
                style={{
                  padding: '6px 12px',
                  borderRadius: '8px',
                  border: formType === 'external' ? '1.5px solid #5AC8FA' : '1px solid rgba(255,255,255,0.12)',
                  background: formType === 'external' ? 'rgba(90,200,250,0.2)' : '#1F1F23',
                  color: '#FFFFFF',
                  fontWeight: 800,
                  fontSize: '12px',
                  cursor: 'pointer',
                }}
              >
                🌍 External Opponent
              </button>
              <button
                type="button"
                onClick={() => setFormType('internal')}
                style={{
                  padding: '6px 12px',
                  borderRadius: '8px',
                  border: formType === 'internal' ? '1.5px solid #FF9500' : '1px solid rgba(255,255,255,0.12)',
                  background: formType === 'internal' ? 'rgba(255,149,0,0.2)' : '#1F1F23',
                  color: '#FFFFFF',
                  fontWeight: 800,
                  fontSize: '12px',
                  cursor: 'pointer',
                }}
              >
                🏟️ Internal Club Teams
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Age Category</label>
              <select className="form-input" value={formAgeGroup} onChange={(e) => handleAgeGroupChangeInForm(e.target.value)}>
                {AGE_GROUP_OPTIONS.map((o) => (
                  <option key={o.key} value={o.key}>{o.label}</option>
                ))}
              </select>
            </div>

            {formType === 'external' ? (
              <>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Ruiru Titans Squad *</label>
                  <input
                    type="text"
                    required
                    className="form-input"
                    value={formTitansSquad}
                    onChange={(e) => setFormTitansSquad(e.target.value)}
                    placeholder="e.g. Ruiru Titans FC / Ruiru Titans U15"
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>External Opponent *</label>
                  <input
                    type="text"
                    required
                    className="form-input"
                    value={formOpponentName}
                    onChange={(e) => setFormOpponentName(e.target.value)}
                    placeholder="e.g. Thika United / Kasarani Academy"
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Titans Playing As</label>
                  <select className="form-input" value={formTitansVenueSide} onChange={(e) => setFormTitansVenueSide(e.target.value)}>
                    <option value="home">Home Team</option>
                    <option value="away">Away Team</option>
                  </select>
                </div>
              </>
            ) : (
              <>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Home Team *</label>
                  <select className="form-input" required value={formInternalHome} onChange={(e) => setFormInternalHome(e.target.value)}>
                    <option value="">Select home team…</option>
                    {internalTeams.map((t) => (
                      <option key={t.name} value={t.name}>{t.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Away Team *</label>
                  <select className="form-input" required value={formInternalAway} onChange={(e) => setFormInternalAway(e.target.value)}>
                    <option value="">Select away team…</option>
                    {internalTeams.map((t) => (
                      <option key={t.name} value={t.name}>{t.name}</option>
                    ))}
                  </select>
                </div>
              </>
            )}

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Match Title</label>
              <input
                type="text"
                className="form-input"
                value={formTitle}
                onChange={(e) => setFormTitle(e.target.value)}
                placeholder="e.g. Pre-Season Friendly"
              />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Match Date *</label>
              <input type="date" required className="form-input" value={formDate} onChange={(e) => setFormDate(e.target.value)} />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Kickoff Time</label>
              <input type="text" className="form-input" value={formKickoff} onChange={(e) => setFormKickoff(e.target.value)} placeholder="15:00" />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Venue</label>
              <input type="text" className="form-input" value={formVenue} onChange={(e) => setFormVenue(e.target.value)} placeholder="Thoome Pri." />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Referee (Optional)</label>
              <input type="text" className="form-input" value={formReferee} onChange={(e) => setFormReferee(e.target.value)} placeholder="e.g. Ref Kamau" />
            </div>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>Pre-Match Notes</label>
            <input
              type="text"
              className="form-input"
              value={formNotes}
              onChange={(e) => setFormNotes(e.target.value)}
              placeholder="Optional kit info, warm-up time, or match objectives…"
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.15)', color: '#C7C7CC', borderRadius: '8px', padding: '8px 14px', cursor: 'pointer' }}
            >
              Cancel
            </button>
            <button type="submit" disabled={saving} className="stat-btn" style={{ background: '#30D158', color: '#16201B', fontWeight: 800, padding: '8px 18px' }}>
              {saving ? 'Scheduling…' : 'Save Friendly Fixture'}
            </button>
          </div>
        </form>
      )}

      {/* Friendly Fixtures List */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: '32px', color: '#8E8E93' }}>Loading friendly fixtures…</div>
      ) : fixtures.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '36px', background: '#161618', borderRadius: '14px', border: '1px dashed rgba(255,255,255,0.12)', color: '#8E8E93' }}>
          No friendly fixtures match the selected filters.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {fixtures.map((f) => {
            const stStyle = STATUS_STYLE[f.status] || STATUS_STYLE.upcoming;
            const isEditing = editingId === f.id;
            const events = Array.isArray(f.events) ? f.events : [];

            return (
              <div
                key={f.id}
                style={{
                  background: '#161618',
                  border: `1px solid ${isEditing ? 'rgba(255,149,0,0.5)' : 'rgba(255,255,255,0.09)'}`,
                  borderRadius: '14px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '12px',
                }}
              >
                {/* Top Meta Row */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                    <span
                      style={{
                        fontSize: '10.5px',
                        fontWeight: 900,
                        padding: '2px 8px',
                        borderRadius: '999px',
                        background: f.match_type === 'external' ? 'rgba(79,168,255,0.18)' : 'rgba(255,149,0,0.18)',
                        color: f.match_type === 'external' ? '#5AC8FA' : '#FF9500',
                      }}
                    >
                      {f.match_type === 'external' ? '🌍 EXTERNAL' : '🏟️ INTERNAL'}
                    </span>
                    <span style={{ fontSize: '12px', color: '#AEAEB2', fontWeight: 700 }}>{f.title}</span>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span
                      style={{
                        fontSize: '10.5px',
                        fontWeight: 900,
                        padding: '3px 9px',
                        borderRadius: '999px',
                        background: stStyle.bg,
                        color: stStyle.color,
                        border: `1px solid ${stStyle.border}`,
                      }}
                    >
                      {stStyle.label}
                    </span>
                    {isAdmin && (
                      <>
                        <button
                          type="button"
                          onClick={() => (movingDateId === f.id ? setMovingDateId(null) : openMoveDate(f))}
                          style={{
                            background: movingDateId === f.id ? '#2C2C2E' : 'rgba(90,200,250,0.14)',
                            color: movingDateId === f.id ? '#FFFFFF' : '#5AC8FA',
                            border: '1px solid rgba(90,200,250,0.4)',
                            borderRadius: '7px',
                            padding: '4px 9px',
                            fontSize: '11.5px',
                            fontWeight: 800,
                            cursor: 'pointer',
                          }}
                        >
                          {movingDateId === f.id ? 'Cancel Move' : '📅 Move Date'}
                        </button>
                        <button
                          type="button"
                          onClick={() => (isEditing && editMode === 'details' ? setEditingId(null) : openMatchEditor(f, 'details'))}
                          style={{
                            background: isEditing && editMode === 'details' ? '#2C2C2E' : 'rgba(255,255,255,0.08)',
                            color: '#FFFFFF',
                            border: '1px solid rgba(255,255,255,0.2)',
                            borderRadius: '7px',
                            padding: '4px 9px',
                            fontSize: '11.5px',
                            fontWeight: 800,
                            cursor: 'pointer',
                          }}
                        >
                          {isEditing && editMode === 'details' ? 'Close' : '✎ Edit'}
                        </button>
                        <button
                          type="button"
                          onClick={() => (isEditing && editMode === 'result' ? setEditingId(null) : openMatchEditor(f, 'result'))}
                          style={{
                            background: isEditing && editMode === 'result' ? '#2C2C2E' : 'rgba(255,149,0,0.16)',
                            color: isEditing && editMode === 'result' ? '#FFFFFF' : '#FF9500',
                            border: '1px solid rgba(255,149,0,0.4)',
                            borderRadius: '7px',
                            padding: '4px 10px',
                            fontSize: '11.5px',
                            fontWeight: 800,
                            cursor: 'pointer',
                          }}
                        >
                          {isEditing && editMode === 'result' ? 'Close' : f.status === 'completed' ? '⚽ Score' : '⚽ Result'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteFriendly(f.id)}
                          style={{
                            background: 'none',
                            border: 'none',
                            color: '#FF453A',
                            fontSize: '12px',
                            fontWeight: 700,
                            cursor: 'pointer',
                          }}
                        >
                          Delete
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* Matchup Scoreboard Row */}
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr auto 1fr',
                    alignItems: 'center',
                    gap: '12px',
                    background: '#111113',
                    borderRadius: '12px',
                    padding: '14px 16px',
                  }}
                >
                  <div style={{ textAlign: 'right', fontSize: '16px', fontWeight: 900, color: '#FFFFFF' }}>
                    {f.home_team_name}
                  </div>
                  <div
                    style={{
                      padding: '6px 14px',
                      borderRadius: '10px',
                      background: f.status === 'completed' ? 'rgba(48,209,88,0.14)' : 'rgba(255,255,255,0.06)',
                      border: f.status === 'completed' ? '1px solid rgba(48,209,88,0.4)' : '1px solid rgba(255,255,255,0.1)',
                      fontSize: '18px',
                      fontWeight: 900,
                      color: f.status === 'completed' ? '#30D158' : '#FF9500',
                      minWidth: '72px',
                      textAlign: 'center',
                    }}
                  >
                    {f.status === 'completed' ? `${f.home_score} - ${f.away_score}` : 'VS'}
                  </div>
                  <div style={{ textAlign: 'left', fontSize: '16px', fontWeight: 900, color: '#FFFFFF' }}>
                    {f.away_team_name}
                  </div>
                </div>

                {/* Schedule & Venue Info */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '14px', fontSize: '12px', color: '#AEAEB2' }}>
                  <span>📅 {formatDateNice(f.match_date)}</span>
                  {f.kickoff_time && <span>🕒 {f.kickoff_time}</span>}
                  {f.venue && <span>📍 {f.venue}</span>}
                  {f.referee && <span>🏁 {f.referee}</span>}
                </div>

                {/* Match Events & Notes Display */}
                {(events.length > 0 || f.notes) && !isEditing && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', borderTop: '1px solid rgba(255,255,255,0.07)', paddingTop: '10px' }}>
                    {events.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                        {events.map((ev) => {
                          const meta = EVENT_META[ev.type] || EVENT_META.goal;
                          return (
                            <span
                              key={ev.id}
                              style={{
                                fontSize: '11.5px',
                                fontWeight: 700,
                                padding: '3px 9px',
                                borderRadius: '999px',
                                background: '#1F1F23',
                                border: '1px solid rgba(255,255,255,0.1)',
                                color: '#FFFFFF',
                              }}
                            >
                              {meta.icon} <span style={{ color: meta.color }}>{ev.player_name}</span>
                              {ev.minute ? ` (${ev.minute}')` : ''} ·{' '}
                              <span style={{ color: '#8E8E93', fontSize: '10.5px' }}>
                                {ev.side === 'home' ? f.home_team_name : f.away_team_name}
                              </span>
                            </span>
                          );
                        })}
                      </div>
                    )}
                    {f.notes && (
                      <div style={{ fontSize: '12.5px', color: '#C7C7CC', background: 'rgba(255,255,255,0.03)', padding: '8px 10px', borderRadius: '8px' }}>
                        📝 {f.notes}
                      </div>
                    )}
                  </div>
                )}

                {/* Quick Move Date Bar (Admin) */}
                {isAdmin && movingDateId === f.id && (
                  <div
                    style={{
                      background: '#111113',
                      border: '1px solid rgba(90,200,250,0.35)',
                      borderRadius: '10px',
                      padding: '12px',
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
                      gap: '10px',
                      alignItems: 'end',
                    }}
                  >
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#5AC8FA', fontWeight: 700, marginBottom: '3px' }}>
                        New Match Date ({formatDateNice(moveDateVal)})
                      </label>
                      <input
                        type="date"
                        className="form-input"
                        value={moveDateVal}
                        onChange={(e) => setMoveDateVal(e.target.value)}
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Kickoff Time</label>
                      <input
                        type="text"
                        className="form-input"
                        value={moveTimeVal}
                        onChange={(e) => setMoveTimeVal(e.target.value)}
                        placeholder="15:00"
                      />
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Venue</label>
                      <input
                        type="text"
                        className="form-input"
                        value={moveVenueVal}
                        onChange={(e) => setMoveVenueVal(e.target.value)}
                        placeholder="Thoome Pri."
                      />
                    </div>
                    <div style={{ display: 'flex', gap: '6px' }}>
                      <button
                        type="button"
                        disabled={savingMove}
                        onClick={() => handleSaveMoveDate(f.id)}
                        className="stat-btn"
                        style={{ flex: 1, background: '#5AC8FA', color: '#16201B', fontWeight: 900, padding: '8px 12px', fontSize: '12px' }}
                      >
                        {savingMove ? 'Moving…' : 'Save New Date'}
                      </button>
                    </div>
                  </div>
                )}

                {/* Admin Inline Match Details / Result & Event Editor */}
                {isAdmin && isEditing && (
                  <div
                    style={{
                      borderTop: '1px solid rgba(255,149,0,0.3)',
                      paddingTop: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '12px',
                    }}
                  >
                    {/* Fixture Details Fields */}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '10px' }}>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Match Type</label>
                        <select className="form-input" value={editMatchType} onChange={(e) => setEditMatchType(e.target.value)}>
                          <option value="external">External Opponent</option>
                          <option value="internal">Internal Club</option>
                        </select>
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Home Team *</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editHomeName}
                          onChange={(e) => setEditHomeName(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Away Team *</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editAwayName}
                          onChange={(e) => setEditAwayName(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Match Title</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                          Date ({formatDateNice(editMatchDate)})
                        </label>
                        <input
                          type="date"
                          className="form-input"
                          value={editMatchDate}
                          onChange={(e) => setEditMatchDate(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Kickoff Time</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editKickoff}
                          onChange={(e) => setEditKickoff(e.target.value)}
                          placeholder="15:00"
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Venue</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editVenue}
                          onChange={(e) => setEditVenue(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Referee</label>
                        <input
                          type="text"
                          className="form-input"
                          value={editReferee}
                          onChange={(e) => setEditReferee(e.target.value)}
                        />
                      </div>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '10px' }}>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                          {editHomeName || f.home_team_name} Score
                        </label>
                        <input
                          type="number"
                          min="0"
                          className="form-input"
                          value={editHomeScore}
                          onChange={(e) => setEditHomeScore(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>
                          {f.away_team_name} Score
                        </label>
                        <input
                          type="number"
                          min="0"
                          className="form-input"
                          value={editAwayScore}
                          onChange={(e) => setEditAwayScore(e.target.value)}
                        />
                      </div>
                      <div>
                        <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Match Status</label>
                        <select className="form-input" value={editStatus} onChange={(e) => setEditStatus(e.target.value)}>
                          <option value="upcoming">Upcoming</option>
                          <option value="completed">Completed (Full Time)</option>
                          <option value="postponed">Postponed</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                      </div>
                    </div>

                    {/* Add Event Row */}
                    <div style={{ background: '#111113', borderRadius: '10px', padding: '10px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      <span style={{ fontSize: '11px', fontWeight: 800, color: '#AEAEB2', textTransform: 'uppercase' }}>
                        Match Events (Goals, Assists, Cards)
                      </span>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                        <select className="form-input" value={newEvType} onChange={(e) => setNewEvType(e.target.value)} style={{ flex: '0 0 130px', padding: '6px 8px', fontSize: '12px' }}>
                          <option value="goal">⚽ Goal</option>
                          <option value="assist">🎯 Assist</option>
                          <option value="owngoal">⚽ Own Goal</option>
                          <option value="yellow">🟨 Yellow Card</option>
                          <option value="red">🟥 Red Card</option>
                          <option value="sub">🔄 Substitution</option>
                        </select>
                        <select className="form-input" value={newEvSide} onChange={(e) => setNewEvSide(e.target.value)} style={{ flex: '0 0 150px', padding: '6px 8px', fontSize: '12px' }}>
                          <option value="home">{f.home_team_name}</option>
                          <option value="away">{f.away_team_name}</option>
                        </select>
                        <input
                          type="text"
                          className="form-input"
                          value={newEvPlayer}
                          onChange={(e) => setNewEvPlayer(e.target.value)}
                          placeholder="Player name…"
                          style={{ flex: '1 1 160px', padding: '6px 8px', fontSize: '12px' }}
                        />
                        <input
                          type="text"
                          className="form-input"
                          value={newEvMinute}
                          onChange={(e) => setNewEvMinute(e.target.value)}
                          placeholder="Min (e.g. 42)"
                          style={{ flex: '0 0 90px', padding: '6px 8px', fontSize: '12px' }}
                        />
                        <button
                          type="button"
                          onClick={handleAddEvent}
                          style={{
                            background: '#5AC8FA',
                            color: '#16201B',
                            border: 'none',
                            borderRadius: '8px',
                            padding: '6px 12px',
                            fontWeight: 800,
                            fontSize: '12px',
                            cursor: 'pointer',
                          }}
                        >
                          + Add
                        </button>
                      </div>

                      {editEvents.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '4px' }}>
                          {editEvents.map((ev) => {
                            const meta = EVENT_META[ev.type] || EVENT_META.goal;
                            return (
                              <span
                                key={ev.id}
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '5px',
                                  background: '#1C1C1E',
                                  border: '1px solid rgba(255,255,255,0.12)',
                                  borderRadius: '999px',
                                  padding: '3px 9px',
                                  fontSize: '11.5px',
                                }}
                              >
                                {meta.icon} {ev.player_name} {ev.minute ? `(${ev.minute}')` : ''}
                                <button
                                  type="button"
                                  onClick={() => handleRemoveEvent(ev.id)}
                                  style={{ background: 'none', border: 'none', color: '#FF6961', cursor: 'pointer', fontWeight: 900 }}
                                >
                                  ×
                                </button>
                              </span>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    <div>
                      <label style={{ display: 'block', fontSize: '11px', color: '#8E8E93', marginBottom: '3px' }}>Match Report / Coach Notes</label>
                      <textarea
                        rows={2}
                        className="form-input"
                        value={editNotes}
                        onChange={(e) => setEditNotes(e.target.value)}
                        placeholder="Key takeaways, standout performers, tactical notes…"
                      />
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.15)', color: '#C7C7CC', borderRadius: '8px', padding: '7px 14px', cursor: 'pointer' }}
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={savingEdit}
                        onClick={() => handleSaveMatchUpdate(f.id)}
                        className="stat-btn"
                        style={{ background: '#30D158', color: '#16201B', fontWeight: 800, padding: '7px 16px' }}
                      >
                        {savingEdit ? 'Saving…' : 'Save Changes'}
                      </button>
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
