import { useCallback, useEffect, useState } from 'react';
import {
  BookOpen,
  Building2,
  CircleCheck,
  FlaskConical,
  LayoutDashboard,
  Lock,
  ShieldX,
  TriangleAlert,
  Gauge,
} from 'lucide-react';
import { api, personaStore } from './api';
import type { Me, TrackerState } from './types';
import { initials } from './util';
import DemoPanel from './components/DemoPanel';
import BoardPage from './pages/BoardPage';
import ExceptionsPage from './pages/ExceptionsPage';
import ReferencePage from './pages/ReferencePage';
import TrackerPage from './pages/TrackerPage';

type Tab = 'tracker' | 'board' | 'exceptions' | 'reference';

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [facility, setFacility] = useState<string>('');
  const [tab, setTab] = useState<Tab>('tracker');
  const [asOf, setAsOf] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [demoOpen, setDemoOpen] = useState(false);
  const [trackerState, setTrackerState] = useState<TrackerState | null>(null);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);

  const toast = useCallback((text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4200);
  }, []);

  const loadMe = useCallback(async () => {
    try {
      const m = await api.me();
      setMe(m);
      if (m.user) {
        setFacility((cur) =>
          m.user!.facilities.some((f) => f.facility_code === cur) ? cur : m.user!.default_facility,
        );
      }
      setLoadError(null);
    } catch (e) {
      setLoadError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    void loadMe();
  }, [loadMe]);

  const switchPersona = async (email: string | null) => {
    personaStore.set(email);
    setFacility('');
    setTrackerState(null);
    await loadMe();
    setRefreshKey((k) => k + 1);
  };

  const reset = async () => {
    if (!facility) return;
    const res = await api.reset(facility, asOf);
    setTrackerState(res.state);
    setRefreshKey((k) => k + 1);
    toast(`Cleared today's data for ${facility}.`);
  };

  if (loadError) {
    return (
      <div className="center-screen">
        <div className="card center-card">
          <TriangleAlert size={34} color="var(--amber)" />
          <h2>Cannot reach the tracker</h2>
          <p>{loadError}</p>
        </div>
      </div>
    );
  }
  if (!me) {
    return (
      <div className="center-screen">
        <span className="spinner dark" style={{ width: 38, height: 38 }} />
      </div>
    );
  }
  if (!me.configured || !me.user) {
    return (
      <div className="center-screen">
        <div className="card center-card">
          <ShieldX size={38} color="var(--red)" />
          <h2>You are not set up yet</h2>
          <p>
            {me.email || 'Your account'} is not assigned to a facility. Ask your administrator to add you to the user
            list so the tracker can lock you to the right clinic.
          </p>
          {me.demo_mode && me.personas.length > 0 && (
            <p style={{ marginTop: 14 }}>
              <button className="btn primary" onClick={() => void switchPersona(me.personas[0].email)}>
                Continue as {me.personas[0].name}
              </button>
            </p>
          )}
        </div>
      </div>
    );
  }

  const user = me.user;
  const fac = user.facilities.find((f) => f.facility_code === facility) ?? user.facilities[0];

  return (
    <div className="app">
      <header className="header">
        <div className="header-inner">
          <div className="brand">
            <div className="logo">
              <i />
              <i />
            </div>
            <div>
              <div className="brand-title">ASC / OBL Tracker</div>
              <div className="brand-sub">Clinic mode tracking and daily sign-off</div>
            </div>
          </div>

          {user.facilities.length > 1 ? (
            <div className="chip-btn" title="You are configured for several facilities">
              <Building2 size={16} />
              <select value={fac.facility_code} onChange={(e) => setFacility(e.target.value)} aria-label="Facility">
                {user.facilities.map((f) => (
                  <option key={f.facility_code} value={f.facility_code}>
                    {f.facility_code} - {f.facility_name}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="chip-btn" title="Your facility is assigned to your account and cannot be changed">
              <Lock size={14} />
              <span className="code">{fac.facility_code}</span>
              {fac.facility_name}
            </div>
          )}

          <div className="user-chip">
            <div className="avatar">{initials(user.name)}</div>
            <div>
              <div className="name">
                {user.name} {me.demo_mode && me.email !== me.real_email && <span className="demo-badge">DEMO</span>}
              </div>
              <div className="role">
                {user.role_label}
                {fac.can_signoff ? ' · sign-off role' : ''}
              </div>
            </div>
          </div>
        </div>
        <nav className="tabs">
          {(
            [
              ['tracker', 'Tracker', Gauge],
              ['board', 'Sign-off board', LayoutDashboard],
              ['exceptions', 'Exceptions', TriangleAlert],
              ['reference', 'Reference', BookOpen],
            ] as const
          ).map(([key, label, Icon]) => (
            <button key={key} className={`tab ${tab === key ? 'active' : ''}`} onClick={() => setTab(key)}>
              <Icon size={16} /> {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="main">
        {tab === 'tracker' && (
          <TrackerPage
            facility={fac.facility_code}
            asOf={asOf}
            refreshKey={refreshKey}
            toast={toast}
            onState={setTrackerState}
          />
        )}
        {tab === 'board' && (
          <BoardPage
            asOf={asOf}
            refreshKey={refreshKey}
            onOpen={(code) => {
              setFacility(code);
              setTab('tracker');
            }}
          />
        )}
        {tab === 'exceptions' && (
          <ExceptionsPage
            facility={fac.facility_code}
            facilities={user.facilities}
            asOf={asOf}
            refreshKey={refreshKey}
          />
        )}
        {tab === 'reference' && <ReferencePage facility={fac.facility_code} todayDow={trackerState?.now.dow ?? null} />}
      </main>

      <div className="footer">
        ASC / OBL Tracker · built on Databricks Apps and Lakebase {me.demo_mode ? '· demo with mock data' : ''}
      </div>

      {me.demo_mode &&
        (demoOpen ? (
          <DemoPanel
            me={me}
            state={trackerState}
            asOf={asOf}
            onAsOf={setAsOf}
            onPersona={(e) => void switchPersona(e)}
            onReset={() => void reset()}
            onClose={() => setDemoOpen(false)}
          />
        ) : (
          <button className="demo-fab" onClick={() => setDemoOpen(true)}>
            <FlaskConical size={18} /> Demo tools
          </button>
        ))}

      <div className="toast-wrap">
        {toasts.map((t) => (
          <div className="toast" key={t.id}>
            <CircleCheck size={18} />
            {t.text}
          </div>
        ))}
      </div>
    </div>
  );
}
