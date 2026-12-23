export type Role = 'user' | 'assistant';

export interface User {
  id: string;
  role?: string;
  must_change_password?: boolean;
}

export interface Course {
  id: number;
  code: string;
  name: string;
  term: string;
  visibility: string;
  joined?: boolean;
  can_join?: boolean;
}

export interface CustomCourse {
  id: number;
  name: string;
  code: string;
  term: string;
  description: string;
  content?: string;
  chunk_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface CourseLibrary {
  official: Course[];
  custom: CustomCourse[];
  timetable_suggestions: string[];
}

export interface Note {
  id: number;
  title: string;
  content: string;
  chunk_count?: number;
  created_at?: string;
  updated_at?: string;
}

export interface Workspace {
  id: number;
  name: string;
  include_timetable: boolean;
  courses: Course[];
  course_ids: number[];
  custom_courses: CustomCourse[];
  custom_course_ids: number[];
  notes: Note[];
  created_at: string;
  updated_at: string;
}

export interface Citation {
  id?: number;
  source_type: 'document' | 'note' | 'custom' | 'attachment';
  chunk_id: number | null;
  note_chunk_id: number | null;
  custom_chunk_id?: number | null;
  attachment_chunk_id?: number | null;
  document_id: number | null;
  course_id: number | null;
  course_name: string;
  document_title: string;
  snippet: string;
  score: number;
  rank: number;
}

export interface Attachment {
  id: number;
  conversation_id: number;
  filename: string;
  kind: string;
  mime: string;
  size: number;
  status: string;
  text_chars: number;
  chunk_count: number;
  error: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface MessageAttachmentRef {
  id?: number;
  filename: string;
  kind: string;
}

export interface ChatMessage {
  id: number | string;
  role: Role;
  content: string;
  mode?: string;
  meta?: Record<string, unknown>;
  attachments?: MessageAttachmentRef[];
  citations?: Citation[];
  created_at?: string;
  streaming?: boolean;
  followups?: string[];
}

export interface Conversation {
  id: number;
  workspace_id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Provider {
  id: number;
  name: string;
  kind: 'chat' | 'embedding' | 'rerank';
  provider_type: string;
  base_url: string;
  model: string;
  extra: Record<string, unknown>;
  is_default: boolean;
  has_api_key: boolean;
  api_key_hint: string;
  created_at: string;
  updated_at: string;
}

export interface TimetableEntry {
  id: number;
  course_name: string;
  weekday: number;
  start_period: number | null;
  end_period: number | null;
  start_time: string;
  end_time: string;
  location: string;
  teacher: string;
  weeks: string;
  note: string;
}

export type TimetableDraft = Omit<TimetableEntry, 'id'>;

export interface TimetableImportResult {
  entries: TimetableDraft[];
  count: number;
  source: string;
  used_model: boolean;
  warnings: string[];
  raw_text?: string;
}

export interface BellPeriod {
  period: number;
  start: string;
  end: string;
}

export interface BellConfig {
  name: string;
  day_start: string;
  class_minutes: number;
  break_minutes: number;
  lunch_after_period: number;
  lunch_minutes: number;
  periods_per_day: number;
  periods: BellPeriod[];
}

export interface BellSchedule extends BellConfig {
  id: number;
  created_at: string;
  updated_at: string;
}

export interface AcademicTerm {
  id: number;
  name: string;
  start_date: string;
  total_weeks: number;
  week_offset: number;
  created_at: string;
  updated_at: string;
}

export interface TimetableSettings {
  term: AcademicTerm | null;
  bell: BellSchedule | null;
  today: string;
  weekday: number;
  current_week: number | null;
  week_phase: 'unconfigured' | 'active' | 'before' | 'ended';
  defaults: {
    term: {
      name: string;
      start_date: string;
      total_weeks: number;
      week_offset: number;
      suggested_monday: string;
    };
    bell: BellConfig;
  };
}

export interface AgentStatus {
  ready: boolean;
  missing: string[];
  chat_configured: boolean;
  embedding_configured: boolean;
  rerank_configured: boolean;
  embedding_source?: 'user' | 'platform' | null;
  rerank_source?: 'user' | 'platform' | null;
}

export interface OnboardingState {
  completed: boolean;
  version: number;
  current_version: number;
}
