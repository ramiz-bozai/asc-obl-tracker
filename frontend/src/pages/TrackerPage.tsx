import { useCallback, useEffect, useState } from 'react';
import { Activity, CalendarClock } from 'lucide-react';
import { api } from '../api';
import type { ActionKey, ActionResult, TrackerState } from '../types';
import { useInterval } from '../util';
import ActionPad from '../components/ActionPad';
import ActivityFeed from '../components/ActivityFeed';
import Dialog, { type DialogSpec } from '../components/Dialog';
import SignoffCard from '../components/SignoffCard';
import StatusHero from '../components/StatusHero';
import Timeline from '../components/Timeline';

interface Props {
  facility: string;
  asOf: string | null;
  refreshKey: number;
  toast: (m: string) => void;
  onState: (s: TrackerState) => void;
}

interface Pending {
  source: 'action' | 'signoff';
  action?: ActionKey;
  variant: 'abort' | 'confirm';
  spec: DialogSpec;
}

const ACTION_TITLES: Record<ActionKey, string> = {
  'OBL-BEG': 'OBL Begin',
  'OBL-END': 'OBL End',
  'ASC-BEG': 'ASC Begin',
  'ASC-END': 'ASC End',
};

export default function TrackerPage({ facility, asOf, refreshKey, toast, onState }: Props) {
  const [state, setState] = useState<TrackerState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<ActionKey | null>(null);
  const [signing, setSigning] = useState(false);
  const [comment, setComment] = useState('');
  const [pending, setPending] = useState<Pending | null>(null);

  const apply = useCallback(
    (s: TrackerState) => {
      setState(s);
      onState(s);
    },
    [onState],
  );

  const load = useCallback(async () => {
    try {
      apply(await api.state(facility, asOf));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [facility, asOf, apply]);

  useEffect(() => {
    setState(null);
    setComment('');
    setPending(null);
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [facility, asOf, refreshKey]);

  // Live mode: keep the clock and elapsed timers fresh.
  useInterval(() => void load(), asOf ? null : 30000);

  const handle = (res: ActionResult, source: 'action' | 'signoff', action?: ActionKey) => {
    if (res.status === 'ok') {
      if (res.state) apply(res.state);
      setPending(null);
      toast(res.message);
      return;
    }
    const base = { message: res.message, rule: res.rule };
    if (res.status === 'abort') {
      const permission = res.reason === 'permission';
      const label = action ? ACTION_TITLES[action] : '';
      const spec: DialogSpec = {
        ...base,
        tone: permission ? 'error' : 'warn',
        title: permission
          ? 'Sign-off not permitted'
          : source === 'signoff'
            ? 'Cannot sign off yet'
            : `${label}: no action taken`,
        confirmLabel: 'OK',
        cancelLabel: null,
      };
      setPending({ source, action, variant: 'abort', spec });
      return;
    }
    const spec: DialogSpec = {
      ...base,
      tone: res.requires_explanation ? 'warn' : 'info',
      title: res.requires_explanation ? 'Exception: please explain' : 'Please confirm',
      explanationPrompt: res.explanation_prompt,
      error: res.error,
      confirmLabel: 'OK',
      cancelLabel: res.allow_cancel ? 'Cancel' : null,
    };
    setPending({ source, action, variant: 'confirm', spec });
  };

  const runAction = async (action: ActionKey, confirmed = false, explanation?: string) => {
    setBusy(action);
    try {
      handle(await api.act(facility, action, asOf, confirmed, explanation), 'action', action);
    } catch (e) {
      toast((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const runSignoff = async (confirmed = false) => {
    setSigning(true);
    try {
      handle(await api.signoff(facility, comment, asOf, confirmed), 'signoff');
    } catch (e) {
      toast((e as Error).message);
    } finally {
      setSigning(false);
    }
  };

  const onConfirm = (explanation: string) => {
    if (!pending) return;
    if (pending.variant === 'abort') {
      setPending(null);
      return;
    }
    if (pending.source === 'action' && pending.action) void runAction(pending.action, true, explanation);
    else void runSignoff(true);
  };

  if (error && !state) {
    return (
      <div className="center-screen">
        <div className="card center-card">
          <h2>Something went wrong</h2>
          <p>{error}</p>
        </div>
      </div>
    );
  }
  if (!state) {
    return (
      <div className="center-screen">
        <span className="spinner dark" style={{ width: 34, height: 34 }} />
      </div>
    );
  }

  return (
    <>
      <div className="grid-tracker">
        <div className="stack">
          <StatusHero state={state} />
          <ActionPad state={state} busy={busy} onAction={(a) => void runAction(a)} />
          <div className="card card-pad">
            <div className="card-title">
              <CalendarClock size={15} /> Schedule vs actual
            </div>
            <Timeline state={state} />
          </div>
        </div>
        <div className="stack">
          <SignoffCard
            state={state}
            comment={comment}
            onComment={setComment}
            busy={signing}
            onSignoff={() => void runSignoff()}
          />
          <div className="card card-pad">
            <div className="card-title">
              <Activity size={15} /> Activity for today
            </div>
            <ActivityFeed events={state.events} />
          </div>
        </div>
      </div>
      {pending && (
        <Dialog spec={pending.spec} busy={busy !== null || signing} onConfirm={onConfirm} onCancel={() => setPending(null)} />
      )}
    </>
  );
}
