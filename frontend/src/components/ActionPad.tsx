import { Play, Square } from 'lucide-react';
import type { ActionKey, Hint, TrackerState } from '../types';

const LAYOUT: { key: ActionKey; label: string; mode: 'obl' | 'asc'; end: boolean }[] = [
  { key: 'OBL-BEG', label: 'OBL Begin', mode: 'obl', end: false },
  { key: 'ASC-BEG', label: 'ASC Begin', mode: 'asc', end: false },
  { key: 'OBL-END', label: 'OBL End', mode: 'obl', end: true },
  { key: 'ASC-END', label: 'ASC End', mode: 'asc', end: true },
];

const HINT_TEXT: Record<Hint, string> = {
  ready: 'Ready',
  confirm: 'Needs your input',
  blocked: 'Not available now (tap to see why)',
  locked: 'Day is signed off',
};

interface Props {
  state: TrackerState;
  busy: ActionKey | null;
  onAction: (a: ActionKey) => void;
}

export default function ActionPad({ state, busy, onAction }: Props) {
  const open = state.current.mode;
  const recommended: ActionKey | null = state.signoff
    ? null
    : open
      ? (`${open}-END` as ActionKey)
      : (`${state.scheduled_mode}-BEG` as ActionKey);

  return (
    <div className="pad">
      {LAYOUT.map(({ key, label, mode, end }) => {
        const h = state.actions[key].hint;
        const isBusy = busy === key;
        return (
          <button
            key={key}
            className={`act ${mode} ${end ? 'end' : ''} ${h === 'blocked' ? 'blocked' : ''} ${h === 'locked' ? 'locked' : ''} ${
              recommended === key && h !== 'blocked' ? 'recommend' : ''
            }`}
            disabled={busy !== null || h === 'locked'}
            onClick={() => onAction(key)}
            aria-label={label}
          >
            <span>{isBusy ? <span className="spinner" /> : label}</span>
            <span className="sub">
              {!isBusy && (end ? <Square size={11} fill="currentColor" /> : <Play size={11} fill="currentColor" />)}
              {HINT_TEXT[h]}
            </span>
          </button>
        );
      })}
    </div>
  );
}
