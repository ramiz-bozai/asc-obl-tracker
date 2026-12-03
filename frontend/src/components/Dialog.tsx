import { useEffect, useRef, useState } from 'react';
import { CircleAlert, Info, TriangleAlert } from 'lucide-react';

export interface DialogSpec {
  tone: 'warn' | 'error' | 'info';
  title: string;
  message: string;
  rule?: { id: number; key: string } | null;
  explanationPrompt?: string | null;
  error?: string | null;
  confirmLabel: string;
  cancelLabel?: string | null;
}

interface Props {
  spec: DialogSpec;
  busy?: boolean;
  onConfirm: (explanation: string) => void;
  onCancel: () => void;
}

const ICONS = { warn: TriangleAlert, error: CircleAlert, info: Info };

export default function Dialog({ spec, busy, onConfirm, onCancel }: Props) {
  const [text, setText] = useState('');
  const ref = useRef<HTMLTextAreaElement>(null);
  const Icon = ICONS[spec.tone];
  const needsText = !!spec.explanationPrompt;

  useEffect(() => {
    if (needsText) ref.current?.focus();
  }, [needsText]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onCancel();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);

  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
      <div className="dialog" role="dialog" aria-modal="true">
        <div className={`dialog-icon ${spec.tone}`}>
          <Icon size={26} />
        </div>
        <h3>{spec.title}</h3>
        <p>{spec.message}</p>
        {needsText && (
          <>
            <label htmlFor="explain">{spec.explanationPrompt}</label>
            <textarea
              id="explain"
              ref={ref}
              className="textarea"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Type your explanation here"
            />
            {spec.error && <div className="field-error">{spec.error}</div>}
          </>
        )}
        <div className="dialog-actions">
          {spec.cancelLabel && (
            <button className="btn ghost" onClick={onCancel} disabled={busy}>
              {spec.cancelLabel}
            </button>
          )}
          <button
            className={`btn ${spec.tone === 'error' ? 'primary' : 'amber'}`}
            disabled={busy || (needsText && text.trim().length === 0)}
            onClick={() => onConfirm(text)}
          >
            {busy && <span className="spinner dark" />}
            {spec.confirmLabel}
          </button>
        </div>
        {spec.rule && (
          <div className="rule-chip" title="Matched row of the decision table (see the Reference tab)">
            Rule {spec.rule.id}: {spec.rule.key}
          </div>
        )}
      </div>
    </div>
  );
}
