export type Mode = 'OBL' | 'ASC';
export type ActionKey = 'OBL-BEG' | 'OBL-END' | 'ASC-BEG' | 'ASC-END';
export type Hint = 'ready' | 'confirm' | 'blocked' | 'locked';

export interface Facility {
  facility_code: string;
  facility_name: string;
  timezone: string;
  can_signoff: boolean;
  is_default: boolean;
}

export interface User {
  email: string;
  name: string;
  role_label: string;
  facilities: Facility[];
  default_facility: string;
}

export interface Persona {
  email: string;
  name: string;
  role_label: string;
  facilities: string[];
  can_signoff: boolean;
}

export interface Me {
  email: string;
  real_email: string;
  configured: boolean;
  user: User | null;
  demo_mode: boolean;
  personas: Persona[];
}

export interface EventRow {
  id: string;
  action: ActionKey;
  label: string;
  mode: Mode;
  phase: 'BEG' | 'END';
  time: string;
  minute: number;
  recorded: string;
  user_name: string;
  user_email: string;
  scheduled_mode: Mode;
  is_backfill: boolean;
  exception_prompt: string | null;
  exception_response: string | null;
}

export interface Interval {
  mode: Mode;
  start: string;
  end: string | null;
  start_min: number;
  end_min: number;
  open: boolean;
  duration_min: number;
  exception: boolean;
  backfill: boolean;
}

export interface SignoffInfo {
  by: string;
  by_email: string;
  at: string;
  comment: string;
  published_schedule: string;
  exception_count: number;
}

export interface TrackerState {
  facility: { code: string; name: string; timezone: string };
  now: {
    date: string;
    dow: string;
    date_label: string;
    time: string;
    minute: number;
    iso_local: string;
    simulated: boolean;
  };
  schedule: { has_asc: boolean; label: string; start_min: number | null; stop_min: number | null };
  scheduled_mode: Mode;
  current: { mode: Mode | null; since: string | null; since_min: number | null; since_iso: string | null };
  previous_click: string;
  events: EventRow[];
  intervals: Interval[];
  signoff: SignoffInfo | null;
  can_signoff: boolean;
  signoff_blockers: string[];
  actions: Record<ActionKey, { hint: Hint; rule_id: number }>;
  exception_count: number;
}

export interface RuleRef {
  id: number;
  key: string;
}

export interface ActionResult {
  status: 'ok' | 'abort' | 'confirm';
  message: string;
  rule: RuleRef | null;
  reason?: string;
  allow_cancel?: boolean;
  requires_explanation?: boolean;
  explanation_prompt?: string | null;
  notify?: boolean;
  notified?: boolean;
  error?: string | null;
  state?: TrackerState;
}

export type DayState = 'signed' | 'missed' | 'pending' | 'open' | 'none';

export interface BoardFacility {
  code: string;
  name: string;
  timezone: string;
  local_time: string;
  scheduled_mode: Mode;
  schedule: string;
  status: 'SIGNED_OFF' | 'MODE_OPEN' | 'AWAITING_SIGNOFF' | 'NO_ACTIVITY';
  current_mode: Mode | null;
  since: string | null;
  event_count: number;
  exception_count: number;
  signed_by: string | null;
  signed_at: string | null;
  can_signoff: boolean;
  history: { date: string; state: DayState; exceptions: number; dow: string }[];
}

export interface Board {
  date_label: string;
  facilities: BoardFacility[];
}

export interface ExceptionRow {
  id: string;
  facility_code: string;
  facility_name: string;
  date: string;
  time: string;
  action: string;
  scheduled_mode: Mode;
  user_name: string;
  prompt: string | null;
  response: string | null;
}

export interface NotificationRow {
  id: string;
  when: string;
  subject: string;
  body: string;
  recipients: string[];
  status: string;
}

export interface RuleRow {
  id: number;
  action: ActionKey;
  scheduled: Mode;
  previous: string;
  message: string | null;
  popup: string | null;
  exception_prompt: string | null;
  email: boolean;
  writes: string[];
  kind: 'write' | 'confirm' | 'abort';
  requires_explanation: boolean;
  allow_cancel: boolean;
  is_backfill: boolean;
}

export interface Reference {
  days: string[];
  schedule: { code: string; name: string; days: ({ start: string; stop: string } | null)[] }[];
  rules: RuleRow[];
  contacts: { role: string; contact_name: string; contact_email: string; facility_code: string | null }[];
}
