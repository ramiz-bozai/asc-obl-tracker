import { RotateCcw, TriangleAlert } from 'lucide-react';
import type { EventRow } from '../types';

export default function ActivityFeed({ events }: { events: EventRow[] }) {
  if (events.length === 0) {
    return <div className="empty">No activity yet today. Every click you make will be listed here.</div>;
  }
  const ordered = [...events].reverse();
  return (
    <div className="feed">
      {ordered.map((e) => (
        <div className="feed-item" key={e.id}>
          <div className="feed-time">{e.time}</div>
          <div>
            <div className="feed-line">
              <span className={`pill ${e.mode.toLowerCase()}`}>{e.label}</span>
              {e.is_backfill && (
                <span className="pill gray">
                  <RotateCcw size={12} /> Backfilled
                </span>
              )}
              {e.exception_prompt && (
                <span className="pill amber">
                  <TriangleAlert size={12} /> Exception
                </span>
              )}
            </div>
            <div className="feed-user">
              {e.user_name} · scheduled {e.scheduled_mode} at click time
            </div>
            {e.exception_response && <div className="quote">{e.exception_response}</div>}
          </div>
        </div>
      ))}
    </div>
  );
}
