import { CircleCheck, Clock, Hospital, MapPin, Stethoscope, TriangleAlert } from 'lucide-react';
import type { TrackerState } from '../types';
import { formatDuration, tzAbbrev } from '../util';

export default function StatusHero({ state }: { state: TrackerState }) {
  const { current, events, now, schedule, scheduled_mode } = state;
  const mode = current.mode;
  const tone = state.signoff ? 'obl' : mode === 'ASC' ? 'asc' : mode === 'OBL' ? 'obl' : 'idle';
  const last = events[events.length - 1];
  const offSchedule = !state.signoff && mode !== null && mode !== scheduled_mode;

  const signed = state.signoff;
  const title = signed
    ? 'Day signed off'
    : mode
      ? `Operating in ${mode} mode`
      : events.length
        ? 'Between modes'
        : 'No mode recorded yet';
  const sub = signed
    ? `Signed off by ${signed.by} at ${signed.at}. Nothing more can be recorded today.`
    : mode
      ? `Since ${current.since} · ${formatDuration(now.minute - (current.since_min ?? now.minute))} so far`
      : last
        ? `Last activity: ${last.label} at ${last.time}`
        : 'Click ASC Begin or OBL Begin to start tracking today.';
  const Icon = signed ? CircleCheck : mode === 'ASC' ? Hospital : mode === 'OBL' ? Stethoscope : Clock;

  return (
    <div className={`card hero ${tone}`}>
      <div className={`hero-icon ${mode && !signed ? 'live' : ''}`}>
        <Icon size={36} />
      </div>
      <div className="hero-body">
        <div className="hero-eyebrow">{now.date_label}</div>
        <div className="hero-title">{title}</div>
        <div className="hero-sub">{sub}</div>
        <div className="hero-meta">
          <span className="pill">
            <Clock size={13} /> {now.time} {tzAbbrev(state.facility.timezone)}
            {now.simulated ? ' (demo clock)' : ''}
          </span>
          <span className="pill">
            <MapPin size={13} /> Schedule says {scheduled_mode} now
          </span>
          <span className="pill">{schedule.has_asc ? `ASC window ${schedule.label}` : 'NO-ASC today'}</span>
          {offSchedule && (
            <span className="pill warn">
              <TriangleAlert size={13} /> Off schedule: {mode} during {scheduled_mode} window
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
