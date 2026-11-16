// Response shapes of the FastAPI backend (see backend/app/modules/*).

export type DemoUserKey = "manager" | "employee";

export interface Me {
  user: { id: number; name: string; role: "manager" | "employee"; employee_id: number | null };
  organization: { id: number; name: string; industry_package: string };
  demo_ai_mode: boolean;
  ai: AIStatus;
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
  }[];
  pending_approvals: { id: number; kind: string; ref_type: string; ref_id: number; created_at: string }[];
}
