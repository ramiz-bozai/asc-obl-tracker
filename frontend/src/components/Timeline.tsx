import type { TrackerState } from '../types';
import { formatDuration, minuteLabel } from '../util';

export default function Timeline({ state }: { state: TrackerState }) {
  const { schedule, intervals, now } = state;
  const starts = [5 * 60, ...intervals.map((i) => i.start_min), ...(schedule.start_min != null ? [schedule.start_min] : [])];
  const lo = Math.floor(Math.min(...starts) / 60) * 60;
  const hiRaw = Math.max(20 * 60, now.minute + 60, schedule.stop_min ?? 0, ...intervals.map((i) => i.end_min));
  const hi = Math.ceil(hiRaw / 60) * 60;
  const span = hi - lo;
  const pct = (m: number) => `${(((m - lo) / span) * 100).toFixed(3)}%`;
  const width = (a: number, b: number) => `${(((b - a) / span) * 100).toFixed(3)}%`;

  const ticks: number[] = [];
  for (let m = lo; m <= hi; m += 120) ticks.push(m);

  return (
    <div className="tl">
      <div style={{ position: 'relative' }}>
        <div className="tl-row">
          <div className="tl-label">Scheduled</div>
          <div className="tl-track sched">
            {schedule.has_asc && schedule.start_min != null && schedule.stop_min != null && (
              <div
                className="tl-seg asc"
                style={{ left: pct(schedule.start_min), width: width(schedule.start_min, schedule.stop_min) }}
                title={`ASC ${schedule.label}`}
              >
                ASC {schedule.label}
              </div>
            )}
            {!schedule.has_asc && (
              <div className="tl-seg" style={{ left: 0, right: 0, color: 'var(--obl-dark)' }}>
                NO-ASC today: OBL all day
              </div>
            )}
          </div>
        </div>
        <div className="tl-row">
          <div className="tl-label">Actual</div>
          <div className="tl-track">
            {intervals.map((i, idx) => (
              <div
                key={idx}
                className={`tl-seg ${i.mode.toLowerCase()} ${i.open ? 'open' : ''}`}
                style={{ left: pct(i.start_min), width: width(i.start_min, Math.max(i.end_min, i.start_min + 6)) }}
                title={`${i.mode} ${i.start} - ${i.end ?? 'now'} (${formatDuration(i.duration_min)})${
                  i.exception ? ' · exception' : ''
                }${i.backfill ? ' · backfilled' : ''}`}
              >
                {i.duration_min >= 50 ? `${i.mode} ${formatDuration(i.duration_min)}` : ''}
                {i.exception && <span className="exc" />}
              </div>
            ))}
            {intervals.length === 0 && (
              <div className="tl-seg" style={{ left: 0, right: 0, color: 'var(--text-3)', fontWeight: 600 }}>
                Nothing recorded yet today
              </div>
            )}
          </div>
        </div>
        {now.minute >= lo && now.minute <= hi && (
          <div className="tl-now" style={{ left: `calc(86px + (100% - 86px) * ${(now.minute - lo) / span})` }}>
            <span>{now.time}</span>
          </div>
        )}
      </div>
      <div className="tl-axis">
        {ticks.map((m) => (
          <span key={m} className="tl-tick" style={{ left: pct(m) }}>
            {minuteLabel(m).replace(':00', '')}
          </span>
        ))}
      </div>
      <div className="legend">
        <span>
          <i style={{ background: 'var(--asc)' }} />
          ASC
        </span>
        <span>
          <i style={{ background: 'var(--obl)' }} />
          OBL
        </span>
        <span>
          <i style={{ background: 'var(--amber)', borderRadius: '50%' }} />
          Exception explained
        </span>
        <span>
          <i style={{ background: 'repeating-linear-gradient(135deg,#eaf7f0,#eaf7f0 4px,#def2e8 4px,#def2e8 8px)' }} />
          OBL (outside the ASC window)
        </span>
      </div>
    </div>
  );
}
