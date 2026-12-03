import { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import type { Reference, RuleRow } from '../types';

const OUTCOME: Record<RuleRow['kind'], { label: string; cls: string }> = {
  write: { label: 'Record it', cls: 'obl' },
  confirm: { label: 'Ask first', cls: 'amber' },
  abort: { label: 'Block', cls: 'red' },
};

function outcome(r: RuleRow) {
  if (r.kind === 'confirm' && r.is_backfill) return { label: 'Offer backfill', cls: 'asc' };
  if (r.kind === 'confirm' && r.requires_explanation) return { label: 'Require explanation', cls: 'amber' };
  return OUTCOME[r.kind];
}

export default function ReferencePage({ facility, todayDow }: { facility: string; todayDow: string | null }) {
  const [ref, setRef] = useState<Reference | null>(null);
  const [action, setAction] = useState<string>('ALL');
  const [sched, setSched] = useState<string>('ALL');

  useEffect(() => {
    void api.reference().then(setRef);
  }, []);

  const rules = useMemo(
    () =>
      (ref?.rules ?? []).filter(
        (r) => (action === 'ALL' || r.action === action) && (sched === 'ALL' || r.scheduled === sched),
      ),
    [ref, action, sched],
  );

  if (!ref)
    return (
      <div className="center-screen">
        <span className="spinner dark" style={{ width: 34, height: 34 }} />
      </div>
    );

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Reference</h2>
          <p>The configuration that drives the app. All of it lives in Lakebase tables and can be edited there.</p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-pad" style={{ paddingBottom: 6 }}>
          <div className="card-title" style={{ marginBottom: 0 }}>
            Default ASC schedule (outside the window the clinic is expected to run OBL)
          </div>
        </div>
        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>Facility</th>
                {ref.days.map((d) => (
                  <th key={d} className={d === todayDow ? 'today' : ''}>
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ref.schedule.map((row) => (
                <tr key={row.code} className={row.code === facility ? 'me' : ''}>
                  <td>
                    <b>{row.code}</b>
                    <div className="muted" style={{ fontSize: 12 }}>
                      {row.name}
                    </div>
                  </td>
                  {row.days.map((d, i) => (
                    <td key={i} className={ref.days[i] === todayDow ? 'today' : ''}>
                      {d ? (
                        <span className="cell-asc">
                          {d.start} - {d.stop}
                        </span>
                      ) : (
                        <span className="cell-none">NO-ASC</span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="two-col" style={{ gridTemplateColumns: 'minmax(0, 2.2fr) minmax(0, 1fr)' }}>
        <div className="card card-pad">
          <div className="card-title">Action rules: what happens on every click ({ref.rules.length} combinations)</div>
          <div className="filters">
            {['ALL', 'OBL-BEG', 'OBL-END', 'ASC-BEG', 'ASC-END'].map((a) => (
              <button key={a} className={`filter ${action === a ? 'active' : ''}`} onClick={() => setAction(a)}>
                {a === 'ALL' ? 'All actions' : a}
              </button>
            ))}
            <span style={{ width: 10 }} />
            {['ALL', 'ASC', 'OBL'].map((s) => (
              <button key={s} className={`filter ${sched === s ? 'active' : ''}`} onClick={() => setSched(s)}>
                {s === 'ALL' ? 'Any schedule' : `Scheduled ${s}`}
              </button>
            ))}
          </div>
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Click</th>
                  <th>Schedule</th>
                  <th>Previous click</th>
                  <th>Outcome</th>
                  <th>What the user sees</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((r) => {
                  const o = outcome(r);
                  return (
                    <tr key={r.id}>
                      <td className="muted">{r.id}</td>
                      <td>
                        <span className={`pill ${r.action.startsWith('OBL') ? 'obl' : 'asc'}`}>{r.action}</span>
                      </td>
                      <td>{r.scheduled}</td>
                      <td>{r.previous === 'none' ? <span className="muted">none yet</span> : r.previous}</td>
                      <td>
                        <span className={`pill ${o.cls}`}>{o.label}</span>
                        {r.email && (
                          <div style={{ marginTop: 4 }}>
                            <span className="pill gray">E-mails management</span>
                          </div>
                        )}
                      </td>
                      <td style={{ fontSize: 13, color: 'var(--text-2)', minWidth: 260 }}>
                        {r.message ?? <span className="muted">Recorded silently</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card card-pad">
          <div className="card-title">E-mail contacts</div>
          {ref.contacts.map((c, i) => (
            <div className="field-row" key={i}>
              <span>
                <b style={{ color: 'var(--text)' }}>{c.contact_name}</b>
                <div className="muted" style={{ fontSize: 12 }}>
                  {c.contact_email}
                </div>
              </span>
              <span className={`pill ${c.role === 'VP_OPS' ? 'asc' : 'gray'}`} style={{ alignSelf: 'center' }}>
                {c.role === 'VP_OPS' ? 'VP Ops' : `Clinic Mgr ${c.facility_code}`}
              </span>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
