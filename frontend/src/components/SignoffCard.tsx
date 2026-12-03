import { CircleCheck, ClipboardCheck, Lock, ShieldAlert } from 'lucide-react';
import type { TrackerState } from '../types';

interface Props {
  state: TrackerState;
  comment: string;
  onComment: (v: string) => void;
  busy: boolean;
  onSignoff: () => void;
}

export default function SignoffCard({ state, comment, onComment, busy, onSignoff }: Props) {
  const so = state.signoff;
  const blockers = state.signoff_blockers.filter((b) => b !== 'Today is already signed off.');

  return (
    <div className="card card-pad">
      <div className="signoff-head">
        <ClipboardCheck size={22} /> Daily Sign-Off
      </div>

      <div className="field-row">
        <b>Date</b>
        <span>{state.now.date_label}</span>
      </div>
      <div className="field-row">
        <b>Published ASC schedule</b>
        <span>{so?.published_schedule ?? state.schedule.label}</span>
      </div>
      <div className="field-row">
        <b>Exceptions today</b>
        <span>{state.exception_count}</span>
      </div>

      {so ? (
        <div className="signed" style={{ marginTop: 14 }}>
          <h3>
            <CircleCheck size={20} /> Signed off
          </h3>
          <p style={{ fontSize: 13.5, marginTop: 4, color: 'var(--text-2)' }}>
            {so.by} at {so.at}. The day is now locked.
          </p>
          {so.comment && <div className="quote">{so.comment}</div>}
        </div>
      ) : (
        <div style={{ marginTop: 14 }}>
          <label style={{ fontSize: 13, fontWeight: 700 }} htmlFor="comment">
            Comment
          </label>
          <textarea
            id="comment"
            className="textarea"
            value={comment}
            onChange={(e) => onComment(e.target.value)}
            placeholder="Include exception notes and info regarding morning/afternoon huddle: who attended, etc."
            style={{ marginTop: 6 }}
          />
          <div className="hint">Saved with the sign-off together with a snapshot of today's published schedule.</div>
          {blockers.length > 0 && (
            <ul className="blockers">
              {blockers.map((b) => (
                <li key={b}>
                  {b.includes('sign-off role') ? <Lock size={15} /> : <ShieldAlert size={15} />}
                  {b}
                </li>
              ))}
            </ul>
          )}
          <button className={`btn primary block ${blockers.length ? 'dim' : ''}`} disabled={busy} onClick={onSignoff}>
            {busy ? <span className="spinner" /> : <ClipboardCheck size={18} />} Sign off the day
          </button>
        </div>
      )}
    </div>
  );
}
