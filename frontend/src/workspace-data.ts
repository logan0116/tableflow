// 077 人侧只读事实。时间为服务端 ISO 时间，数组按发生时间升序排列。
export interface WorkspaceWork {
  work_id: string;
  version_id: string | null;
  parent_id: string | null;
  title: string;
  kind: string;
  required_role: string;
  assignee: string | null;
  status: string;
  waiting_reason: string | null;
  created_at: string;
  updated_at: string;
  claimed_at: string | null;
  expires_at: string | null;
  last_receipt: { kind: string; subject_id: string | null; created_at: string } | null;
}

export interface WorkspaceDelivery {
  delivery_id: string;
  version_id: string;
  work_id: string;
  status: string;
  created_at: string;
  created_by: string;
  artifact_digest: string;
  manifest_digest: string;
  source_commit: string | null;
  default_line: string | null;
  base_line: string | null;
  actual_revision: string | null;
  differences: string | null;
  contributors: string[];
  dev_agent: string | null;
  test_agent: string | null;
  scope: { specs: string[]; deps: string[]; bugs: string[] };
  events: {
    kind: string;
    subject_id: string | null;
    new_subject: string | null;
    created_at: string;
  }[];
  veto: { defect_id: string | null; attempt_id: string | null; reason: string; created_at: string } | null;
}

export interface WorkspaceAttempt {
  attempt_id: string;
  delivery_id: string;
  version_id: string;
  case_id: string | null;
  kind: string;
  subject_id: string;
  entry: string;
  steps: string[];
  expected: string | null;
  actual: string | null;
  outcome: string;
  defect_id: string | null;
  fix_work_id: string | null;
  environment: string | null;
  evidence: string[];
  created_at: string;
}

export interface WorkspaceBlock {
  block_id: number;
  delivery_id: string;
  version_id: string;
  case_id: string | null;
  reason: string;
  recovery_owner: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
  resolution: string | null;
}

export interface WorkspaceSuccessor {
  version_id: string;
  source_delivery_id: string;
  successor_version_id: string;
  defect_id: string | null;
  fix_work_id: string | null;
  fix_completed_by: string | null;
  status: string;
  scope_conflict: boolean;
  review_reason: string | null;
  created_at: string;
  verified_at: string | null;
  verification_attempt_id: string | null;
  released_at: string | null;
}

export interface WorkspaceDeployment {
  receipt_id: string;
  delivery_id: string;
  version_id: string;
  kind: string;
  target: string | null;
  subject_id: string;
  evidence: string[];
  created_at: string;
}

export interface WorkspaceData {
  project_id: string;
  work: WorkspaceWork[];
  deliveries: WorkspaceDelivery[];
  attempts: WorkspaceAttempt[];
  blocks: WorkspaceBlock[];
  successors: WorkspaceSuccessor[];
  deployments: WorkspaceDeployment[];
}
