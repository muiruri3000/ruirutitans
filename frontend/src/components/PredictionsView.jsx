import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { api } from '../api/client';

const TYPE_LABELS = {
  preseason: 'Preseason',
  midseason: 'Midseason',
  ai_model: 'AI / Projection',
  fan: 'Fan / Community',
};

export default function PredictionsView({
  categories = {},
  activeCategoryKey = '',
  cmsUser = null,
  playerUser = null,
  onOpenAuthModal = null,
}) {
  const categoryList = useMemo(() => Object.values(categories || {}), [categories]);
  const [selectedKey, setSelectedKey] = useState(
    activeCategoryKey || (categoryList[0]?.key ?? '')
  );
  const [filterType, setFilterType] = useState('all');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [actual, setActual] = useState(null);
  const [predictions, setPredictions] = useState([]);
  const [expandedIds, setExpandedIds] = useState({});

  // Form state
  const [showForm, setShowForm] = useState(false);
  const [predictorName, setPredictorName] = useState(
    cmsUser?.username || playerUser?.name || playerUser?.username || ''
  );
  const [predictionType, setPredictionType] = useState('preseason');
  const [orderedTeams, setOrderedTeams] = useState([]);
  const [predictedTopScorer, setPredictedTopScorer] = useState('');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState('');

  const isCms = Boolean(cmsUser);
  const isLoggedIn = Boolean(cmsUser || playerUser);

  useEffect(() => {
    if (activeCategoryKey && categories[activeCategoryKey] && !selectedKey) {
      setSelectedKey(activeCategoryKey);
    }
  }, [activeCategoryKey, categories, selectedKey]);

  useEffect(() => {
    if (!predictorName) {
      const fallback = cmsUser?.username || playerUser?.name || playerUser?.username || '';
      if (fallback) setPredictorName(fallback);
    }
  }, [cmsUser, playerUser, predictorName]);

  const selectedCategory = categories[selectedKey] || categoryList[0] || null;

  const categoryPlayers = useMemo(() => {
    if (!selectedCategory?.teams) return [];
    const names = [];
    selectedCategory.teams.forEach((t) => {
      (t.players || []).forEach((p) => {
        if (p?.name && !p.isUnknown) names.push(p.name);
      });
    });
    return Array.from(new Set(names)).sort((a, b) => a.localeCompare(b));
  }, [selectedCategory]);

  useEffect(() => {
    if (selectedCategory?.teams) {
      setOrderedTeams(selectedCategory.teams.map((t) => t.name));
    } else {
      setOrderedTeams([]);
    }
  }, [selectedCategory]);

  const loadPredictions = useCallback(async () => {
    if (!selectedKey) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.predictions.list(selectedKey, filterType);
      setActual(res.actual || null);
      setPredictions(Array.isArray(res.predictions) ? res.predictions : []);
    } catch (err) {
      setError(err.message || 'Could not load season predictions.');
    } finally {
      setLoading(false);
    }
  }, [selectedKey, filterType]);

  useEffect(() => {
    loadPredictions();
  }, [loadPredictions]);

  const moveTeam = (idx, dir) => {
    const nextIdx = idx + dir;
    if (nextIdx < 0 || nextIdx >= orderedTeams.length) return;
    setOrderedTeams((prev) => {
      const copy = [...prev];
      const [item] = copy.splice(idx, 1);
      copy.splice(nextIdx, 0, item);
      return copy;
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedKey) return;
    setSubmitting(true);
    setSubmitMsg('');
    setError('');
    try {
      await api.predictions.create(selectedKey, {
        predictor_name: predictorName.trim(),
        prediction_type: predictionType,
        predicted_standings: orderedTeams,
        predicted_champion: orderedTeams[0] || '',
        predicted_top_four: orderedTeams.slice(0, 4),
        predicted_bottom_two: orderedTeams.length >= 2 ? orderedTeams.slice(-2) : [],
        predicted_top_scorer: predictedTopScorer.trim(),
        notes: notes.trim(),
      });
      setSubmitMsg('Prediction saved and scored against live standings.');
      setPredictedTopScorer('');
      setNotes('');
      setShowForm(false);
      await loadPredictions();
    } catch (err) {
      setError(err.message || 'Failed to save prediction.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (predictionId) => {
    if (!isCms || !selectedKey) return;
    try {
      await api.predictions.remove(selectedKey, predictionId);
      await loadPredictions();
    } catch (err) {
      setError(err.message || 'Failed to delete prediction.');
    }
  };

  const sortedPredictions = useMemo(() => {
    return [...predictions].sort((a, b) => {
      const sa = a.evaluation?.overall_accuracy_score ?? -1;
      const sb = b.evaluation?.overall_accuracy_score ?? -1;
      return sb - sa;
    });
  }, [predictions]);

  return (
    <section
      style={{
        maxWidth: '1120px',
        margin: '0 auto',
        padding: '16px',
        display: 'flex',
        flexDirection: 'column',
        gap: '16px',
      }}
    >
      {/* Header & Controls */}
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
            🎯 SEASON PREDICTIONS &amp; ACCURACY
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '12.5px', color: '#8E8E93' }}>
            Record preseason or midseason table &amp; top-scorer forecasts and score them automatically against official results.
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' }}>
          <select
            className="form-input"
            value={selectedKey}
            onChange={(e) => setSelectedKey(e.target.value)}
            style={{ minWidth: '180px', padding: '7px 10px', fontSize: '12.5px' }}
          >
            {categoryList.map((cat) => (
              <option key={cat.key} value={cat.key}>
                {cat.label}
              </option>
            ))}
          </select>

          <select
            className="form-input"
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            style={{ minWidth: '140px', padding: '7px 10px', fontSize: '12.5px' }}
          >
            <option value="all">All Types</option>
            <option value="preseason">Preseason</option>
            <option value="midseason">Midseason</option>
            <option value="ai_model">AI / Projection</option>
            <option value="fan">Fan / Community</option>
          </select>

          {isLoggedIn ? (
            <button
              type="button"
              className="stat-btn"
              onClick={() => setShowForm((v) => !v)}
              style={{
                background: showForm ? '#2C2C2E' : '#FF9500',
                color: showForm ? '#FFFFFF' : '#16201B',
                fontWeight: 800,
                padding: '8px 14px',
                fontSize: '12.5px',
              }}
            >
              {showForm ? '✕ Close Form' : '+ Add Prediction'}
            </button>
          ) : (
            <button
              type="button"
              className="stat-btn"
              onClick={() => onOpenAuthModal && onOpenAuthModal('player')}
              style={{
                background: '#1C1C1E',
                border: '1px solid #FF9500',
                color: '#FF9500',
                fontWeight: 700,
                padding: '8px 14px',
                fontSize: '12.5px',
              }}
            >
              Sign In to Submit
            </button>
          )}
        </div>
      </div>

      {/* Actual Season Snapshot */}
      {actual && (
        <div
          style={{
            background: '#121212',
            border: '1px solid rgba(48, 209, 88, 0.25)',
            borderRadius: '12px',
            padding: '14px 16px',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
            gap: '12px',
          }}
        >
          <div>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Fixtures Progress</div>
            <div style={{ fontSize: '16px', fontWeight: 800, color: '#FFFFFF', marginTop: '2px' }}>
              {actual.played_fixtures} / {actual.total_fixtures}{' '}
              <span style={{ fontSize: '11px', color: actual.all_fixtures_played ? '#30D158' : '#FF9500' }}>
                {actual.all_fixtures_played ? '(All Played)' : '(In Progress)'}
              </span>
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>
              {actual.all_fixtures_played || actual.is_ended ? 'Final Leader / Champion' : 'Current Leader'}
            </div>
            <div style={{ fontSize: '16px', fontWeight: 800, color: '#FF9500', marginTop: '2px' }}>
              {actual.actual_champion || 'TBD'}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Top Scorer</div>
            <div style={{ fontSize: '15px', fontWeight: 700, color: '#30D158', marginTop: '2px' }}>
              {actual.actual_top_scorers?.length
                ? actual.actual_top_scorers.map((s) => `${s.player_name} (${s.goals})`).join(', ')
                : 'None yet'}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase' }}>Top 4</div>
            <div style={{ fontSize: '12.5px', fontWeight: 600, color: '#E5E5EA', marginTop: '3px' }}>
              {(actual.actual_top_four || []).join(', ') || '—'}
            </div>
          </div>
        </div>
      )}

      {error && (
        <div
          style={{
            background: 'rgba(239,68,68,0.15)',
            border: '1px solid #EF4444',
            color: '#FCA5A5',
            borderRadius: '10px',
            padding: '10px 14px',
            fontSize: '13px',
          }}
        >
          {error}
        </div>
      )}

      {submitMsg && (
        <div
          style={{
            background: 'rgba(48,209,88,0.15)',
            border: '1px solid #30D158',
            color: '#86EFAC',
            borderRadius: '10px',
            padding: '10px 14px',
            fontSize: '13px',
          }}
        >
          {submitMsg}
        </div>
      )}

      {/* Submit New Prediction Form */}
      {showForm && isLoggedIn && (
        <form
          onSubmit={handleSubmit}
          style={{
            background: '#161618',
            border: '1px solid rgba(255,149,0,0.35)',
            borderRadius: '14px',
            padding: '18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '14px',
          }}
        >
          <div style={{ fontSize: '15px', fontWeight: 800, color: '#FF9500' }}>
            Submit Season Prediction — {selectedCategory?.label}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Predictor / Panel Name *
              </label>
              <input
                type="text"
                className="form-input"
                required
                value={predictorName}
                onChange={(e) => setPredictorName(e.target.value)}
                placeholder="e.g. Preseason Panel, Coach Dave"
              />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Prediction Type
              </label>
              <select
                className="form-input"
                value={predictionType}
                onChange={(e) => setPredictionType(e.target.value)}
              >
                <option value="preseason">Preseason</option>
                <option value="midseason">Midseason</option>
                <option value="ai_model">AI / Projection Snapshot</option>
                <option value="fan">Fan / Community</option>
              </select>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
                Predicted Top Scorer
              </label>
              <input
                type="text"
                className="form-input"
                list="prediction-player-list"
                value={predictedTopScorer}
                onChange={(e) => setPredictedTopScorer(e.target.value)}
                placeholder="e.g. Aizo"
              />
              <datalist id="prediction-player-list">
                {categoryPlayers.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
            </div>
          </div>

          {/* Interactive Table Order */}
          <div>
            <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '6px' }}>
              Predicted Final Table Order (Champion = #1, Top 4 = #1–#4, Bottom 2 = last two)
            </label>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {orderedTeams.map((teamName, idx) => (
                <div
                  key={teamName}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    background: '#121212',
                    border: '1px solid rgba(255,255,255,0.08)',
                    borderRadius: '8px',
                    padding: '7px 12px',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <span
                      style={{
                        width: '24px',
                        fontWeight: 800,
                        color: idx === 0 ? '#FF9500' : idx < 4 ? '#30D158' : idx >= orderedTeams.length - 2 ? '#FF453A' : '#8E8E93',
                      }}
                    >
                      #{idx + 1}
                    </span>
                    <span style={{ fontWeight: 700, color: '#FFFFFF', fontSize: '13px' }}>{teamName}</span>
                  </div>
                  <div style={{ display: 'flex', gap: '6px' }}>
                    <button
                      type="button"
                      disabled={idx === 0}
                      onClick={() => moveTeam(idx, -1)}
                      style={{
                        background: '#1C1C1E',
                        border: '1px solid rgba(255,255,255,0.12)',
                        color: idx === 0 ? '#555' : '#FFFFFF',
                        borderRadius: '6px',
                        padding: '2px 8px',
                        cursor: idx === 0 ? 'not-allowed' : 'pointer',
                      }}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      disabled={idx === orderedTeams.length - 1}
                      onClick={() => moveTeam(idx, 1)}
                      style={{
                        background: '#1C1C1E',
                        border: '1px solid rgba(255,255,255,0.12)',
                        color: idx === orderedTeams.length - 1 ? '#555' : '#FFFFFF',
                        borderRadius: '6px',
                        padding: '2px 8px',
                        cursor: idx === orderedTeams.length - 1 ? 'not-allowed' : 'pointer',
                      }}
                    >
                      ↓
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11.5px', color: '#8E8E93', marginBottom: '4px' }}>
              Notes / Rationale (optional)
            </label>
            <textarea
              className="form-input"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional reasoning or context for this prediction..."
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              style={{
                background: 'transparent',
                border: '1px solid rgba(255,255,255,0.15)',
                color: '#C7C7CC',
                borderRadius: '8px',
                padding: '8px 14px',
                cursor: 'pointer',
              }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="stat-btn"
              style={{
                background: '#30D158',
                color: '#16201B',
                fontWeight: 800,
                padding: '8px 16px',
              }}
            >
              {submitting ? 'Saving…' : 'Save Prediction'}
            </button>
          </div>
        </form>
      )}

      {/* Predictions Accuracy List */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: '32px', color: '#8E8E93' }}>Loading predictions…</div>
      ) : sortedPredictions.length === 0 ? (
        <div
          style={{
            textAlign: 'center',
            padding: '40px 20px',
            background: '#161618',
            borderRadius: '14px',
            border: '1px dashed rgba(255,255,255,0.12)',
            color: '#8E8E93',
          }}
        >
          <div style={{ fontSize: '30px', marginBottom: '8px' }}>🎯</div>
          <div style={{ fontSize: '15px', fontWeight: 700, color: '#E5E5EA' }}>
            No season predictions recorded yet for {selectedCategory?.label || selectedKey}.
          </div>
          <div style={{ fontSize: '12.5px', marginTop: '4px' }}>
            Add a preseason or midseason forecast to benchmark accuracy against official standings and top scorers.
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {sortedPredictions.map((pred) => {
            const ev = pred.evaluation || {};
            const isExpanded = Boolean(expandedIds[pred.id]);
            const score = ev.overall_accuracy_score;
            return (
              <div
                key={pred.id}
                style={{
                  background: '#161618',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: '14px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '12px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '16px', fontWeight: 800, color: '#FFFFFF' }}>{pred.predictor_name}</span>
                      <span
                        style={{
                          fontSize: '11px',
                          fontWeight: 700,
                          padding: '2px 8px',
                          borderRadius: '999px',
                          background: 'rgba(255,149,0,0.16)',
                          color: '#FF9500',
                        }}
                      >
                        {TYPE_LABELS[pred.prediction_type] || pred.prediction_type}
                      </span>
                    </div>
                    {pred.notes && (
                      <div style={{ fontSize: '12px', color: '#A1A1AA', marginTop: '4px' }}>{pred.notes}</div>
                    )}
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    {score != null && (
                      <div
                        style={{
                          background: score >= 70 ? 'rgba(48,209,88,0.18)' : score >= 45 ? 'rgba(255,149,0,0.18)' : 'rgba(255,69,58,0.18)',
                          border: `1px solid ${score >= 70 ? '#30D158' : score >= 45 ? '#FF9500' : '#FF453A'}`,
                          color: score >= 70 ? '#30D158' : score >= 45 ? '#FF9500' : '#FF453A',
                          borderRadius: '10px',
                          padding: '6px 12px',
                          fontWeight: 800,
                          fontSize: '14px',
                        }}
                      >
                        {score}% Accuracy
                      </div>
                    )}
                    {isCms && (
                      <button
                        type="button"
                        onClick={() => handleDelete(pred.id)}
                        style={{
                          background: 'rgba(239,68,68,0.12)',
                          border: '1px solid rgba(239,68,68,0.35)',
                          color: '#FCA5A5',
                          borderRadius: '8px',
                          padding: '6px 10px',
                          fontSize: '12px',
                          cursor: 'pointer',
                        }}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>

                {/* Accuracy Metrics Strip */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '8px' }}>
                  <div style={{ background: '#121212', borderRadius: '8px', padding: '8px 10px' }}>
                    <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>Champion Pick</div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: ev.champion_correct ? '#30D158' : ev.champion_correct === false ? '#FF453A' : '#E5E5EA' }}>
                      {ev.predicted_champion || '—'} {ev.champion_correct === true ? '✓' : ev.champion_correct === false ? '✗' : ''}
                    </div>
                  </div>
                  <div style={{ background: '#121212', borderRadius: '8px', padding: '8px 10px' }}>
                    <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>Top 4 Hits</div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: '#FFFFFF' }}>
                      {ev.top_four_total ? `${ev.top_four_hit_count}/${ev.top_four_total} (${ev.top_four_accuracy_pct}%)` : '—'}
                    </div>
                  </div>
                  <div style={{ background: '#121212', borderRadius: '8px', padding: '8px 10px' }}>
                    <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>Bottom 2 Hits</div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: '#FFFFFF' }}>
                      {ev.bottom_two_total ? `${ev.bottom_two_hit_count}/${ev.bottom_two_total} (${ev.bottom_two_accuracy_pct}%)` : '—'}
                    </div>
                  </div>
                  <div style={{ background: '#121212', borderRadius: '8px', padding: '8px 10px' }}>
                    <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>Top Scorer Pick</div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: ev.top_scorer_correct ? '#30D158' : ev.top_scorer_correct === false ? '#FF453A' : '#E5E5EA' }}>
                      {ev.predicted_top_scorer || '—'} {ev.top_scorer_correct === true ? '✓' : ev.top_scorer_correct === false ? '✗' : ''}
                    </div>
                  </div>
                  <div style={{ background: '#121212', borderRadius: '8px', padding: '8px 10px' }}>
                    <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>Avg Rank Error (MAE)</div>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: '#FFFFFF' }}>
                      {ev.mean_absolute_rank_error != null ? `${ev.mean_absolute_rank_error} pos (${ev.exact_position_matches} exact)` : '—'}
                    </div>
                  </div>
                </div>

                {/* Expandable Position-by-Position Breakdown */}
                {(ev.team_comparisons || []).length > 0 && (
                  <div>
                    <button
                      type="button"
                      onClick={() => setExpandedIds((prev) => ({ ...prev, [pred.id]: !prev[pred.id] }))}
                      style={{
                        background: 'none',
                        border: 'none',
                        color: '#FF9500',
                        fontSize: '12px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        padding: 0,
                      }}
                    >
                      {isExpanded ? '▾ Hide Position Breakdown' : '▸ View Position-by-Position Breakdown'}
                    </button>

                    {isExpanded && (
                      <div style={{ overflowX: 'auto', marginTop: '8px' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                          <thead>
                            <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.1)', color: '#8E8E93', textAlign: 'left' }}>
                              <th style={{ padding: '6px 8px' }}>Team</th>
                              <th style={{ padding: '6px 8px' }}>Predicted</th>
                              <th style={{ padding: '6px 8px' }}>Actual</th>
                              <th style={{ padding: '6px 8px' }}>Variance</th>
                            </tr>
                          </thead>
                          <tbody>
                            {ev.team_comparisons.map((row) => (
                              <tr key={`${pred.id}-${row.team_name}`} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                                <td style={{ padding: '6px 8px', fontWeight: 700, color: '#FFFFFF' }}>{row.team_name}</td>
                                <td style={{ padding: '6px 8px', color: '#C7C7CC' }}>#{row.predicted_rank}</td>
                                <td style={{ padding: '6px 8px', color: '#FFFFFF' }}>
                                  {row.actual_rank != null ? `#${row.actual_rank}` : 'Unmatched'}
                                </td>
                                <td
                                  style={{
                                    padding: '6px 8px',
                                    fontWeight: 700,
                                    color: row.exact_match ? '#30D158' : row.rank_delta > 0 ? '#64D2FF' : '#FF9500',
                                  }}
                                >
                                  {row.actual_rank == null
                                    ? '—'
                                    : row.exact_match
                                    ? 'Exact ✓'
                                    : row.rank_delta > 0
                                    ? `+${row.rank_delta} (overperformed)`
                                    : `${row.rank_delta} (underperformed)`}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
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
