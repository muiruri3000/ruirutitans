import React, { useMemo } from 'react';

export default function AboutView({ categories = {}, onNavigate = null }) {
  const clubStats = useMemo(() => {
    const activeCats = Object.values(categories || {}).filter((c) => c && !c.isDeleted);
    const teamNames = new Set();
    const playerIds = new Set();
    let totalPlayed = 0;

    activeCats.forEach((cat) => {
      (cat.teams || []).forEach((t) => {
        if (t?.name) teamNames.add(t.name.toLowerCase());
        (t?.players || []).forEach((p) => {
          if (p && !p.unknown && p.id) playerIds.add(p.id);
        });
      });
      (cat.fixtures || []).forEach((f) => {
        if (f?.played || f?.walkover) totalPlayed += 1;
      });
    });

    return {
      competitions: activeCats.length,
      teams: teamNames.size,
      players: playerIds.size,
      matchesPlayed: totalPlayed,
    };
  }, [categories]);

  const handleLinkClick = (e, viewKey) => {
    if (!onNavigate) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(viewKey);
  };

  return (
    <article
      style={{
        maxWidth: '1080px',
        margin: '0 auto',
        padding: '18px 16px 40px',
        display: 'flex',
        flexDirection: 'column',
        gap: '18px',
        color: '#FFFFFF',
      }}
    >
      {/* Hero Section */}
      <header
        style={{
          background:
            'linear-gradient(135deg, rgba(255, 149, 0, 0.16) 0%, rgba(18, 18, 22, 0.96) 55%, rgba(48, 209, 88, 0.12) 100%)',
          border: '1px solid rgba(255, 149, 0, 0.3)',
          borderRadius: '18px',
          padding: '24px 22px',
          display: 'flex',
          alignItems: 'center',
          gap: '18px',
          flexWrap: 'wrap',
        }}
      >
        <img
          src={(typeof window !== 'undefined' && window.CLUB_LOGO_URL) || '/static/images/club-logo.jpg'}
          alt="Ruiru Titans FC Crest"
          style={{
            width: '78px',
            height: '78px',
            borderRadius: '50%',
            objectFit: 'contain',
            border: '2px solid #FF9500',
            boxShadow: '0 8px 24px rgba(255, 149, 0, 0.25)',
            flexShrink: 0,
          }}
        />
        <div style={{ flex: '1 1 280px' }}>
          <span
            style={{
              display: 'inline-block',
              fontSize: '11px',
              fontWeight: 900,
              letterSpacing: '0.08em',
              textTransform: 'uppercase',
              color: '#16201B',
              background: '#FF9500',
              padding: '3px 10px',
              borderRadius: '999px',
              marginBottom: '8px',
            }}
          >
            Ruiru, Kiambu County · Kenya
          </span>
          <h1
            className="scoreboard"
            style={{ margin: 0, fontSize: '32px', letterSpacing: '0.03em', color: '#FFFFFF', lineHeight: 1.1 }}
          >
            ABOUT RUIRU TITANS FC
          </h1>
          <p style={{ margin: '6px 0 0', fontSize: '14px', color: '#C7C7CC', lineHeight: 1.6 }}>
            Ruiru Titans FC is a community football club based in Ruiru, Kiambu County, bringing together competitive
            senior squads, knockout cup tournaments, friendly matches, and structured youth football development.
          </p>
        </div>
      </header>

      {/* Live Club Numbers */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px' }}>
        {[
          { label: 'Home Ground', val: 'Thoome Primary', accent: '#FF9500' },
          { label: 'Active Squads', val: `${clubStats.teams || 5}+ Teams`, accent: '#5AC8FA' },
          { label: 'Registered Players', val: `${clubStats.players || 90}+ Players`, accent: '#30D158' },
          { label: 'Age Pathways', val: 'U13 · U15 · U21 · Wazae', accent: '#BF5AF2' },
        ].map((item) => (
          <div
            key={item.label}
            style={{
              background: '#161618',
              border: '1px solid rgba(255, 255, 255, 0.08)',
              borderRadius: '14px',
              padding: '14px 16px',
            }}
          >
            <div style={{ fontSize: '11px', color: '#8E8E93', textTransform: 'uppercase', fontWeight: 800 }}>
              {item.label}
            </div>
            <div style={{ fontSize: '18px', fontWeight: 900, color: item.accent, marginTop: '4px' }}>
              {item.val}
            </div>
          </div>
        ))}
      </div>

      {/* Main Content Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '14px' }}>
        <section
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '18px',
          }}
        >
          <h2 style={{ margin: '0 0 8px', fontSize: '17px', fontWeight: 900, color: '#FF9500' }}>
            🏟️ Home Ground &amp; Matchdays
          </h2>
          <p style={{ margin: '0 0 10px', fontSize: '13.5px', color: '#D1D1D6', lineHeight: 1.65 }}>
            Our home matches and training sessions are hosted at <strong>Thoome Primary School Ground</strong> in Ruiru,
            Kiambu County. Weekend matchdays feature back-to-back league fixtures, cup ties, and external friendlies
            against visiting teams from across Kiambu and Nairobi.
          </p>
          <div style={{ fontSize: '12.5px', color: '#AEAEB2', display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <span>📍 Venue: Thoome Primary School Ground, Ruiru</span>
            <span>📅 Matchdays: Weekends &amp; scheduled midweek friendlies</span>
            <span>🧹 Community Pitch Care: Rotating team Matchday Duty Roster</span>
          </div>
        </section>

        <section
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '18px',
          }}
        >
          <h2 style={{ margin: '0 0 8px', fontSize: '17px', fontWeight: 900, color: '#30D158' }}>
            🏆 League, Cup &amp; Youth Pathways
          </h2>
          <p style={{ margin: '0 0 10px', fontSize: '13.5px', color: '#D1D1D6', lineHeight: 1.65 }}>
            Ruiru Titans FC runs a full seasonal football calendar powered by live digital scorekeeping, official
            match sheets, and transparent player analytics:
          </p>
          <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: '#C7C7CC', lineHeight: 1.7 }}>
            <li><strong>Ruiru Titans League:</strong> Full round-robin championship with live standings and form.</li>
            <li><strong>Knockout Cup:</strong> Group stage and knockout brackets crowning seasonal cup champions.</li>
            <li><strong>Friendly Matches:</strong> External fixtures and internal club test matches.</li>
            <li><strong>Youth &amp; Senior Categories:</strong> U13 (&lt;14), U15 (&lt;17), U21 (&lt;23), and Wazae (23+).</li>
          </ul>
        </section>

        <section
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '18px',
          }}
        >
          <h2 style={{ margin: '0 0 8px', fontSize: '17px', fontWeight: 900, color: '#5AC8FA' }}>
            📜 Club History &amp; Values
          </h2>
          <p style={{ margin: 0, fontSize: '13.5px', color: '#D1D1D6', lineHeight: 1.65 }}>
            Built from grassroots football in Ruiru, Ruiru Titans FC combines passion for the game with structured
            discipline. Every match is officiated, recorded, and archived — giving players a fair platform to track
            goals, assists, Team of the Week (TOTW) honors, and training progression across seasons.
          </p>
        </section>

        <section
          style={{
            background: '#161618',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderRadius: '14px',
            padding: '18px',
          }}
        >
          <h2 style={{ margin: '0 0 8px', fontSize: '17px', fontWeight: 900, color: '#BF5AF2' }}>
            📬 Contact &amp; Match Inquiries
          </h2>
          <p style={{ margin: '0 0 12px', fontSize: '13.5px', color: '#D1D1D6', lineHeight: 1.65 }}>
            Interested in joining a squad, scheduling an external friendly match with Ruiru Titans FC (U13, U15, U21, or
            Senior), or partnering with the club?
          </p>
          <div style={{ fontSize: '13px', color: '#E5E5EA', display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <span>📍 Location: Thoome Primary School Ground, Ruiru, Kenya</span>
            <span>🌐 Official Portal: <a href="https://ruirutitans.com/" style={{ color: '#FF9500', textDecoration: 'none', fontWeight: 700 }}>ruirutitans.com</a></span>
            <span>🤝 Friendlies &amp; Trials: Visit us on matchdays at Thoome Primary or reach club management through the portal.</span>
          </div>
        </section>
      </div>

      {/* Crawl-Friendly Internal Navigation Strip */}
      <nav
        aria-label="Explore Ruiru Titans FC"
        style={{
          background: '#161618',
          border: '1px solid rgba(255, 255, 255, 0.08)',
          borderRadius: '14px',
          padding: '16px',
          display: 'flex',
          flexWrap: 'wrap',
          gap: '10px',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <span style={{ fontSize: '12.5px', fontWeight: 800, color: '#AEAEB2', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Explore Club Pages
        </span>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
          {[
            { href: '/fixtures/', view: 'fixtures', label: '⚽ Upcoming Fixtures' },
            { href: '/results/', view: 'results', label: '✅ Match Results' },
            { href: '/standings/', view: 'table', label: '📊 Live Standings' },
            { href: '/friendlies/', view: 'friendlies', label: '🤝 Friendly Matches' },
            { href: '/stats/', view: 'stats', label: '📈 Player Stats' },
          ].map((link) => (
            <a
              key={link.href}
              href={link.href}
              onClick={(e) => handleLinkClick(e, link.view)}
              style={{
                background: '#1F1F23',
                color: '#FFFFFF',
                border: '1px solid rgba(255, 255, 255, 0.14)',
                borderRadius: '999px',
                padding: '7px 14px',
                fontSize: '12.5px',
                fontWeight: 800,
                textDecoration: 'none',
              }}
            >
              {link.label}
            </a>
          ))}
        </div>
      </nav>
    </article>
  );
}
