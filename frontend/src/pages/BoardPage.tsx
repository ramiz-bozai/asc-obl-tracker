import { useCallback, useEffect, useState } from 'react';
import { CircleCheck, Hourglass, Radio, TriangleAlert, Moon } from 'lucide-react';
import { api } from '../api';
import type { Board, BoardFacility } from '../types';
import { useInterval } from '../util';

const STATUS: Record<BoardFacility['status'], { label: string; cls: string }> = {
  SIGNED_OFF: { label: 'Signed off', cls: 'obl' },
  MODE_OPEN: { label: 'Mode open', cls: 'asc' },
  AWAITING_SIGNOFF: { label: 'Awaiting sign-off', cls: 'amber' },
  NO_ACTIVITY: { label: 'No activity yet', cls: 'gray' },
};

interface Props {
  asOf: string | null;
  refreshKey: number;
  onOpen: (code: string) => void;
}

export default function BoardPage({ asOf, refreshKey, onOpen }: Props) {
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setBoard(await api.board(asOf));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [asOf]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);
  useInterval(() => void load(), asOf ? null : 30000);

  if (error) return <div className="empty">{error}</div>;
  if (!board)
    return (
      <div className="center-screen">
        <span className="spinner dark" style={{ width: 34, height: 34 }} />
      </div>
    );

  const count = (s: BoardFacility['status']) => board.facilities.filter((f) => f.status === s).length;
  const exceptions = board.facilities.reduce((n, f) => n + f.exception_count, 0);

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Sign-off board</h2>
          <p>{board.date_label} · every facility you are configured for, at a glance.</p>
        </div>
      </div>

      <div className="kpis">
        <Kpi n={count('SIGNED_OFF')} label="Signed off" icon={<CircleCheck size={18} />} color="var(--obl)" />
        <Kpi n={count('AWAITING_SIGNOFF')} label="Awaiting sign-off" icon={<Hourglass size={18} />} color="var(--amber)" />
        <Kpi n={count('MODE_OPEN')} label="Mode currently open" icon={<Radio size={18} />} color="var(--asc)" />
        <Kpi n={count('NO_ACTIVITY')} label="No activity yet" icon={<Moon size={18} />} color="var(--text-3)" />
        <Kpi n={exceptions} label="Exceptions today" icon={<TriangleAlert size={18} />} color="var(--red)" />
      </div>

      <div className="fac-grid">
        {board.facilities.map((f) => {
          const st = STATUS[f.status];
          return (
            <button className="card fac-card" key={f.code} onClick={() => onOpen(f.code)}>
              <div className="fac-top">
                <div className="fac-code">{f.code}</div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="fac-name">{f.name}</div>
                  <div className="fac-sub">
                    {f.local_time} local · ASC {f.schedule}
                  </div>
                </div>
                <span className={`pill ${st.cls}`}>{st.label}</span>
              </div>
              <div className="fac-row">
                <span className={`pill ${f.scheduled_mode.toLowerCase()}`}>Schedule: {f.scheduled_mode}</span>
                {f.current_mode && (
                  <span className={`pill ${f.current_mode.toLowerCase()}`}>
                    In {f.current_mode} since {f.since}
                  </span>
                )}
                {f.exception_count > 0 && (
                  <span className="pill amber">
                    <TriangleAlert size={12} /> {f.exception_count} exception{f.exception_count > 1 ? 's' : ''}
                  </span>
                )}
                {f.signed_by && (
                  <span className="pill light">
                    Signed by {f.signed_by} at {f.signed_at}
                  </span>
                )}
              </div>
              <div>
                <div className="strip">
                  {f.history.map((h) => (
                    <i
                      key={h.date}
                      className={`${h.state} ${h.exceptions > 0 ? 'exc' : ''}`}
                      title={`${h.dow} ${h.date}: ${h.state}${h.exceptions ? `, ${h.exceptions} exception(s)` : ''}`}
                    />
                  ))}
                </div>
                <div className="strip-caption" style={{ marginTop: 6 }}>
                  <span>14 days ago</span>
                  <span>today</span>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      <div className="legend" style={{ marginTop: 18 }}>
        <span>
          <i style={{ background: 'var(--obl)' }} />
          Signed off
        </span>
        <span>
          <i style={{ background: 'var(--red)' }} />
          Activity but no sign-off
        </span>
        <span>
          <i style={{ background: 'var(--amber)' }} />
          Awaiting today
        </span>
        <span>
          <i style={{ background: 'var(--asc)' }} />
          Mode open
        </span>
        <span>
          <i style={{ background: '#e8ecf3' }} />
          Closed / no activity
        </span>
      </div>
    </>
  );
}

function Kpi({ n, label, icon, color }: { n: number; label: string; icon: React.ReactNode; color: string }) {
  return (
    <div className="card kpi">
      <div style={{ color, marginBottom: 6 }}>{icon}</div>
      <div className="n">{n}</div>
      <div className="l">{label}</div>
    </div>
  );
}
