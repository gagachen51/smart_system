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

export interface AssignmentListItem {
  id: number;
  course_id: number;
  course_name: string;
  course_code?: string;
  teacher_name?: string;
  title: string;
  instructions?: string;
  status: string;
  question_count: number;
  total_points: number;
  submissions?: number;
  graded?: number;
  has_report?: boolean;
  average_score?: number | null;
  published_at?: string | null;
  created_at?: string;
  attempt?: {
    id: number;
    status: string;
    score: number | null;
    total: number;
    submitted_at?: string;
  } | null;
}

export interface AssignmentQuestion {
  id?: number;
  type: 'single' | 'short';
  stem: string;
  options?: string[];
  points: number;
}

export interface AssignmentResultItem {
  index: number;
  type: 'single' | 'short';
  score: number;
  points: number;
  correct?: boolean;
  selected?: number | null;
  answer_index?: number;
  text?: string;
  comment?: string;
  reference_answer?: string;
  explanation?: string;
  citation?: { document_title?: string; course_name?: string; snippet?: string } | null;
}

export interface AssignmentAttemptDetail {
  id: number;
  status: string;
  submitted_at?: string;
  graded_at?: string | null;
  score: number | null;
  total: number;
  objective_score?: number;
  objective_total?: number;
  agent_used?: boolean;
  agent_queries?: number;
  answers?: { selected?: number | null; text?: string }[];
  results: AssignmentResultItem[];
}

export interface AssignmentAgentQuery {
  id: number;
  question_index: number | null;
  question: string;
  answer: string;
  mode: string;
  created_at: string;
}

export interface AssignmentDetail {
  role: 'student' | 'teacher';
  assignment: {
    id: number;
    course_id: number;
    course_name: string;
    course_code?: string;
    teacher_name?: string;
    title: string;
    instructions: string;
    status: string;
    questions: AssignmentQuestion[];
    total_points: number;
    published_at?: string | null;
    created_at?: string;
    report_md?: string;
    submissions?: number;
  };
  my_attempt?: AssignmentAttemptDetail | null;
  agent_queries?: AssignmentAgentQuery[];
}

export interface AssignmentAskResult {
  log_id: number;
  answer: string;
  mode: string;
  citations: Citation[];
  question_index: number | null;
  created_at: string;
}

export interface NotificationItem {
  id: number;
  kind: string;
  title: string;
  body: string;
  link: Record<string, unknown>;
  read: boolean;
  created_at: string;
}

export interface CourseDocumentItem {
  id: number;
  course_id: number;
  title: string;
  doc_type: string;
  status: string;
  char_count: number;
  uploader_id?: string;
  reason?: string;
  created_at?: string;
  updated_at?: string;
  published_at?: string | null;
  file_name?: string;
  mime?: string;
  file_size?: number;
  has_file?: boolean;
  chunk_count?: number;
  content?: string;
  can_manage?: boolean;
}
