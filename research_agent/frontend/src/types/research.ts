export type ProjectStatus = 'active' | 'archived' | 'deleted';
export type RunStatus = 'pending' | 'planning' | 'researching' | 'verifying' | 'synthesizing' | 'reporting' | 'awaiting_review' | 'completed' | 'failed' | 'cancelled';
export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed' | 'skipped';

export interface ResearchProject {
  id: string;
  owner_id: string;
  title: string;
  description: string | null;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
}

export interface ResearchRun {
  id: string;
  project_id: string;
  query: string;
  status: RunStatus;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface Source {
  id: string;
  run_id: string;
  url: string;
  title: string | null;
  domain: string | null;
  content?: string;
  raw_content?: string | null;
  source_type: string;
  reliability: string;
  relevance_score?: number | null;
  published_date?: string | null;
}

export interface Claim {
  id: string;
  run_id: string;
  text?: string;
  statement?: string;
  status: string;
  confidence_score?: number | null;
  confidence?: number;
}

export interface Report {
  id: string;
  run_id: string;
  title: string | null;
  executive_summary: string | null;
  status: string;
  citation_completeness: number | null;
  citation_correctness: number | null;
  approval_decision: string | null;
  reviewer_notes: string | null;
}

export interface AgentEvent {
  id: string;
  agent_name: string;
  event_type: string;
  node_name: string;
  created_at: string;
}
