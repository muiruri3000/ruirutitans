import React, { useState, useEffect, useMemo, useCallback } from 'react';
import VisitorReactionsSection from './VisitorReactionsSection';
import { api } from '../api/client';
import {
  formatFriendlyDate,
  compareFixturesByDate,
  getOptimizedMediaUrl,
} from '../utils/friendlyDate';

const JERSEY_ROWS = [
  {
    key: 'u13',
    label: 'U13 JERSEY PHOTOS',
    tag: 'UNDER-13 YOUTH ACADEMY',
    accent: '#5CD685',
    speed: 3200,
    speedLabel: '3.2s',
  },
  {
    key: 'u15',
    label: 'U15 JERSEY PHOTOS',
    tag: 'UNDER-15 JUNIOR TITANS',
    accent: '#4FA8FF',
    speed: 4200,
    speedLabel: '4.2s',
  },
  {
    key: 'u17',
    label: 'U17 JERSEY PHOTOS',
    tag: 'UNDER-17 ELITE COLTS',
    accent: '#FF9500',
    speed: 5400,
    speedLabel: '5.4s',
  },
  {
    key: 'wazae',
    label: 'WAZAE JERSEY PHOTOS',
    tag: 'WAZAE VETERANS & LEGENDS',
    accent: '#FF9F5A',
    speed: 6800,
    speedLabel: '6.8s',
  },
];

function JerseyRowCarousel({
  row,
  rowIndex = 0,
  deferMediaUntilHydrated = false,
  photos = [],
  onPhotoClick,
  isCmsMode,
  cmsUser,
  onNavigateManageHomepage,
}) {
  const [isMobile, setIsMobile] = useState(() => {
    if (typeof window !== 'undefined') return window.innerWidth <= 640;
    return false;
  });

  useEffect(() => {
    const handleResize = () => setIsMobile(window.innerWidth <= 640);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // On mobile show 1 kit per view; on tablet/desktop show 2 kits per view so it always carousels
  const pageSize = isMobile ? 1 : 2;
  const pages = useMemo(() => {
    if (!photos || photos.length === 0) return [];
    const chunks = [];
    for (let i = 0; i < photos.length; i += pageSize) {
      chunks.push(photos.slice(i, i + pageSize));
    }
    return chunks;
  }, [photos, pageSize]);

  const [activePageIdx, setActivePageIdx] = useState(0);
  const [loadedPages, setLoadedPages] = useState(() => new Set([0]));
  const [isPaused, setIsPaused] = useState(false);
  const [touchStartX, setTouchStartX] = useState(null);

  useEffect(() => {
    if (pages.length === 0) return;
    setLoadedPages((prev) => {
      const nextIdx = (activePageIdx + 1) % pages.length;
      if (prev.has(activePageIdx) && (activePageIdx === 0 || prev.has(nextIdx))) return prev;
      const next = new Set(prev);
      next.add(activePageIdx);
      if (activePageIdx > 0) next.add(nextIdx);
      return next;
    });
  }, [activePageIdx, pages.length]);

  useEffect(() => {
    if (deferMediaUntilHydrated || pages.length <= 1) return;
    const t = setTimeout(() => {
      setLoadedPages((prev) => {
        if (prev.has(1)) return prev;
        const next = new Set(prev);
        next.add(1);
        return next;
      });
    }, 2800 + rowIndex * 400);
    return () => clearTimeout(t);
  }, [deferMediaUntilHydrated, pages.length, rowIndex]);

  // Auto-advance carousel smoothly at row's specific speed
  useEffect(() => {
    if (pages.length <= 1 || isPaused) return;
    const timer = setInterval(() => {
      setActivePageIdx((prev) => (prev + 1) % pages.length);
    }, row.speed || 4000);
    return () => clearInterval(timer);
  }, [pages.length, isPaused, row.speed]);

  // Clamp activePageIdx if pages change
  useEffect(() => {
    if (activePageIdx >= pages.length && pages.length > 0) {
      setActivePageIdx(0);
    }
  }, [pages.length, activePageIdx]);

  const handlePrev = () => {
    if (pages.length <= 1) return;
    setActivePageIdx((prev) => (prev - 1 + pages.length) % pages.length);
  };

  const handleNext = () => {
    if (pages.length <= 1) return;
    setActivePageIdx((prev) => (prev + 1) % pages.length);
  };

  const handleTouchStart = (e) => {
    if (e.touches && e.touches.length > 0) {
      setTouchStartX(e.touches[0].clientX);
    }
  };

  const handleTouchEnd = (e) => {
    if (touchStartX === null || !e.changedTouches || e.changedTouches.length === 0) return;
    const diff = touchStartX - e.changedTouches[0].clientX;
    if (Math.abs(diff) > 35 && pages.length > 1) {
      if (diff > 0) handleNext();
      else handlePrev();
    }
    setTouchStartX(null);
  };

  return (
    <section
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      style={{
        background: '#121212',
        border: '1px solid rgba(255, 255, 255, 0.1)',
        borderRadius: '16px',
        padding: '20px',
        boxShadow: '0 10px 24px rgba(0, 0, 0, 0.22)',
        display: 'flex',
        flexDirection: 'column',
        gap: '16px',
      }}
    >
      {/* 1. Header Bar: Tag, Label, Speed Badge, Controls, Upload - NO DESCRIPTION */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          paddingBottom: '12px',
          borderBottom: '1px solid #1C1C1E',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <span
            style={{
              fontSize: '10px',
              fontWeight: 800,
              padding: '3px 10px',
              borderRadius: '999px',
              background: 'rgba(255, 149, 0, 0.15)',
              color: row.accent,
              border: `1px solid ${row.accent}`,
              letterSpacing: '0.1em',
            }}
          >
            👕 {row.tag}
          </span>
          <h2
            className="scoreboard"
            style={{
              fontSize: '22px',
              color: '#FFFFFF',
              margin: 0,
              letterSpacing: '0.04em',
            }}
          >
            {row.label}
          </h2>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          {/* Speed Indicator Badge */}
          {pages.length > 1 && (
            <span
              style={{
                fontSize: '11px',
                fontWeight: 700,
                padding: '4px 10px',
                borderRadius: '999px',
                background: isPaused ? 'rgba(245, 158, 11, 0.15)' : 'rgba(92, 214, 133, 0.15)',
                color: isPaused ? '#FF9F0A' : row.accent,
                border: `1px solid ${isPaused ? 'rgba(245, 158, 11, 0.4)' : row.accent}`,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
              }}
              title={`Recycles 4 kits every ${row.speedLabel}`}
            >
              <span
                style={{
                  width: '6px',
                  height: '6px',
                  borderRadius: '50%',
                  background: isPaused ? '#F59E0B' : '#5CD685',
                  display: 'inline-block',
                }}
              />
              {isPaused ? 'Paused' : `Auto-Slide: ${row.speedLabel}`}
            </span>
          )}

          {/* Play/Pause Toggle */}
          {pages.length > 1 && (
            <button
              type="button"
              onClick={() => setIsPaused(!isPaused)}
              style={{
                background: '#1C1C1E',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                color: '#EBEBF5',
                borderRadius: '8px',
                padding: '4px 8px',
                fontSize: '11px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
              title={isPaused ? 'Resume auto-sliding' : 'Pause auto-sliding'}
            >
              {isPaused ? '▶ Play' : '⏸ Pause'}
            </button>
          )}

          {/* Kit / page counter */}
          {photos.length > 0 && (
            <span
              style={{
                fontSize: '11px',
                fontWeight: 700,
                color: '#FF9500',
                background: '#121212',
                padding: '4px 8px',
                borderRadius: '6px',
                border: '1px solid rgba(255, 255, 255, 0.1)',
              }}
            >
              {pages.length > 1
                ? `${activePageIdx * pageSize + 1}–${Math.min((activePageIdx + 1) * pageSize, photos.length)} / ${photos.length}`
                : `${photos.length} Kits`}
            </span>
          )}

          {/* Prev & Next mini buttons in header */}
          {pages.length > 1 && (
            <div style={{ display: 'inline-flex', gap: '6px' }}>
              <button
                type="button"
                onClick={handlePrev}
                aria-label="Previous kits"
                style={{
                  background: '#1C1C1E',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  color: '#FFFFFF',
                  borderRadius: '6px',
                  minWidth: '30px',
                  minHeight: '30px',
                  padding: '4px 8px',
                  fontSize: '14px',
                  fontWeight: 900,
                  cursor: 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                ‹
              </button>
              <button
                type="button"
                onClick={handleNext}
                aria-label="Next kits"
                style={{
                  background: '#1C1C1E',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  color: '#FFFFFF',
                  borderRadius: '6px',
                  minWidth: '30px',
                  minHeight: '30px',
                  padding: '4px 8px',
                  fontSize: '14px',
                  fontWeight: 900,
                  cursor: 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                ›
              </button>
            </div>
          )}

          {(isCmsMode || cmsUser) && (
            <button
              type="button"
              onClick={onNavigateManageHomepage}
              style={{
                background: '#1C1C1E',
                color: '#FF9500',
                border: '1px solid #FF9500',
                borderRadius: '8px',
                padding: '6px 12px',
                fontSize: '11.5px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              + Upload {row.key.toUpperCase()} Jersey
            </button>
          )}
        </div>
      </div>

      {/* 2. Carousel Viewport: Displays 4 kits concurrently */}
      {photos.length === 0 ? (
        <div
          style={{
            padding: '24px',
            textAlign: 'center',
            color: '#8E8E93',
            border: '1px dashed rgba(255, 255, 255, 0.1)',
            borderRadius: '10px',
            fontSize: '12.5px',
          }}
        >
          No {row.label} uploaded yet.
        </div>
      ) : (
        <div
          style={{
            position: 'relative',
            overflow: 'hidden',
            borderRadius: '14px',
          }}
          onTouchStart={handleTouchStart}
          onTouchEnd={handleTouchEnd}
        >
          {/* Sliding Track (Pages of 4) */}
          <div
            style={{
              display: 'flex',
              width: '100%',
              transition: 'transform 0.55s cubic-bezier(0.22, 1, 0.36, 1)',
              transform: `translateX(-${activePageIdx * 100}%)`,
            }}
          >
            {pages.map((group, pageIndex) => (
              <div
                key={pageIndex}
                style={{
                  flex: '0 0 100%',
                  minWidth: '100%',
                  boxSizing: 'border-box',
                  display: 'grid',
                  gridTemplateColumns: `repeat(${group.length}, minmax(0, 1fr))`,
                  gap: '16px',
                  padding: '2px',
                }}
              >
                {group.map((item, idx) => (
                  <div
                    key={item.id || idx}
                    className="jersey-card-hover"
                    style={{
                      background: '#121212',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: '12px',
                      overflow: 'hidden',
                      display: 'flex',
                      flexDirection: 'column',
                      boxShadow: '0 6px 16px rgba(0, 0, 0, 0.25)',
                    }}
                  >
                    {/* Photo Display Column */}
                    <div
                      className="dark-locked-surface"
                      onClick={() => onPhotoClick && onPhotoClick(item)}
                      style={{
                        position: 'relative',
                        height: '210px',
                        background: 'radial-gradient(circle at center, rgba(255, 149, 0, 0.12) 0%, #121212 80%)',
                        overflow: 'hidden',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        cursor: 'pointer',
                        borderBottom: '1px solid rgba(43, 87, 70, 0.4)',
                        padding: '12px',
                      }}
                      title="Click to view full-size photo"
                    >
                      {!deferMediaUntilHydrated && (pageIndex === 0 || loadedPages.has(pageIndex)) && (
                        <img
                          src={getOptimizedMediaUrl(item.image, 480)}
                          alt={`${row.tag} — ${item.title}`}
                          width="480"
                          height="360"
                          loading={rowIndex === 0 && pageIndex === 0 ? 'eager' : 'lazy'}
                          decoding="async"
                          style={{
                            maxWidth: '100%',
                            maxHeight: '100%',
                            width: 'auto',
                            height: 'auto',
                            objectFit: 'contain',
                            display: 'block',
                            transition: 'transform 0.25s ease',
                          }}
                        />
                      )}
                      {item.badge && (
                        <span
                          style={{
                            position: 'absolute',
                            top: '10px',
                            right: '10px',
                            background: 'rgba(8, 32, 24, 0.94)',
                            color: '#FF9500',
                            border: '1px solid rgba(255, 149, 0, 0.55)',
                            fontSize: '9px',
                            fontWeight: 800,
                            padding: '3px 8px',
                            borderRadius: '999px',
                            letterSpacing: '0.08em',
                          }}
                        >
                          {item.badge}
                        </span>
                      )}
                      <span
                        style={{
                          position: 'absolute',
                          bottom: '8px',
                          right: '8px',
                          background: 'rgba(8, 32, 24, 0.92)',
                          color: '#E5E7EB',
                          fontSize: '9.5px',
                          padding: '2px 7px',
                          borderRadius: '5px',
                          border: '1px solid #1C1C1E',
                        }}
                      >
                        🔍 Zoom
                      </span>
                    </div>

                    {/* Card Content: Title & Fullscreen button - NO DESCRIPTIONS */}
                    <div
                      style={{
                        padding: '12px 14px 14px',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '8px',
                        flex: 1,
                        justifyContent: 'space-between',
                      }}
                    >
                      <h3
                        className="scoreboard"
                        style={{
                          fontSize: '16px',
                          color: '#FFFFFF',
                          margin: 0,
                          letterSpacing: '0.03em',
                          lineHeight: 1.25,
                        }}
                      >
                        {item.title}
                      </h3>

                      <button
                        type="button"
                        onClick={() => onPhotoClick && onPhotoClick(item)}
                        style={{
                          background: '#1C1C1E',
                          color: '#FFFFFF',
                          border: '1px solid rgba(255, 255, 255, 0.1)',
                          borderRadius: '6px',
                          padding: '6px 10px',
                          minHeight: '32px',
                          fontSize: '11px',
                          fontWeight: 700,
                          cursor: 'pointer',
                          width: '100%',
                          textAlign: 'center',
                          transition: 'transform 0.18s ease, opacity 0.18s ease',
                        }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.background = '#FF9500';
                          e.currentTarget.style.color = '#10221B';
                          e.currentTarget.style.borderColor = '#FF9500';
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.background = '#1C1C1E';
                          e.currentTarget.style.color = '#FFFFFF';
                          e.currentTarget.style.borderColor = 'rgba(255, 255, 255, 0.1)';
                        }}
                      >
                        🔍 View Fullscreen
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            ))}
          </div>

          {/* Carousel Left & Right Arrow Floating Buttons */}
          {pages.length > 1 && (
            <>
              <button
                type="button"
                aria-label="Previous kits"
                onClick={handlePrev}
                style={{
                  position: 'absolute',
                  left: '12px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  width: '42px',
                  height: '42px',
                  borderRadius: '50%',
                  background: 'rgba(18, 18, 18, 0.88)',
                  backdropFilter: 'blur(16px)',
                  WebkitBackdropFilter: 'blur(16px)',
                  border: '1px solid rgba(255, 255, 255, 0.2)',
                  color: '#FFFFFF',
                  cursor: 'pointer',
                  fontWeight: 900,
                  fontSize: '20px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  zIndex: 4,
                  boxShadow: '0 8px 24px rgba(0,0,0,0.6)',
                  transition: 'transform 0.15s ease, background 0.15s ease',
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.background = 'rgba(255, 149, 0, 0.9)';
                  e.currentTarget.style.color = '#000000';
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.background = 'rgba(18, 18, 18, 0.88)';
                  e.currentTarget.style.color = '#FFFFFF';
                }}
              >
                ‹
              </button>
              <button
                type="button"
                aria-label="Next kits"
                onClick={handleNext}
                style={{
                  position: 'absolute',
                  right: '12px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  width: '42px',
                  height: '42px',
                  borderRadius: '50%',
                  background: 'rgba(18, 18, 18, 0.88)',
                  backdropFilter: 'blur(16px)',
                  WebkitBackdropFilter: 'blur(16px)',
                  border: '1px solid rgba(255, 255, 255, 0.2)',
                  color: '#FFFFFF',
                  cursor: 'pointer',
                  fontWeight: 900,
                  fontSize: '20px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  zIndex: 4,
                  boxShadow: '0 8px 24px rgba(0,0,0,0.6)',
                  transition: 'transform 0.15s ease, background 0.15s ease',
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.background = 'rgba(255, 149, 0, 0.9)';
                  e.currentTarget.style.color = '#000000';
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.background = 'rgba(18, 18, 18, 0.88)';
                  e.currentTarget.style.color = '#FFFFFF';
                }}
              >
                ›
              </button>
            </>
          )}
        </div>
      )}

      {/* 3. Page Dots Indicators */}
      {pages.length > 1 && (
        <div
          style={{
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            gap: '4px',
            paddingTop: '4px',
          }}
        >
          {pages.map((_, pIdx) => {
            const isActive = pIdx === activePageIdx;
            return (
              <button
                key={pIdx}
                type="button"
                aria-label={`Go to kit page ${pIdx + 1}`}
                aria-current={isActive ? 'true' : undefined}
                onClick={() => setActivePageIdx(pIdx)}
                style={{
                  minWidth: '28px',
                  minHeight: '28px',
                  border: 'none',
                  background: 'transparent',
                  cursor: 'pointer',
                  padding: '0 2px',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <span
                  aria-hidden="true"
                  className="carousel-dot-indicator"
                  style={{
                    width: '22px',
                    height: '8px',
                    borderRadius: '999px',
                    background: isActive ? '#FF9500' : 'rgba(142, 142, 147, 0.5)',
                    transform: isActive ? 'scaleX(1)' : 'scaleX(0.36)',
                    transition: 'transform 0.2s ease, opacity 0.2s ease',
                    display: 'block',
                  }}
                />
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}

const FIXTURE_CATEGORIES = [
  { key: 'all', label: 'All' },
  { key: 'internal', label: 'Internal', color: '#A67CFF', bg: 'rgba(166, 124, 255, 0.16)' },
  { key: 'friendly', label: 'Friendly', color: '#4FA8FF', bg: 'rgba(79, 168, 255, 0.16)' },
  { key: 'tournament', label: 'Tournament', color: '#FF9F5A', bg: 'rgba(255, 159, 90, 0.16)' },
  { key: 'league', label: 'League', color: '#5CD685', bg: 'rgba(92, 214, 133, 0.16)' },
  { key: 'cup', label: 'Cup', color: '#FF9500', bg: 'rgba(255, 149, 0, 0.18)' },
];

export default function ClubHomeView({
  homepageData,
  deferMediaUntilHydrated = false,
  categoriesData,
  isCmsMode,
  cmsUser,
  playerUser = null,
  onNavigateChampionship,
  onNavigateFriendlies,
  onNavigateHighlights,
  onNavigateArchives,
  onNavigateManageHomepage,
  onUpdateHomepage,
  onSelectTeam,
}) {
  const slides = homepageData?.carousel?.length ? homepageData.carousel : [];
  const jerseys = homepageData?.jerseys || {};
  const customFixtures = homepageData?.upcoming_fixtures || [];
  const canAddFixtures = Boolean(cmsUser || playerUser?.permissions?.manage_fixtures);

  const [activeMainIdx, setActiveMainIdx] = useState(0);
  const [loadedMainSlides, setLoadedMainSlides] = useState(() => new Set([0]));
  const [isPaused, setIsPaused] = useState(false);

  useEffect(() => {
    if (slides.length === 0) return;
    setLoadedMainSlides((prev) => {
      const nextIdx = (activeMainIdx + 1) % slides.length;
      if (prev.has(activeMainIdx) && (activeMainIdx === 0 || prev.has(nextIdx))) return prev;
      const next = new Set(prev);
      next.add(activeMainIdx);
      if (activeMainIdx > 0) next.add(nextIdx);
      return next;
    });
  }, [activeMainIdx, slides.length]);

  useEffect(() => {
    if (deferMediaUntilHydrated || slides.length <= 1) return;
    const t = setTimeout(() => {
      setLoadedMainSlides((prev) => {
        if (prev.has(1)) return prev;
        const next = new Set(prev);
        next.add(1);
        return next;
      });
    }, 2800);
    return () => clearTimeout(t);
  }, [deferMediaUntilHydrated, slides.length]);
  const [selectedFixtureCat, setSelectedFixtureCat] = useState('all');
  const [showAllFixtures, setShowAllFixtures] = useState(false);
  const [lightboxImage, setLightboxImage] = useState(null);
  const [mainTouchStartX, setMainTouchStartX] = useState(null);

  // Live FriendlyFixture records from /api/friendlies/
  const [dbFriendlies, setDbFriendlies] = useState([]);
  const [showQuickAddFixture, setShowQuickAddFixture] = useState(false);
  const [qfCategory, setQfCategory] = useState('friendly');
  const [qfAgeGroup, setQfAgeGroup] = useState('all');
  const [qfTitle, setQfTitle] = useState('');
  const [qfHome, setQfHome] = useState('Ruiru Titans FC');
  const [qfAway, setQfAway] = useState('');
  const [qfDate, setQfDate] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  });
  const [qfTime, setQfTime] = useState('15:00');
  const [qfVenue, setQfVenue] = useState('Thoome Pri.');
  const [qfSaving, setQfSaving] = useState(false);
  const [qfFeedback, setQfFeedback] = useState(null);

  // Inline Edit / Move Date state for Friendly cards right on the Homepage
  const [editingFriendlyId, setEditingFriendlyId] = useState(null);
  const [editingFriendlyMode, setEditingFriendlyMode] = useState('move'); // 'move' | 'edit'
  const [efHome, setEfHome] = useState('');
  const [efAway, setEfAway] = useState('');
  const [efTitle, setEfTitle] = useState('');
  const [efDate, setEfDate] = useState('');
  const [efTime, setEfTime] = useState('');
  const [efVenue, setEfVenue] = useState('');
  const [efSaving, setEfSaving] = useState(false);

  const openHomepageFriendlyEditor = (fr, mode = 'move') => {
    setQfFeedback(null);
    setEditingFriendlyId(fr.id);
    setEditingFriendlyMode(mode);
    setEfHome(fr.home_team_name || '');
    setEfAway(fr.away_team_name || '');
    setEfTitle(fr.title || '');
    setEfDate(fr.match_date || '');
    setEfTime(fr.kickoff_time || '');
    setEfVenue(fr.venue || 'Thoome Pri.');
  };

  const handleSaveHomepageFriendlyEdit = async (friendlyId) => {
    if (!efDate) {
      setQfFeedback({ type: 'error', text: 'Please pick a valid match date.' });
      return;
    }
    if (editingFriendlyMode === 'edit' && (!efHome.trim() || !efAway.trim())) {
      setQfFeedback({ type: 'error', text: 'Both Home and Away team names are required.' });
      return;
    }
    setEfSaving(true);
    setQfFeedback(null);
    try {
      const payload =
        editingFriendlyMode === 'move'
          ? {
              match_date: efDate,
              kickoff_time: efTime.trim(),
              venue: efVenue.trim() || 'Thoome Pri.',
            }
          : {
              home_team_name: efHome.trim(),
              away_team_name: efAway.trim(),
              title: efTitle.trim() || 'Club Friendly',
              match_date: efDate,
              kickoff_time: efTime.trim(),
              venue: efVenue.trim() || 'Thoome Pri.',
            };
      await api.friendlies.update(friendlyId, payload);
      await loadUpcomingFriendlies();
      setEditingFriendlyId(null);
      setQfFeedback({
        type: 'success',
        text:
          editingFriendlyMode === 'move'
            ? `Moved fixture to ${formatFriendlyDate(efDate)}${efTime.trim() ? ` · ${efTime.trim()}` : ''}.`
            : 'Friendly fixture updated.',
      });
    } catch (err) {
      setQfFeedback({ type: 'error', text: err.message || 'Could not update fixture.' });
    } finally {
      setEfSaving(false);
    }
  };

  const loadUpcomingFriendlies = useCallback(async () => {
    try {
      const res = await api.friendlies.list({ status: 'upcoming' });
      setDbFriendlies(Array.isArray(res.fixtures) ? res.fixtures : []);
    } catch {
      // Keep UI resilient if endpoint unavailable
    }
  }, []);

  useEffect(() => {
    loadUpcomingFriendlies();
  }, [loadUpcomingFriendlies]);

  const handleQuickAddFixture = async (e) => {
    e.preventDefault();
    setQfFeedback(null);
    const home = qfHome.trim();
    const away = qfAway.trim();
    if (!home || !away) {
      setQfFeedback({ type: 'error', text: 'Please enter both Home and Away team names.' });
      return;
    }
    if (home.toLowerCase() === away.toLowerCase()) {
      setQfFeedback({ type: 'error', text: 'Home and Away teams must be different.' });
      return;
    }

    setQfSaving(true);
    try {
      if (qfCategory === 'friendly' || qfCategory === 'internal') {
        await api.friendlies.create({
          match_type: qfCategory === 'internal' ? 'internal' : 'external',
          age_group: qfAgeGroup,
          title: qfTitle.trim() || (qfCategory === 'internal' ? 'Internal Club Friendly' : 'Club Friendly'),
          home_team_name: home,
          away_team_name: away,
          match_date: qfDate,
          kickoff_time: qfTime.trim() || '15:00',
          venue: qfVenue.trim() || 'Thoome Pri.',
          status: 'upcoming',
        });
        await loadUpcomingFriendlies();
      } else {
        const newFix = {
          id: `HOM-FIX-${Date.now()}`,
          category: qfCategory,
          title: qfTitle.trim() || `${qfCategory.charAt(0).toUpperCase() + qfCategory.slice(1)} Fixture`,
          home,
          away,
          date: qfTime.trim() ? `${qfDate} · ${qfTime.trim()}` : qfDate,
          venue: qfVenue.trim() || 'Thoome Pri.',
        };
        const updatedHomepage = {
          ...(homepageData || {}),
          upcoming_fixtures: [...customFixtures, newFix],
        };
        if (onUpdateHomepage) {
          await onUpdateHomepage(updatedHomepage);
        } else {
          await api.saveHomepage(updatedHomepage);
        }
      }

      setQfAway('');
      setQfTitle('');
      setShowQuickAddFixture(false);
      setSelectedFixtureCat(qfCategory);
      setQfFeedback({ type: 'success', text: `Added upcoming ${qfCategory} fixture: ${home} vs ${away}.` });
    } catch (err) {
      setQfFeedback({ type: 'error', text: err.message || 'Could not add fixture.' });
    } finally {
      setQfSaving(false);
    }
  };

  const handleQuickDeleteFixture = async (fix) => {
    if (!canAddFixtures) return;
    if (!window.confirm(`Remove ${fix.home} vs ${fix.away}?`)) return;
    try {
      if (fix.friendlyId) {
        await api.friendlies.remove(fix.friendlyId);
        await loadUpcomingFriendlies();
      } else if (fix.isCustomHomepage) {
        const updatedHomepage = {
          ...(homepageData || {}),
          upcoming_fixtures: customFixtures.filter((item) => item.id !== fix.id),
        };
        if (onUpdateHomepage) {
          await onUpdateHomepage(updatedHomepage);
        } else {
          await api.saveHomepage(updatedHomepage);
        }
      }
    } catch (err) {
      setQfFeedback({ type: 'error', text: err.message || 'Could not remove fixture.' });
    }
  };

  // Auto-advance main carousel by a single image at a time
  useEffect(() => {
    if (slides.length <= 1 || isPaused) return;
    const timer = setInterval(() => {
      setActiveMainIdx((prev) => (prev + 1) % slides.length);
    }, 6000);
    return () => clearInterval(timer);
  }, [slides.length, isPaused]);

  useEffect(() => {
    if (activeMainIdx >= slides.length && slides.length > 0) {
      setActiveMainIdx(0);
    }
  }, [slides.length, activeMainIdx]);

  const handlePrevMain = () => {
    if (slides.length <= 1) return;
    setActiveMainIdx((prev) => (prev - 1 + slides.length) % slides.length);
  };

  const handleNextMain = () => {
    if (slides.length <= 1) return;
    setActiveMainIdx((prev) => (prev + 1) % slides.length);
  };

  const handleMainTouchStart = (e) => {
    if (e.touches && e.touches.length > 0) {
      setMainTouchStartX(e.touches[0].clientX);
    }
  };

  const handleMainTouchEnd = (e) => {
    if (mainTouchStartX === null || !e.changedTouches || e.changedTouches.length === 0) return;
    const diff = mainTouchStartX - e.changedTouches[0].clientX;
    if (Math.abs(diff) > 35 && slides.length > 1) {
      if (diff > 0) handleNextMain();
      else handlePrevMain();
    }
    setMainTouchStartX(null);
  };

  // Combine custom upcoming fixtures (internal, friendly, tournament, league, cup),
  // live FriendlyFixture records from /api/friendlies/,
  // and live unplayed League & Cup fixtures from tournament categories
  const allUpcomingFixtures = useMemo(() => {
    // Exclude dummy placeholder fixtures (CLB-FIX-1 through CLB-FIX-8).
    const dummyIds = new Set(['CLB-FIX-1', 'CLB-FIX-2', 'CLB-FIX-3', 'CLB-FIX-4', 'CLB-FIX-5', 'CLB-FIX-6', 'CLB-FIX-7', 'CLB-FIX-8']);
    const list = customFixtures
      .filter((f) => !dummyIds.has(f.id))
      .map((f) => ({ ...f, isCustomHomepage: true }));

    // Merge upcoming FriendlyFixture records (external -> 'friendly', internal -> 'internal')
    (dbFriendlies || []).forEach((fr) => {
      const catKey = fr.match_type === 'internal' ? 'internal' : 'friendly';
      const dayLabel = formatFriendlyDate(fr.match_date);
      const dateStr = fr.kickoff_time ? `${dayLabel} · ${fr.kickoff_time}` : dayLabel;
      list.push({
        id: `FR-${fr.id}`,
        friendlyId: fr.id,
        friendlyObj: fr,
        category: catKey,
        title: fr.title || 'Club Friendly',
        home: fr.home_team_name,
        away: fr.away_team_name,
        homeTeamId: fr.home_team_id || undefined,
        awayTeamId: fr.away_team_id || undefined,
        date: dateStr,
        venue: fr.venue || 'Thoome Pri.',
      });
    });

    Object.entries(categoriesData || {}).forEach(([catKey, cat]) => {
      if (cat.isEnded || cat.isDeleted) return;

      const teamNameMap = {};
      (cat.teams || []).forEach((t) => {
        teamNameMap[t.id] = t.name;
      });

      if (cat.mode === 'league') {
        (cat.fixtures || [])
          .filter((f) => !f.played && !f.walkover)
          .forEach((f) => {
            list.push({
              id: `LG-${catKey}-${f.id}`,
              category: 'league',
              title: `${cat.label} League Match`,
              home: teamNameMap[f.home] || f.home || 'TBD',
              away: teamNameMap[f.away] || f.away || 'TBD',
              homeTeamId: f.home,
              awayTeamId: f.away,
              categoryKey: catKey,
              date: f.date || 'Upcoming',
              venue: f.venue || cat.schedule?.venue || 'Thoome Pri.',
            });
          });
      } else if (cat.mode === 'cup') {
        Object.entries(cat.groupFixtures || {}).forEach(([gLetter, gList]) => {
          (gList || [])
            .filter((f) => !f.played && !f.walkover)
            .forEach((f) => {
              list.push({
                id: `CUP-G-${catKey}-${f.id}`,
                category: 'cup',
                title: `${cat.label} • Group ${gLetter}`,
                home: teamNameMap[f.home] || f.home || 'TBD',
                away: teamNameMap[f.away] || f.away || 'TBD',
                homeTeamId: f.home,
                awayTeamId: f.away,
                categoryKey: catKey,
                date: f.date || 'Upcoming',
                venue: f.venue || cat.schedule?.venue || 'Thoome Pri.',
              });
            });
        });

        (cat.rounds || []).forEach((roundTies, rIdx) => {
          (roundTies || []).forEach((tie) => {
            if (tie && !tie.match?.played) {
              list.push({
                id: `CUP-KO-${catKey}-${tie.id || rIdx}`,
                category: 'cup',
                title: `${cat.label} • ${tie.stage || 'Knockout Stage'}`,
                home: teamNameMap[tie.home] || tie.home || 'Qualifier TBD',
                away: teamNameMap[tie.away] || tie.away || 'Qualifier TBD',
                homeTeamId: tie.home,
                awayTeamId: tie.away,
                categoryKey: catKey,
                date: tie.date || 'Upcoming',
                venue: tie.venue || cat.schedule?.venue || 'Thoome Pri.',
              });
            }
          });
        });
      }
    });

    return list.sort(compareFixturesByDate);
  }, [customFixtures, dbFriendlies, categoriesData]);

  const filteredFixtures = useMemo(() => {
    if (selectedFixtureCat === 'all') return allUpcomingFixtures;
    return allUpcomingFixtures.filter(
      (f) => (f.category || '').toLowerCase() === selectedFixtureCat.toLowerCase()
    );
  }, [allUpcomingFixtures, selectedFixtureCat]);

  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))',
        gap: '22px',
        alignItems: 'start',
      }}
    >
      {/* Full-width stacked layout for carousels and sidebar */}
      <style>{`
        .club-home-grid {
          display: flex !important;
          flex-direction: column !important;
          width: 100% !important;
          gap: 28px !important;
        }
        .club-home-carousels {
          width: 100% !important;
          display: flex !important;
          flex-direction: column !important;
          gap: 26px !important;
        }
        .club-home-sidebar {
          width: 100% !important;
          max-width: 100% !important;
          box-sizing: border-box !important;
          position: static !important;
        }
        .jersey-four-grid {
          display: grid;
          grid-template-columns: repeat(4, minmax(0, 1fr));
          gap: 14px;
          width: 100%;
          box-sizing: border-box;
        }
        @media (max-width: 1024px) {
          .jersey-four-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 12px;
          }
        }
        @media (max-width: 640px) {
          .jersey-four-grid {
            grid-template-columns: 1fr;
          }
        }
        .jersey-card-hover {
          transition: transform 0.22s ease, box-shadow 0.22s ease, border-color 0.22s ease;
        }
        .jersey-card-hover:hover {
          transform: translateY(-4px);
          box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
          border-color: #FF9500 !important;
        }
        .main-card-hover {
          transition: transform 0.24s ease, box-shadow 0.24s ease, border-color 0.24s ease;
        }
        .main-card-hover:hover {
          transform: translateY(-4px);
          box-shadow: 0 16px 36px rgba(0, 0, 0, 0.55);
          border-color: #FF9500 !important;
        }
      `}</style>

      <div className="club-home-grid" style={{ gridColumn: '1 / -1', display: 'flex', flexDirection: 'column', gap: '28px', width: '100%' }}>
        {/* CAROUSELS SECTION (WIDTH 100%): HERO GALLERY CAROUSEL + U13, U15, U17, WAZAE JERSEY CAROUSELS */}
        <div className="club-home-carousels" style={{ display: 'flex', flexDirection: 'column', gap: '26px', width: '100%', minWidth: 0 }}>
          {/* 1. ADMIN PICTURE CAROUSEL (CYCLES 1 IMAGE AT A TIME) */}
          <section
            onMouseEnter={() => setIsPaused(true)}
            onMouseLeave={() => setIsPaused(false)}
            style={{
              background: '#121212',
              border: '1px solid rgba(255, 255, 255, 0.1)',
              borderRadius: '18px',
              overflow: 'hidden',
              position: 'relative',
              width: '100%',
              boxShadow: '0 18px 40px rgba(0, 0, 0, 0.4)',
              padding: '20px',
              display: 'flex',
              flexDirection: 'column',
              gap: '16px',
            }}
          >
            {/* Top Bar: Title, Count, Auto-Slide speed, Admin upload */}
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '12px',
                paddingBottom: '12px',
                borderBottom: '1px solid #1C1C1E',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                <span
                  style={{
                    background: 'rgba(255, 149, 0, 0.92)',
                    color: '#10221B',
                    fontSize: '11px',
                    fontWeight: 900,
                    padding: '4px 12px',
                    borderRadius: '999px',
                    letterSpacing: '0.12em',
                    textTransform: 'uppercase',
                  }}
                >
                  📸 OFFICIAL CLUB GALLERY
                </span>
                <h2
                  className="scoreboard"
                  style={{
                    fontSize: '22px',
                    color: '#FFFFFF',
                    margin: 0,
                    letterSpacing: '0.04em',
                  }}
                >
                  MATCHDAY &amp; CLUB HIGHLIGHTS
                </h2>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                {slides.length > 1 && (
                  <span
                    style={{
                      fontSize: '11px',
                      fontWeight: 700,
                      padding: '4px 10px',
                      borderRadius: '999px',
                      background: isPaused ? 'rgba(245, 158, 11, 0.15)' : 'rgba(92, 214, 133, 0.15)',
                      color: isPaused ? '#FF9F0A' : '#5CD685',
                      border: `1px solid ${isPaused ? 'rgba(245, 158, 11, 0.4)' : '#5CD685'}`,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '5px',
                    }}
                    title="Main carousel cycles 1 picture every 6.0s"
                  >
                    <span
                      style={{
                        width: '6px',
                        height: '6px',
                        borderRadius: '50%',
                        background: isPaused ? '#F59E0B' : '#5CD685',
                        display: 'inline-block',
                      }}
                    />
                    {isPaused ? 'Paused' : 'Auto-Slide: 6.0s'}
                  </span>
                )}

                {slides.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setIsPaused(!isPaused)}
                    style={{
                      background: '#1C1C1E',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      color: '#EBEBF5',
                      borderRadius: '8px',
                      padding: '4px 8px',
                      fontSize: '11px',
                      fontWeight: 700,
                      cursor: 'pointer',
                    }}
                  >
                    {isPaused ? '▶ Play' : '⏸ Pause'}
                  </button>
                )}

                {slides.length > 0 && (
                  <span
                    style={{
                      fontSize: '11px',
                      fontWeight: 700,
                      color: '#FF9500',
                      background: '#121212',
                      padding: '4px 8px',
                      borderRadius: '6px',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                    }}
                  >
                    {slides.length > 1
                      ? `Slide ${activeMainIdx + 1} / ${slides.length}`
                      : `${slides.length} Slide`}
                  </span>
                )}

                {(isCmsMode || cmsUser) && (
                  <button
                    type="button"
                    onClick={onNavigateManageHomepage}
                    style={{
                      background: 'rgba(15, 46, 36, 0.9)',
                      color: '#FF9500',
                      border: '1px solid #FF9500',
                      borderRadius: '8px',
                      padding: '5px 12px',
                      fontSize: '11.5px',
                      fontWeight: 800,
                      cursor: 'pointer',
                    }}
                  >
                    🛠️ Manage Carousel
                  </button>
                )}
              </div>
            </div>

            {/* Sliding Viewport (Cycles 1 image at a time) */}
            {slides.length === 0 ? (
              <div style={{ padding: '48px 24px', textAlign: 'center', color: '#8E8E93' }}>
                No carousel pictures uploaded yet. Sign in to CMS Admin to upload club pictures.
              </div>
            ) : (
              <div
                style={{
                  position: 'relative',
                  overflow: 'hidden',
                  borderRadius: '14px',
                }}
                onTouchStart={handleMainTouchStart}
                onTouchEnd={handleMainTouchEnd}
              >
                {/* Sliding Track (1 slide at a time) */}
                <div
                  style={{
                    display: 'flex',
                    width: '100%',
                    transition: 'transform 0.6s cubic-bezier(0.22, 1, 0.36, 1)',
                    transform: `translateX(-${activeMainIdx * 100}%)`,
                  }}
                >
                  {slides.map((slide, sIdx) => (
                    <div
                      key={slide.id || sIdx}
                      style={{
                        flex: '0 0 100%',
                        minWidth: '100%',
                        width: '100%',
                        boxSizing: 'border-box',
                      }}
                    >
                      <div
                        className="main-card-hover dark-locked-surface"
                        style={{
                          position: 'relative',
                          minHeight: '400px',
                          height: '460px',
                          borderRadius: '14px',
                          overflow: 'hidden',
                          border: '1px solid rgba(255, 255, 255, 0.1)',
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'flex-end',
                          background: '#0B120F',
                        }}
                      >
                        {/* Ambient GPU-Friendly Radial Backdrop (zero duplicate image download) */}
                        <div
                          style={{
                            position: 'absolute',
                            inset: 0,
                            background: 'radial-gradient(circle at 50% 42%, rgba(255, 149, 0, 0.16) 0%, rgba(15, 38, 29, 0.9) 55%, #090D0B 100%)',
                            zIndex: 0,
                          }}
                        />

                        {/* Sharp Contained Image */}
                        {!deferMediaUntilHydrated && (sIdx === 0 || loadedMainSlides.has(sIdx)) && (
                          <img
                            src={getOptimizedMediaUrl(slide.image, 960)}
                            alt={
                              slide.subtitle
                                ? `${slide.title || 'Ruiru Titans'} — ${slide.subtitle}`
                                : `${slide.title || 'Ruiru Titans'} matchday highlight`
                            }
                            width="960"
                            height="720"
                            fetchPriority={sIdx === 0 ? 'high' : 'low'}
                            loading={sIdx === 0 ? 'eager' : 'lazy'}
                            decoding={sIdx === 0 ? 'sync' : 'async'}
                            style={{
                              position: 'absolute',
                              inset: 0,
                              width: '100%',
                              height: '100%',
                              maxWidth: '100%',
                              maxHeight: '100%',
                              objectFit: 'contain',
                              objectPosition: 'center',
                              zIndex: 1,
                            }}
                          />
                        )}

                        {/* Vignette Overlay */}
                        <div
                          style={{
                            position: 'absolute',
                            inset: 0,
                            background: 'linear-gradient(180deg, rgba(6,22,16,0.12) 0%, rgba(6,22,16,0.55) 55%, rgba(6,22,16,0.96) 100%)',
                            zIndex: 2,
                          }}
                        />

                        {/* Top Tag on Card */}
                        <div
                          style={{
                            position: 'absolute',
                            top: '14px',
                            left: '14px',
                            right: '14px',
                            zIndex: 3,
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                          }}
                        >
                          <span
                            style={{
                              background: 'rgba(255, 149, 0, 0.92)',
                              color: '#10221B',
                              fontSize: '10px',
                              fontWeight: 900,
                              padding: '4px 12px',
                              borderRadius: '999px',
                              letterSpacing: '0.08em',
                              textTransform: 'uppercase',
                            }}
                          >
                            📸 {slide.tag || 'CLUB GALLERY'}
                          </span>
                          <button
                            type="button"
                            onClick={() => setLightboxImage(slide)}
                            style={{
                              background: 'rgba(8, 32, 24, 0.85)',
                              color: '#FF9500',
                              border: '1px solid rgba(255, 149, 0, 0.4)',
                              borderRadius: '8px',
                              fontSize: '11px',
                              fontWeight: 700,
                              padding: '4px 10px',
                              cursor: 'pointer',
                            }}
                            title="Click to view full photo"
                          >
                            🔍 Zoom
                          </button>
                        </div>

                        {/* Bottom Caption Content */}
                        <div style={{ position: 'relative', zIndex: 3, padding: '22px 24px 20px', maxWidth: '850px' }}>
                          <h3
                            className="scoreboard"
                            style={{
                              fontSize: 'clamp(22px, 3.5vw, 32px)',
                              color: '#FFFFFF',
                              margin: '0 0 8px 0',
                              lineHeight: 1.15,
                              letterSpacing: '0.03em',
                            }}
                          >
                            {slide.title}
                          </h3>
                          {slide.subtitle && (
                            <p
                              style={{
                                fontSize: '13.5px',
                                color: '#C2D6CB',
                                margin: '0 0 14px 0',
                                lineHeight: 1.5,
                                display: '-webkit-box',
                                WebkitLineClamp: 3,
                                WebkitBoxOrient: 'vertical',
                                overflow: 'hidden',
                              }}
                            >
                              {slide.subtitle}
                            </p>
                          )}

                          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                            <button
                              type="button"
                              onClick={() => setLightboxImage(slide)}
                              style={{
                                background: '#FF9500',
                                color: '#16201B',
                                border: 'none',
                                borderRadius: '8px',
                                padding: '8px 16px',
                                fontSize: '12px',
                                fontWeight: 800,
                                cursor: 'pointer',
                              }}
                            >
                              🔍 Full Image
                            </button>
                            <button
                              type="button"
                              onClick={onNavigateChampionship}
                              style={{
                                background: '#1C1C1E',
                                color: '#FFFFFF',
                                border: '1px solid #2F7D5C',
                                borderRadius: '8px',
                                padding: '8px 16px',
                                fontSize: '12px',
                                fontWeight: 800,
                                cursor: 'pointer',
                              }}
                            >
                              🏆 Hub →
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Floating Prev & Next Arrows (Cycle by 1) */}
                {slides.length > 1 && (
                  <>
                    <button
                      type="button"
                      aria-label="Previous slide"
                      onClick={handlePrevMain}
                      style={{
                        position: 'absolute',
                        left: '12px',
                        top: '50%',
                        transform: 'translateY(-50%)',
                        width: '42px',
                        height: '42px',
                        borderRadius: '50%',
                        background: 'rgba(8, 32, 24, 0.92)',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        color: '#FFFFFF',
                        cursor: 'pointer',
                        fontWeight: 900,
                        fontSize: '22px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        zIndex: 4,
                        boxShadow: '0 4px 16px rgba(0,0,0,0.6)',
                        transition: 'transform 0.15s ease, background 0.15s ease',
                      }}
                    >
                      ‹
                    </button>
                    <button
                      type="button"
                      aria-label="Next slide"
                      onClick={handleNextMain}
                      style={{
                        position: 'absolute',
                        right: '12px',
                        top: '50%',
                        transform: 'translateY(-50%)',
                        width: '42px',
                        height: '42px',
                        borderRadius: '50%',
                        background: 'rgba(8, 32, 24, 0.92)',
                        border: '1px solid rgba(255, 255, 255, 0.15)',
                        color: '#FFFFFF',
                        cursor: 'pointer',
                        fontWeight: 900,
                        fontSize: '22px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        zIndex: 4,
                        boxShadow: '0 4px 16px rgba(0,0,0,0.6)',
                        transition: 'transform 0.15s ease, background 0.15s ease',
                      }}
                    >
                      ›
                    </button>
                  </>
                )}
              </div>
            )}

            {/* Bottom Controls Bar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '12px',
                paddingTop: '6px',
              }}
            >
              <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={onNavigateChampionship}
                  style={{
                    background: '#FF9500',
                    color: '#16201B',
                    border: 'none',
                    borderRadius: '8px',
                    padding: '9px 16px',
                    fontSize: '12px',
                    fontWeight: 800,
                    cursor: 'pointer',
                    boxShadow: '0 4px 14px rgba(255, 149, 0,0.3)',
                  }}
                >
                  🏆 Championship Hub →
                </button>
                {onNavigateHighlights && (
                  <button
                    type="button"
                    onClick={onNavigateHighlights}
                    style={{
                      background: '#1C1C1E',
                      color: '#FFFFFF',
                      border: '1px solid #2F7D5C',
                      borderRadius: '8px',
                      padding: '9px 14px',
                      fontSize: '12px',
                      fontWeight: 800,
                      cursor: 'pointer',
                    }}
                  >
                    🎥 Match Highlights
                  </button>
                )}
                {onNavigateArchives && (
                  <button
                    type="button"
                    onClick={onNavigateArchives}
                    style={{
                      background: '#121212',
                      color: '#FF9500',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      borderRadius: '8px',
                      padding: '9px 14px',
                      fontSize: '12px',
                      fontWeight: 800,
                      cursor: 'pointer',
                    }}
                  >
                    🏛️ Archives
                  </button>
                )}
              </div>

              {/* Prev / Next & Page Dots (Cycling by 1) */}
              {slides.length > 1 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <button
                    type="button"
                    aria-label="Previous slide"
                    onClick={handlePrevMain}
                    className="carousel-nav-btn"
                    style={{
                      width: '34px',
                      height: '34px',
                      borderRadius: '50%',
                      background: 'rgba(22, 53, 42, 0.85)',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      color: '#FFFFFF',
                      cursor: 'pointer',
                      fontWeight: 900,
                      fontSize: '16px',
                    }}
                  >
                    ‹
                  </button>
                  <div style={{ display: 'flex', gap: '2px', maxWidth: '280px', overflowX: 'auto', padding: '2px 0' }}>
                    {slides.map((_, sIdx) => {
                      const isActive = sIdx === activeMainIdx;
                      return (
                        <button
                          key={sIdx}
                          type="button"
                          aria-label={`Go to slide ${sIdx + 1}`}
                          aria-current={isActive ? 'true' : undefined}
                          onClick={() => setActiveMainIdx(sIdx)}
                          style={{
                            minWidth: '28px',
                            minHeight: '28px',
                            border: 'none',
                            background: 'transparent',
                            cursor: 'pointer',
                            padding: '0 2px',
                            flexShrink: 0,
                            display: 'inline-flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                          }}
                        >
                          <span
                            aria-hidden="true"
                            className="carousel-dot-indicator"
                            style={{
                              width: '22px',
                              height: '8px',
                              borderRadius: '999px',
                              background: isActive ? '#FF9500' : 'rgba(142, 142, 147, 0.5)',
                              transform: isActive ? 'scaleX(1)' : 'scaleX(0.36)',
                              transition: 'transform 0.2s ease, opacity 0.2s ease',
                              display: 'block',
                            }}
                          />
                        </button>
                      );
                    })}
                  </div>
                  <button
                    type="button"
                    aria-label="Next slide"
                    onClick={handleNextMain}
                    className="carousel-nav-btn"
                    style={{
                      width: '34px',
                      height: '34px',
                      borderRadius: '50%',
                      background: 'rgba(22, 53, 42, 0.85)',
                      border: '1px solid rgba(255, 255, 255, 0.1)',
                      color: '#FFFFFF',
                      cursor: 'pointer',
                      fontWeight: 900,
                      fontSize: '16px',
                    }}
                  >
                    ›
                  </button>
                </div>
              )}
            </div>
          </section>

          {/* 2. JERSEY PHOTO CAROUSELS: U13, U15, U17, WAZAE (SLIDING AT DIFFERENT SPEEDS) */}
          {JERSEY_ROWS.map((row, rowIdx) => (
            <JerseyRowCarousel
              key={row.key}
              row={row}
              rowIndex={rowIdx}
              deferMediaUntilHydrated={deferMediaUntilHydrated}
              photos={jerseys[row.key] || []}
              onPhotoClick={(item) => setLightboxImage(item)}
              isCmsMode={isCmsMode}
              cmsUser={cmsUser}
              onNavigateManageHomepage={onNavigateManageHomepage}
            />
          ))}

          {/* 3. VISITOR REACTIONS & COMMUNITY VOICES CAROUSEL (JUST AFTER WAZAE CAROUSEL) */}
          <VisitorReactionsSection
            cmsUser={cmsUser}
            isCmsMode={isCmsMode}
            playerUser={playerUser}
          />
        </div>

        {/* MATCHDAY FIXTURES SECTION: POSITIONED BELOW CAROUSELS WITH FULL WIDTH (100%) */}
        <aside
          className="club-home-sidebar"
          style={{
            background: '#121212',
            border: '1px solid rgba(255, 255, 255, 0.1)',
            borderRadius: '16px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '16px',
            width: '100%',
            maxWidth: '100%',
            boxSizing: 'border-box',
            boxShadow: '0 14px 32px rgba(0, 0, 0, 0.35)',
          }}
        >
          <div style={{ borderBottom: '1px solid #1C1C1E', paddingBottom: '14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontSize: '10.5px', fontWeight: 800, color: '#FF9500', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
                  ⚡ MATCHDAY FIXTURES &amp; UPCOMING SCHEDULE
                </span>
                <span
                  style={{
                    fontSize: '10.5px',
                    fontWeight: 700,
                    color: '#6CE5A0',
                    background: 'rgba(63, 122, 78, 0.2)',
                    padding: '2px 8px',
                    borderRadius: '999px',
                  }}
                >
                  {filteredFixtures.length} Upcoming
                </span>
                {canAddFixtures && (
                  <button
                    type="button"
                    onClick={() => {
                      setShowQuickAddFixture((v) => !v);
                      setQfFeedback(null);
                      if (selectedFixtureCat !== 'all') setQfCategory(selectedFixtureCat);
                    }}
                    style={{
                      background: showQuickAddFixture ? '#2C2C2E' : '#FF9500',
                      color: showQuickAddFixture ? '#FFFFFF' : '#16201B',
                      border: 'none',
                      borderRadius: '999px',
                      padding: '4px 12px',
                      fontSize: '11px',
                      fontWeight: 900,
                      cursor: 'pointer',
                    }}
                  >
                    {showQuickAddFixture ? '✕ Close Form' : '+ Add Fixture'}
                  </button>
                )}
              </div>
              <h2 className="scoreboard" style={{ fontSize: '26px', color: '#FFFFFF', margin: '4px 0 2px', letterSpacing: '0.04em' }}>
                UPCOMING FIXTURES
              </h2>
              <div style={{ fontSize: '12px', color: '#8E8E93' }}>
                Complete schedule across Internal, Friendly, Tournament, League &amp; Cup
              </div>
            </div>

            {/* Category Filter Pills */}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {FIXTURE_CATEGORIES.map((catOpt) => {
                const isSelected = selectedFixtureCat === catOpt.key;
                const catCount = catOpt.key === 'all'
                  ? allUpcomingFixtures.length
                  : allUpcomingFixtures.filter((f) => (f.category || '').toLowerCase() === catOpt.key).length;
                return (
                  <button
                    key={catOpt.key}
                    type="button"
                    onClick={() => setSelectedFixtureCat(catOpt.key)}
                    style={{
                      padding: '6px 12px',
                      borderRadius: '999px',
                      fontSize: '11px',
                      fontWeight: 800,
                      cursor: 'pointer',
                      border: isSelected ? '1px solid #FF9500' : '1px solid rgba(255, 255, 255, 0.1)',
                      background: isSelected ? '#FF9500' : '#121212',
                      color: isSelected ? '#16201B' : '#8E8E93',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    {catOpt.label} ({catCount})
                  </button>
                );
              })}
            </div>
          </div>

          {qfFeedback && (
            <div
              style={{
                background: qfFeedback.type === 'error' ? 'rgba(255, 69, 58, 0.14)' : 'rgba(48, 209, 88, 0.14)',
                border: `1px solid ${qfFeedback.type === 'error' ? '#FF453A' : '#30D158'}`,
                color: qfFeedback.type === 'error' ? '#FCA5A5' : '#86EFAC',
                borderRadius: '10px',
                padding: '8px 12px',
                fontSize: '12px',
                fontWeight: 700,
              }}
            >
              {qfFeedback.text}
            </div>
          )}

          {/* Inline Admin Quick-Add Fixture Form */}
          {canAddFixtures && showQuickAddFixture && (
            <form
              onSubmit={handleQuickAddFixture}
              style={{
                background: '#121214',
                border: '1px solid rgba(255, 149, 0, 0.4)',
                borderRadius: '12px',
                padding: '14px',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))',
                gap: '10px',
              }}
            >
              <div>
                <label style={{ fontSize: '10.5px', color: '#FF9500', fontWeight: 800, display: 'block', marginBottom: '4px' }}>
                  Fixture Category
                </label>
                <select
                  className="form-input"
                  value={qfCategory}
                  onChange={(e) => setQfCategory(e.target.value)}
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                >
                  <option value="friendly">Friendly (External)</option>
                  <option value="internal">Internal Club</option>
                  <option value="tournament">Tournament</option>
                  <option value="league">League</option>
                  <option value="cup">Cup</option>
                </select>
              </div>

              {(qfCategory === 'friendly' || qfCategory === 'internal') && (
                <div>
                  <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                    Age Group
                  </label>
                  <select
                    className="form-input"
                    value={qfAgeGroup}
                    onChange={(e) => {
                      const val = e.target.value;
                      setQfAgeGroup(val);
                      if (qfCategory === 'friendly') {
                        const squadMap = {
                          all: 'Ruiru Titans FC',
                          u13: 'Ruiru Titans U13',
                          u15: 'Ruiru Titans U15',
                          u21: 'Ruiru Titans U21',
                          wazae: 'Ruiru Titans Wazae',
                        };
                        setQfHome(squadMap[val] || 'Ruiru Titans FC');
                      }
                    }}
                    style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                  >
                    <option value="all">Senior / Open</option>
                    <option value="u13">U13 (&lt;14)</option>
                    <option value="u15">U15 (&lt;17)</option>
                    <option value="u21">U21 (&lt;23)</option>
                    <option value="wazae">Wazae (23+)</option>
                  </select>
                </div>
              )}

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Home Team *
                </label>
                <input
                  className="form-input"
                  required
                  value={qfHome}
                  onChange={(e) => setQfHome(e.target.value)}
                  placeholder="e.g. Ruiru Titans FC"
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Away Team *
                </label>
                <input
                  className="form-input"
                  required
                  value={qfAway}
                  onChange={(e) => setQfAway(e.target.value)}
                  placeholder="e.g. Thika United"
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Match Title
                </label>
                <input
                  className="form-input"
                  value={qfTitle}
                  onChange={(e) => setQfTitle(e.target.value)}
                  placeholder="e.g. Weekend Friendly"
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Date *
                </label>
                <input
                  type="date"
                  className="form-input"
                  required
                  value={qfDate}
                  onChange={(e) => setQfDate(e.target.value)}
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Kickoff Time
                </label>
                <input
                  className="form-input"
                  value={qfTime}
                  onChange={(e) => setQfTime(e.target.value)}
                  placeholder="15:00"
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div>
                <label style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                  Venue
                </label>
                <input
                  className="form-input"
                  value={qfVenue}
                  onChange={(e) => setQfVenue(e.target.value)}
                  placeholder="Thoome Pri."
                  style={{ width: '100%', padding: '7px 10px', fontSize: '12px' }}
                />
              </div>

              <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                <button
                  type="submit"
                  disabled={qfSaving}
                  className="stat-btn"
                  style={{
                    width: '100%',
                    background: '#30D158',
                    color: '#16201B',
                    fontWeight: 900,
                    padding: '8px 12px',
                    fontSize: '12px',
                  }}
                >
                  {qfSaving ? 'Saving…' : '+ Save Fixture'}
                </button>
              </div>
            </form>
          )}

          {/* Fixtures List - Responsive Grid Spanning Full Width */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))',
              gap: '14px',
              width: '100%',
              boxSizing: 'border-box',
            }}
          >
            {filteredFixtures.length === 0 ? (
              <div
                style={{
                  gridColumn: '1 / -1',
                  padding: '36px 16px',
                  textAlign: 'center',
                  color: '#8E8E93',
                  border: '1px dashed rgba(255, 255, 255, 0.1)',
                  borderRadius: '12px',
                  fontSize: '13px',
                }}
              >
                No upcoming {selectedFixtureCat !== 'all' ? selectedFixtureCat : ''} fixtures scheduled.
              </div>
            ) : (
              (showAllFixtures ? filteredFixtures : filteredFixtures.slice(0, 12)).map((fix, idx) => {
                const catMeta =
                  FIXTURE_CATEGORIES.find((c) => c.key === (fix.category || '').toLowerCase()) ||
                  FIXTURE_CATEGORIES[4];
                return (
                  <div
                    key={fix.id || idx}
                    style={{
                      background: '#121212',
                      border: '1px solid #1C1C1E',
                      borderRadius: '10px',
                      padding: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '6px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                      <span
                        style={{
                          fontSize: '9.5px',
                          fontWeight: 800,
                          textTransform: 'uppercase',
                          letterSpacing: '0.08em',
                          padding: '2px 8px',
                          borderRadius: '999px',
                          background: catMeta.bg || 'rgba(255, 149, 0,0.15)',
                          color: catMeta.color || '#FF9500',
                        }}
                      >
                        {catMeta.label}
                      </span>
                      <span style={{ fontSize: '10.5px', color: '#FF9500', fontWeight: 700 }}>
                        🗓️ {fix.date}
                      </span>
                    </div>

                    {fix.title && (
                      <div style={{ fontSize: '10.5px', color: '#8E8E93', fontWeight: 600 }}>
                        {fix.title}
                      </div>
                    )}

                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '8px',
                        padding: '4px 0',
                      }}
                    >
                      {onSelectTeam && fix.homeTeamId ? (
                        <button
                          type="button"
                          className="team-link-btn"
                          onClick={() => onSelectTeam(fix.homeTeamId, fix.categoryKey)}
                          style={{ fontSize: '12.5px', fontWeight: 800, color: 'var(--text-primary)', textAlign: 'left', flex: 1 }}
                          title={`Click to view ${fix.home} profile & tournament odds`}
                        >
                          {fix.home}
                        </button>
                      ) : (
                        <span style={{ fontSize: '12.5px', fontWeight: 800, color: 'var(--text-primary)', flex: 1 }}>
                          {fix.home}
                        </span>
                      )}
                      <span
                        className="scoreboard"
                        style={{
                          fontSize: '12px',
                          padding: '2px 7px',
                          borderRadius: '4px',
                          background: '#1C1C1E',
                          color: '#FF9500',
                        }}
                      >
                        VS
                      </span>
                      {onSelectTeam && fix.awayTeamId ? (
                        <button
                          type="button"
                          className="team-link-btn"
                          onClick={() => onSelectTeam(fix.awayTeamId, fix.categoryKey)}
                          style={{ fontSize: '12.5px', fontWeight: 800, color: 'var(--text-primary)', textAlign: 'right', justifyContent: 'flex-end', flex: 1 }}
                          title={`Click to view ${fix.away} profile & tournament odds`}
                        >
                          {fix.away}
                        </button>
                      ) : (
                        <span style={{ fontSize: '12.5px', fontWeight: 800, color: 'var(--text-primary)', flex: 1, textAlign: 'right' }}>
                          {fix.away}
                        </span>
                      )}
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                      {fix.venue ? (
                        <div style={{ fontSize: '10.5px', color: '#8E8E93' }}>
                          📍 {fix.venue}
                        </div>
                      ) : <span />}
                      {canAddFixtures && (fix.friendlyId || fix.isCustomHomepage) && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          {fix.friendlyObj && (
                            <>
                              <button
                                type="button"
                                onClick={() =>
                                  editingFriendlyId === fix.friendlyId && editingFriendlyMode === 'move'
                                    ? setEditingFriendlyId(null)
                                    : openHomepageFriendlyEditor(fix.friendlyObj, 'move')
                                }
                                style={{
                                  background: 'rgba(90, 200, 250, 0.14)',
                                  border: '1px solid rgba(90, 200, 250, 0.35)',
                                  color: '#5AC8FA',
                                  borderRadius: '6px',
                                  fontSize: '10.5px',
                                  fontWeight: 800,
                                  cursor: 'pointer',
                                  padding: '2px 7px',
                                }}
                              >
                                📅 Move Date
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  editingFriendlyId === fix.friendlyId && editingFriendlyMode === 'edit'
                                    ? setEditingFriendlyId(null)
                                    : openHomepageFriendlyEditor(fix.friendlyObj, 'edit')
                                }
                                style={{
                                  background: 'rgba(255, 149, 0, 0.14)',
                                  border: '1px solid rgba(255, 149, 0, 0.35)',
                                  color: '#FF9500',
                                  borderRadius: '6px',
                                  fontSize: '10.5px',
                                  fontWeight: 800,
                                  cursor: 'pointer',
                                  padding: '2px 7px',
                                }}
                              >
                                ✎ Edit
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            onClick={() => handleQuickDeleteFixture(fix)}
                            title="Remove fixture"
                            style={{
                              background: 'none',
                              border: 'none',
                              color: '#FF453A',
                              fontSize: '11px',
                              fontWeight: 700,
                              cursor: 'pointer',
                              padding: '0 4px',
                            }}
                          >
                            Remove
                          </button>
                        </div>
                      )}
                    </div>

                    {canAddFixtures && fix.friendlyId && editingFriendlyId === fix.friendlyId && (
                      <div
                        style={{
                          marginTop: '6px',
                          padding: '10px',
                          borderRadius: '8px',
                          background: '#18181B',
                          border: '1px solid rgba(90, 200, 250, 0.3)',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '8px',
                        }}
                      >
                        {editingFriendlyMode === 'edit' && (
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                            <input
                              className="form-input"
                              value={efHome}
                              onChange={(e) => setEfHome(e.target.value)}
                              placeholder="Home Team"
                              style={{ padding: '6px 8px', fontSize: '11.5px' }}
                            />
                            <input
                              className="form-input"
                              value={efAway}
                              onChange={(e) => setEfAway(e.target.value)}
                              placeholder="Away Team"
                              style={{ padding: '6px 8px', fontSize: '11.5px' }}
                            />
                            <input
                              className="form-input"
                              value={efTitle}
                              onChange={(e) => setEfTitle(e.target.value)}
                              placeholder="Match Title"
                              style={{ gridColumn: '1 / -1', padding: '6px 8px', fontSize: '11.5px' }}
                            />
                          </div>
                        )}
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                          <input
                            type="date"
                            className="form-input"
                            value={efDate}
                            onChange={(e) => setEfDate(e.target.value)}
                            style={{ padding: '6px 8px', fontSize: '11.5px' }}
                          />
                          <input
                            className="form-input"
                            value={efTime}
                            onChange={(e) => setEfTime(e.target.value)}
                            placeholder="15:00"
                            style={{ padding: '6px 8px', fontSize: '11.5px' }}
                          />
                          <input
                            className="form-input"
                            value={efVenue}
                            onChange={(e) => setEfVenue(e.target.value)}
                            placeholder="Venue"
                            style={{ gridColumn: '1 / -1', padding: '6px 8px', fontSize: '11.5px' }}
                          />
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '6px' }}>
                          <button
                            type="button"
                            onClick={() => setEditingFriendlyId(null)}
                            style={{
                              background: 'transparent',
                              border: '1px solid rgba(255,255,255,0.15)',
                              color: '#AEAEB2',
                              borderRadius: '6px',
                              padding: '5px 10px',
                              fontSize: '11px',
                              cursor: 'pointer',
                            }}
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            disabled={efSaving}
                            onClick={() => handleSaveHomepageFriendlyEdit(fix.friendlyId)}
                            style={{
                              background: '#30D158',
                              color: '#16201B',
                              border: 'none',
                              borderRadius: '6px',
                              padding: '5px 12px',
                              fontSize: '11px',
                              fontWeight: 900,
                              cursor: 'pointer',
                            }}
                          >
                            {efSaving ? 'Saving…' : editingFriendlyMode === 'move' ? 'Save Date' : 'Save Changes'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {filteredFixtures.length > 12 && (
            <button
              type="button"
              onClick={() => setShowAllFixtures((v) => !v)}
              style={{
                width: '100%',
                background: '#1C1C1E',
                color: '#EBEBF5',
                border: '1px solid rgba(255, 255, 255, 0.14)',
                borderRadius: '8px',
                padding: '9px 14px',
                minHeight: '38px',
                fontSize: '12px',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              {showAllFixtures
                ? '▲ Show Fewer Upcoming Fixtures (Top 12)'
                : `▼ Show All ${filteredFixtures.length} Upcoming Fixtures`}
            </button>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: onNavigateFriendlies ? '1fr 1fr' : '1fr', gap: '8px' }}>
            {onNavigateFriendlies && (
              <button
                type="button"
                onClick={onNavigateFriendlies}
                style={{
                  width: '100%',
                  background: '#1C1C1E',
                  color: '#5AC8FA',
                  border: '1px solid rgba(90, 200, 250, 0.25)',
                  borderRadius: '8px',
                  padding: '10px',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                🤝 Open Friendlies Hub (Results &amp; Events) →
              </button>
            )}
            <button
              type="button"
              onClick={onNavigateChampionship}
              style={{
                width: '100%',
                background: '#1C1C1E',
                color: '#FF9500',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: '8px',
                padding: '10px',
                fontSize: '12px',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              🏆 Open Championship Hub (Tables &amp; Brackets) →
            </button>
          </div>
        </aside>
      </div>

      {/* Lightbox Modal for Jersey Photo Preview */}
      {lightboxImage && (
        <div
          onClick={() => setLightboxImage(null)}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(4, 14, 10, 0.85)',
            zIndex: 9999,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '20px',
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              background: '#121212',
              border: '2px solid #FF9500',
              borderRadius: '16px',
              maxWidth: '520px',
              width: '100%',
              padding: '20px',
              textAlign: 'center',
            }}
          >
            <img
              src={getOptimizedMediaUrl(lightboxImage.image, 1280)}
              alt={lightboxImage.title || 'Preview'}
              width="1280"
              height="960"
              decoding="async"
              style={{ width: '100%', height: 'auto', maxHeight: '380px', objectFit: 'contain', borderRadius: '10px' }}
            />
            <h3 className="scoreboard" style={{ fontSize: '24px', color: '#FFFFFF', margin: '12px 0 4px' }}>
              {lightboxImage.title}
            </h3>
            {lightboxImage.subtitle && (
              <p style={{ fontSize: '13px', color: '#8E8E93', margin: '0 0 14px' }}>{lightboxImage.subtitle}</p>
            )}
            <button
              type="button"
              onClick={() => setLightboxImage(null)}
              style={{
                background: '#FF9500',
                color: '#16201B',
                border: 'none',
                borderRadius: '8px',
                padding: '8px 20px',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              Close Preview
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
