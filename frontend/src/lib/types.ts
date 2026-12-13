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
  reason: string | null; // why Demo AI mode is active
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

export interface EvaluationSummary {
  id: number;
  task_id: number;
  overall: number | null;
  overall_status: string;
  review_status: string;
  summary: string;
}

export interface EmployeeProfile extends EmployeeSummary {
  tasks: AssignedTask[];
  evaluations_visible: boolean;
  evaluations: EvaluationSummary[] | null;
}

export interface AgentStats {
  runs_total: number;
  runs_succeeded: number;
  runs_failed: number;
  runs_blocked: number;
  success_rate: number | null;
  open_tasks: number;
  last_run_at: string | null;
}

export interface AgentSummary {
  id: number;
  name: string;
  description: string;
  capabilities: string[];
  allowed_tools: string[];
  status: string;
  stats: AgentStats;
}

export interface Dashboard {
  demo_ai_mode: boolean;
  kpis: {
    employees: number;
    employees_available: number;
    agents_active: number;
    active_projects: number;
    open_tasks: number;
    pending_approvals: number;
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
  pending_approvals: {
    id: number;
    kind: string;
    ref_type: string;
    ref_id: number;
    title: string | null;
    project_id: number | null;
    created_at: string;
  }[];
}

// ---------------------------------------------------------------- projects
export interface ProjectSummary {
  id: number;
  title: string;
  status: string;
  pipeline_stage: string;
  created_at: string;
  deadline: string | null;
  task_count: number;
  open_task_count: number;
  unassigned_task_count: number;
}

export interface PlanProvenance {
  provider: string;
  mode: "demo" | "llm";
  method: string;
  label: string; // e.g. "Demo planner: keyword/template matching (not a language model)"
  matched_keywords: string[];
  attempts: number;
  fallback_reason: string | null;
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
  assignee_type: "human" | "agent" | null;
  assignee_id: number | null;
  assignee_name: string | null;
  rework_count: number;
  completed_at: string | null;
  artifacts: Artifact[]; // saved documents, newest first
  agent_runs: AgentRun[]; // newest first
  reviews: Review[]; // newest first
  evaluation: Evaluation | null; // only if the viewer may see it
  evaluation_hidden: boolean; // one exists, but it is private to managers and the assignee
  lesson_id: number | null; // the organizational lesson created from this accepted task
  lesson_archived: boolean;
}

/** One audit log entry (managers only). */
export interface AuditEntry {
  id: number;
  created_at: string;
  area: string;
  action: string;
  actor_type: "user" | "agent" | "system";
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

/** A lesson in organizational memory (from accepted work; shared with the whole organization). */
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

export interface EvaluationDimension {
  score: number | null; // 0..1, or null when there is no evidence
  status: "scored" | "insufficient_evidence";
  evidence: string[];
  weight: number;
}

/** A task-specific, evidence-based evaluation. A recommendation for a manager to review. */
export interface Evaluation {
  id: number;
  task_id: number;
  task_title: string;
  project_id: number | null;
  subject_type: "human" | "agent";
  subject_id: number;
  subject_name: string | null;
  dimensions: Record<string, EvaluationDimension>;
  context: { estimated_hours: number | null; priority: string | null };
  overall: number | null; // the system's score
  final_overall: number | null; // the manager's adjusted score if any, else `overall`
  overall_status: "scored" | "insufficient_evidence";
  summary: string;
  method_label: string;
  disclaimer: string;
  review_status: "pending_review" | "accepted" | "adjusted" | "dismissed";
  manager_note: string | null;
  reviewed_by_name: string | null;
  created_at: string;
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
  project_stage: string;
  status: string;
  priority: string;
  estimated_hours: number;
  due_date: string | null;
  assignee_type: "human" | "agent" | null;
  assignee_id: number | null;
  assignee_name: string | null;
  rework_count: number;
  completed_at: string | null;
}

/** A text document saved on a task. It is only ever displayed, never executed. */
export interface Artifact {
  id: number;
  kind: "spec" | "test_plan" | "doc" | "note";
  title: string;
  content: string;
  produced_by_type: "human" | "agent";
  produced_by_name: string | null;
  created_at: string;
}

export interface RunStep {
  seq: number;
  type: "tool" | "ai" | "human";
  tool: string;
  status: "ok" | "denied" | "approval_required" | "error" | "approved" | "rejected";
  detail: string;
  undone?: boolean; // the run failed and this step was rolled back
}

export interface SensitiveRequest {
  approval_id: number;
  tool: string;
  args: Record<string, unknown>;
  status: "pending" | "approved" | "rejected";
  reason: string | null;
  note: string | null;
  decided_by_name: string | null;
}

export interface AgentRun {
  id: number;
  task_id: number;
  agent_id: number;
  agent_name: string | null;
  status: "running" | "succeeded" | "blocked" | "failed";
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
  generated_by: string | null; // e.g. "Demo AI mode: fixed template (not a language model)"
  steps: RunStep[];
  sensitive_requests: SensitiveRequest[];
}

export interface ProjectDetail extends ProjectSummary {
  goal_text: string;
  tasks: ProjectTask[];
  plan: PlanProvenance | null;
  plan_summary: string | null;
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
  candidate_type: "human" | "agent";
  candidate_id: number;
  candidate_name: string;
  score: number;
  breakdown: ScoreBreakdown;
  explanation: string;
  status: "proposed" | "approved" | "rejected" | "overridden";
}

export interface TaskProposals {
  task_id: number;
  title: string;
  required_skills: string[];
  estimated_hours: number;
  priority: string;
  status: string;
  assignee_type: "human" | "agent" | null;
  assignee_id: number | null;
  eligible_count: number | null;
  excluded: Record<string, number>;
  needs_manual_assignment: boolean;
  proposals: Proposal[];
}

export interface ApprovalInfo {
  id: number;
  status: "pending" | "approved" | "rejected" | "superseded";
  requested_at: string | null;
  decided_at: string | null;
  decided_by_name: string | null;
  reason: string | null;
}

export interface ProjectProposals {
  project_id: number;
  pipeline_stage: string;
  method: string | null;
  weights: Record<string, number> | null;
  explanation_source: string;
  approval: ApprovalInfo | null;
  tasks: TaskProposals[];
}
