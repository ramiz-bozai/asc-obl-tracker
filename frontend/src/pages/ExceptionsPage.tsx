import { useEffect, useState } from 'react';
import { Mail } from 'lucide-react';
import { api } from '../api';
import type { ExceptionRow, Facility, NotificationRow } from '../types';

interface Props {
  facility: string;
  facilities: Facility[];
  asOf: string | null;
  refreshKey: number;
}

export default function ExceptionsPage({ facility, facilities, asOf, refreshKey }: Props) {
  const [scope, setScope] = useState<string | null>(facility);
  const [rows, setRows] = useState<ExceptionRow[] | null>(null);
  const [mails, setMails] = useState<NotificationRow[]>([]);

  useEffect(() => setScope(facility), [facility]);

  useEffect(() => {
    setRows(null);
    void api.exceptions(scope, asOf).then(setRows).catch(() => setRows([]));
  }, [scope, asOf, refreshKey]);

  useEffect(() => {
    void api.notifications(facility).then(setMails).catch(() => setMails([]));
  }, [facility, refreshKey]);

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Exceptions</h2>
          <p>Every time a mode ran outside the default schedule, with the explanation the user gave.</p>
        </div>
      </div>

      {facilities.length > 1 && (
        <div className="filters">
          <button className={`filter ${scope === null ? 'active' : ''}`} onClick={() => setScope(null)}>
            All my facilities
          </button>
          {facilities.map((f) => (
            <button
              key={f.facility_code}
              className={`filter ${scope === f.facility_code ? 'active' : ''}`}
              onClick={() => setScope(f.facility_code)}
            >
              {f.facility_code}
            </button>
          ))}
        </div>
      )}

      <div className="two-col">
        <div className="card">
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Facility</th>
                  <th>User</th>
                  <th>Action</th>
                  <th>Explanation</th>
                </tr>
              </thead>
              <tbody>
                {rows === null && (
                  <tr>
                    <td colSpan={5} className="empty">
                      Loading...
                    </td>
                  </tr>
                )}
                {rows?.length === 0 && (
                  <tr>
                    <td colSpan={5} className="empty">
                      No exceptions in the last 30 days.
                    </td>
                  </tr>
                )}
                {rows?.map((r) => (
                  <tr key={r.id}>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <b>{r.date}</b>
                      <div className="muted" style={{ fontSize: 12 }}>
                        {r.time}
                      </div>
                    </td>
                    <td>
                      <span className="pill gray">{r.facility_code}</span>
                    </td>
                    <td>{r.user_name}</td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <span className={`pill ${r.action.startsWith('OBL') ? 'obl' : 'asc'}`}>{r.action}</span>
                      <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                        scheduled {r.scheduled_mode}
                      </div>
                    </td>
                    <td style={{ minWidth: 240 }}>{r.response}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card card-pad">
          <div className="card-title">
            <Mail size={15} /> Management notifications ({facility})
          </div>
          {mails.length === 0 && <div className="empty">No notifications for this facility yet.</div>}
          {mails.map((m) => (
            <div className="mail" key={m.id}>
              <div className="subj">{m.subject}</div>
              <div className="body">{m.body}</div>
              <div className="rcpts">
                {m.recipients.map((r) => (
                  <span className="rcpt" key={r}>
                    {r}
                  </span>
                ))}
              </div>
              <div className="muted" style={{ fontSize: 11.5, marginTop: 8 }}>
                {m.when} · status: {m.status}
              </div>
            </div>
          ))}
          <div className="hint" style={{ marginTop: 12 }}>
            Notifications are written to an outbox table. In this demo they are marked SIMULATED; production would hand
            them to your e-mail service.
          </div>
        </div>
      </div>
    </>
  );
}
