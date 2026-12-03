import { Clock, FlaskConical, RotateCcw, X } from 'lucide-react';
import type { Me, TrackerState } from '../types';
import { initials } from '../util';

interface Props {
  me: Me;
  state: TrackerState | null;
  asOf: string | null;
  onAsOf: (v: string | null) => void;
  onPersona: (email: string | null) => void;
  onReset: () => void;
  onClose: () => void;
}

const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
const hhmm = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

export default function DemoPanel({ me, state, asOf, onAsOf, onPersona, onReset, onClose }: Props) {
  const date = asOf?.slice(0, 10) ?? state?.now.date ?? new Date().toISOString().slice(0, 10);
  const time = asOf?.slice(11, 16) ?? '10:00';
  const sch = state?.schedule;
  const presets = [
    { label: 'Before ASC', t: sch?.start_min != null ? sch.start_min - 30 : 6 * 60 + 30 },
    { label: 'During ASC', t: sch?.start_min != null && sch.stop_min != null ? sch.start_min + Math.round((sch.stop_min - sch.start_min) / 3) : 10 * 60 },
    { label: 'After ASC', t: sch?.stop_min != null ? sch.stop_min + 45 : 16 * 60 + 30 },
    { label: 'End of day', t: 17 * 60 + 30 },
  ];

  return (
    <div className="demo-panel">
      <div className="demo-head">
        <FlaskConical size={19} /> Demo tools
        <button onClick={onClose} aria-label="Close">
          <X size={16} />
        </button>
      </div>

      <div className="demo-sec">
        <h4>Sign in as</h4>
        <button className={`persona ${me.email === me.real_email ? 'active' : ''}`} onClick={() => onPersona(null)}>
          <span className="avatar">{initials(me.user?.name ?? '?')}</span>
          <span>
            <div className="n">Me (real identity)</div>
            <div className="r">{me.real_email}</div>
          </span>
        </button>
        {me.personas
          .filter((p) => p.email !== me.real_email)
          .map((p) => (
            <button
              key={p.email}
              className={`persona ${me.email === p.email ? 'active' : ''}`}
              onClick={() => onPersona(p.email)}
            >
              <span className="avatar">{initials(p.name)}</span>
              <span style={{ flex: 1 }}>
                <div className="n">{p.name}</div>
                <div className="r">
                  {p.role_label} · {p.facilities.length > 3 ? `${p.facilities.length} facilities` : p.facilities.join(', ')}
                </div>
              </span>
              <span className={`pill ${p.can_signoff ? 'obl' : 'gray'}`}>{p.can_signoff ? 'Can sign off' : 'No sign-off'}</span>
            </button>
          ))}
        <div className="hint">
          In production the identity comes only from Databricks single sign-on. This switcher exists for demos.
        </div>
      </div>

      <div className="demo-sec">
        <h4>
          <Clock size={12} style={{ verticalAlign: -2 }} /> Clock
        </h4>
        <div className="presets" style={{ marginTop: 0, marginBottom: 10 }}>
          <button className={`filter ${asOf === null ? 'active' : ''}`} onClick={() => onAsOf(null)}>
            Live clock
          </button>
          <button
            className={`filter ${asOf !== null ? 'active' : ''}`}
            onClick={() => onAsOf(`${date}T${state ? hhmm(state.now.minute) : time}`)}
          >
            Simulated
          </button>
        </div>
        {asOf !== null && (
          <>
            <div className="clock-grid">
              <input className="input" type="date" value={date} onChange={(e) => onAsOf(`${e.target.value}T${time}`)} />
              <input className="input" type="time" value={time} onChange={(e) => onAsOf(`${date}T${e.target.value}`)} />
            </div>
            <div className="presets">
              {[15, 60, 180].map((d) => (
                <button
                  key={d}
                  className="filter"
                  onClick={() => onAsOf(`${date}T${hhmm(Math.min(toMin(time) + d, 23 * 60 + 59))}`)}
                >
                  +{d >= 60 ? `${d / 60} h` : `${d} min`}
                </button>
              ))}
            </div>
            <div className="presets">
              {presets.map((p) => (
                <button key={p.label} className="filter" onClick={() => onAsOf(`${date}T${hhmm(p.t)}`)}>
                  {p.label} ({hhmm(p.t)})
                </button>
              ))}
            </div>
            <div className="hint">
              The wall-clock time is interpreted in the facility's time zone, so you can show exceptions without waiting.
            </div>
          </>
        )}
      </div>

      <div className="demo-sec">
        <h4>Reset</h4>
        <button className="btn danger block" onClick={onReset}>
          <RotateCcw size={16} /> Clear today's data for {state?.facility.code}
        </button>
        <div className="hint">Deletes today's events, sign-off and notifications for this facility, so you can run the story again.</div>
      </div>
    </div>
  );
}
