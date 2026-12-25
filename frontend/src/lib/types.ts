// Response shapes of the FastAPI backend (see backend/app/modules/*).

// ------------------------------------------------------------ accounts & workspaces
export interface AccountInfo {
  id: number;
  email: string;
  name: string;
}

export interface WorkspaceSummary {
  id: number;
  name: string;
  slug: string | null;
  is_owner: boolean;
  member_id: number;
  plan: string;
}

/** GET /api/auth/me: the logged-in account and its workspaces. */
export interface SessionInfo {
  account: AccountInfo;
  workspaces: WorkspaceSummary[];
  active_workspace_id: number | null;
}

/** GET /api/me: the caller inside the active workspace. */
export interface Me {
  user: {
    id: number;
    name: string;
    email: string | null;
    employee_id: number | null;
    is_owner: boolean;
    permissions: string[];
  };
  organization: { id: number; name: string; slug: string | null; industry_package: string };
  plan: { key: string; name: string; features: Record<string, boolean> };
  demo_ai_mode: boolean;
  ai: AIStatus;
}

export interface WorkspaceInfo {
  id: number;
  name: string;
  slug: string | null;
  created_at: string;
  owner_name: string;
  member_count: number;
  you: { member_id: number; is_owner: boolean; permissions: string[] };
}

export interface PermissionInfo {
  name: string;
  description: string;
}

export interface RoleInfo {
  id: number;
  name: string;
  color: string;
  permissions: string[];
  position: number;
  is_default: boolean;
  member_count: number;
}

export interface MemberInfo {
  id: number;
  name: string;
  email: string | null;
  title: string | null;
  department: string | null;
  employee_id: number | null;
  is_owner: boolean;
  status: "active" | "removed";
  joined_at: string;
  roles: RoleInfo[];
}

export interface InviteInfo {
  id: number;
  hint: string;
  note: string;
  roles: string[];
  employee_id: number | null;
  employee_name: string | null;
  title: string | null;
  department_id: number | null;
  max_uses: number;
  uses: number;
  expires_at: string;
  created_at: string;
  created_by: string;
  state: "active" | "used" | "expired" | "revoked";
  code?: string; // only right after creating it
}

export interface PlanInfo {
  key: string;
  name: string;
  price_bdt_month: number;
  summary: string;
  limits: Record<string, number | null>;
  features: Record<string, boolean>;
}

export interface PlanStatus {
  plan: PlanInfo;
  subscribed_plan: string;
  period_end: string | null;
  expired: boolean;
  usage: { key: string; label: string; used: number; limit: number | null }[];
  catalog: PlanInfo[];
  limit_labels: Record<string, string>;
  feature_labels: Record<string, string>;
}

export interface AIStatus {
  configured_provider: string;
  active_provider: string;
  mode: "demo" | "llm";
  reason: string | null; // why the built-in rules are active
  model: string | null; // the language model in use, if any
}

export interface Department {
  id: number;
  name: string;
  headcount: number;
}

export interface Organization {
  id: number;
  slug: string | null;
  name: string;
  industry_package: string;
  departments: Department[];
  skills: string[]; // the workspace's skill names, A to Z
}

export interface SkillLevel {
  name: string;
  category: string;
  level: number;
}

export type AvailabilityLabel = "available" | "partial" | "unavailable";

export interface EmployeeSummary {
  id: number;
  name: string;
  title: string;
  department_id: number | null;
  department: string | null;
  availability: number;
  availability_label: AvailabilityLabel;
  weekly_capacity_hours: number;
  assigned_open_hours: number;
  workload_ratio: number;
  skills: SkillLevel[];
}

export interface AssignedTask {
  id: number;
  title: string;
  project_id: number;
  status: string;
  priority: string;
  estimated_hours: number;
}

export interface EmployeeProfile extends EmployeeSummary {
  tasks: AssignedTask[];
}

export interface Dashboard {
  demo_ai_mode: boolean;
  kpis: {
    employees: number;
    employees_available: number;
    active_projects: number;
    open_tasks: number;
    unassigned_tasks: number; // open tasks nobody has been given yet
    in_review: number; // finished work waiting for a reviewer
    avg_workload: number;
  };
  departments: { id: number; name: string; headcount: number; avg_workload: number }[];
  recent_activity: {
    id: number;
    created_at: string;
    actor_type: string;
    action: string;
    entity_type: string;
    entity_id: number | null;
    description: string;
    link: string | null;
  }[];
  /** Work waiting for review (only for members who review work). */
  review_queue: {
    task_id: number;
    title: string;
    project_id: number;
    project_title: string;
    assignee_name: string | null;
  }[];
}

// ---------------------------------------------------------------- projects
export interface ProjectSummary {
  id: number;
  title: string;
  status: "active" | "completed";
  created_at: string;
  deadline: string | null;
  task_count: number;
  open_task_count: number;
  unassigned_task_count: number;
}

export interface ProjectTask {
  id: number;
  title: string;
  description: string;
  required_skills: string[];
  estimated_hours: number;
  priority: string;
  status: string;
  due_date: string | null;
  assignee_id: number | null;
  assignee_name: string | null;
  rework_count: number;
  completed_at: string | null;
  artifacts: Artifact[]; // saved documents, newest first
  reviews: Review[]; // newest first
  lesson_id: number | null; // the organizational lesson created from this accepted task
  lesson_archived: boolean;
}

/** One audit log entry (managers only). */
export interface AuditEntry {
  id: number;
  created_at: string;
  area: string;
  action: string;
  actor_type: "user" | "system";
  actor_id: number | null;
  actor_name: string;
  entity_type: string;
  entity_id: number | null;
  entity_label: string | null;
  link: string | null;
  description: string;
  details: Record<string, unknown>;
}

export interface AuditPage {
  entries: AuditEntry[];
  total: number;
  limit: number;
  offset: number;
}

/** A lesson in organizational memory (from accepted work; shared with the whole workspace). */
export interface MemoryLesson {
  id: number;
  kind: string;
  title: string;
  content: string;
  takeaways: string[];
  task_id: number | null;
  task_title: string | null;
  project_id: number | null;
  project_title: string | null;
  skills: string[];
  archived: boolean;
  created_at: string;
  score: number;
  matched_terms: string[];
}

export interface MemorySearchResult {
  results: MemoryLesson[];
  total: number;
  query_terms: string[];
  message: string | null;
}

/** A manager's review. Rating and comment are null when the viewer may not see them. */
export interface Review {
  id: number;
  outcome: "accepted" | "rework";
  rating: number | null;
  comment: string | null;
  reviewer_name: string | null;
  created_at: string;
  details_visible: boolean;
}

/** One card on the task board. */
export interface TaskBoardItem {
  id: number;
  title: string;
  project_id: number;
  project_title: string;
  status: string;
  priority: string;
  estimated_hours: number;
  due_date: string | null;
  assignee_id: number | null;
  assignee_name: string | null;
  rework_count: number;
  completed_at: string | null;
}

/** A text document saved on a task. It is only ever displayed, never executed. */
export interface Artifact {
  id: number;
  kind: "note";
  title: string;
  content: string;
  produced_by_name: string | null;
  created_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  description: string;
  tasks: ProjectTask[];
}

export interface ScoreBreakdown {
  skill_match: number;
  capacity_after: number;
  availability: number;
  load_after: number | null;
  over_capacity: boolean;
  missing_skills: string[];
}

export interface Proposal {
  id: number;
  rank: number;
  candidate_id: number;
  candidate_name: string;
  score: number;
  breakdown: ScoreBreakdown;
  explanation: string;
  status: "proposed" | "approved" | "rejected" | "overridden";
  /** Accepted work they did with a skill this task needs (never how it was rated). */
  similar_work: { task_id: number; title: string; project_id: number; project_title: string; skills: string[] }[];
}

export interface TaskProposals {
  task_id: number;
  title: string;
  required_skills: string[];
  estimated_hours: number;
  priority: string;
  status: string;
  assignee_id: number | null;
  eligible_count: number | null;
  excluded: Record<string, number>;
  needs_manual_assignment: boolean;
  proposals: Proposal[];
  /** What reviewers wrote after similar work (empty once the task is done). */
  lessons: { id: number; task_title: string; takeaway: string }[];
}

export interface ProjectProposals {
  project_id: number;
  method: string | null;
  weights: Record<string, number> | null;
  explanation_source: string;
  tasks: TaskProposals[];
}

/** The answer to a task action (assign, start, submit, review). */
export interface TaskState {
  id: number;
  project_id: number;
  status: string;
  rework_count: number;
  completed_at: string | null;
  project_status: "active" | "completed";
}

// ---- PromiseDesk (the Inbox)
export interface PromiseClient {
  id: number;
  name: string;
  contact_email: string | null;
  notes: string;
  created_at: string;
}

/** One thing a client asked for, with the exact words it came from. Dates are YYYY-MM-DD. */
export interface Commitment {
  id: number;
  request_id: number;
  client_id: number;
  title: string;
  source_phrase: string;
  source_start: number;
  source_end: number;
  requested_date: string | null;
  feasible_date: string | null;
  agreed_date: string | null;
  needed_skills: string[];
  estimated_hours: number;
  status: "draft" | "confirmed" | "declined";
  conflict_reason: string | null;
  explanation: string;
  owner_employee_id: number | null;
  task_id: number | null;
  fallback_reason: string | null;
  created_at: string;
}

export interface ClientRequest {
  id: number;
  client_id: number;
  client_name: string;
  source: "manual" | "imap";
  author: string;
  subject: string;
  body: string;
  received_at: string;
  fallback_reason: string | null;
  /** The AI model that read the message; null when the built-in rules did. */
  ai_model: string | null;
  /** The project its confirmed promises are delivered in. */
  project_id: number | null;
  created_at: string;
  commitments: Commitment[];
  /** Follow-up messages from the client, newest first (ChangeRelay). */
  changes: ClientChange[];
}

// ---- ChangeRelay: what a client's follow-up message moves
export interface ClientChange {
  id: number;
  request_id: number;
  body: string;
  status: "proposed" | "applied" | "rejected";
  ai_model: string | null;
  fallback_reason: string | null;
  items: {
    commitment_id: number;
    title: string;
    quote: string | null;
    old_date: string;
    new_date: string | null;
    note: string;
    works: boolean | null;
    check: string;
    assignee: string | null;
  }[];
  unchanged: { commitment_id: number; title: string; agreed_date: string; finished: boolean }[];
  created_at: string;
  decided_at: string | null;
}

// ---- Decisions ("why this date?"), built from saved records
export interface DecisionEvent {
  kind: "asked" | "checked" | "agreed" | "declined" | "change_asked" | "changed" | "change_rejected"
    | "assigned" | "started" | "submitted" | "sent_back" | "accepted" | "lesson";
  at: string;
  text: string;
  quote: string | null;
  link: string | null;
}

export interface Decision {
  commitment_id: number;
  status: "confirmed" | "declined";
  question: string;
  answer: string[];
  client_name: string;
  task_id: number | null;
  project_id: number | null;
  decided_at: string;
  events: DecisionEvent[];
}

export interface DecisionList {
  results: Decision[];
  total: number;
  message: string | null;
}
