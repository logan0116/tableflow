import { useEffect, useState, type ReactNode } from "react";

import type { Field, ProjectInitView, Row } from "../types";
import type { WorkspaceData } from "../workspace-data";
import {
  agentName,
  conditionLabel,
  deliveryLabels,
  idsOf,
  outcomeLabels,
  releaseLabel,
  valueOf,
  workStatusLabels,
} from "../workspace";
import { caseProgress } from "../case-progress";
import { CaseProgressView } from "./CaseProgressView";
import { deploymentSummary, versionReleaseFacts, type DisplayContext } from "../release-history";
import { useFocusTrap } from "../hooks/useFocusTrap";
import { StageRail } from "./VersionProgress";
import { isIdentityModel } from "../responsibility";

function stamp(value?: string | null): string {
  if (!value) return "时间未记录";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("zh-CN", { hour12: false });
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="drawer-section">
      <div className="sec-head">
        <span className="sec-title">{title}</span>
        {action}
      </div>
      {children}
    </section>
  );
}

function Fact({ name, children }: { name: string; children?: ReactNode }) {
  return (
    <div className="fact">
      <dt>{name}</dt>
      <dd>{children ?? "未记录"}</dd>
    </div>
  );
}

function ScopeLink({
  field,
  ids,
  onOpen,
  children,
}: {
  field: Field | null;
  ids: string[];
  onOpen: (field: Field, rowIds: string[]) => void;
  children: ReactNode;
}) {
  if (!field || ids.length === 0) return <>{children}</>;
  return (
    <button
      type="button"
      className="scope-link"
      aria-label="查看关联条目"
      onClick={() => onOpen(field, ids)}
    >
      {children}
    </button>
  );
}

const eventLabels: Record<string, string> = {
  transfer: "验收移交",
  receipt: "回执",
  decision: "裁决",
  adjudication: "裁决",
  attempt: "验收尝试",
};

function Ids({ ids }: { ids: string[] }) {
  if (ids.length === 0) return <>无关联</>;
  return (
    <>
      {ids.map((id) => (
        <span className="id-chip" key={id}>
          {id}
        </span>
      ))}
    </>
  );
}

interface VersionProgressRates {
  dev_completion_rate: string;
  test_pass_rate: string;
  original_plan_completion_rate: string;
  effective_scope_completion_rate: string;
  test_started: boolean;
  test_status_label: string;
  valid_na_count: number;
  invalid_na_count: number;
  historical_na_count: number;
  dev_done_count: number;
  test_passed_count: number;
  total: number;
  effective_scope_total: number;
  bugs?: {
    total?: number;
    passed_count?: number;
    ratio?: string;
    percent?: number;
    valid_na_count?: number;
    invalid_na_count?: number;
    historical_na_count?: number;
  };
}

export function VersionModal({
  version,
  init,
  data,
  versionFields,
  identityModel,
  contract,
  identityAgents,
  onClose,
  onOpenRaw,
  onOpenRelationList,
}: {
  version: Row;
  init: ProjectInitView | null;
  data: WorkspaceData | null;
  versionFields: Field[];
  identityModel?: boolean | null;
  contract?: string | null;
  identityAgents?: Array<{ id: string; name: string; role?: string }> | null;
  onClose: () => void;
  onOpenRaw: () => void;
  onOpenRelationList: (field: Field, rowIds: string[]) => void;
}) {
  const dialogRef = useFocusTrap<HTMLDivElement>();
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // DEP-26：四类进度口径只从后端读接口获取，不在前端另算第二套口径或回看开发状态。
  const projectId = data?.project_id ?? "";
  const [progressRates, setProgressRates] = useState<VersionProgressRates | null>(null);
  useEffect(() => {
    if (!projectId) {
      setProgressRates(null);
      return;
    }
    let cancelled = false;
    fetch(
      `/api/projects/${encodeURIComponent(projectId)}/versions/${encodeURIComponent(version.id)}/progress`,
    )
      .then((response) => (response.ok ? response.json() : null))
      .then((payload) => {
        if (!cancelled && payload && typeof payload === "object" && payload.data) {
          setProgressRates(payload.data as VersionProgressRates);
        }
      })
      .catch(() => {
        if (!cancelled) setProgressRates(null);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, version.id]);

  const delivery = data?.deliveries.find((item) => item.version_id === version.id);
  const attempts = data?.attempts.filter((item) => item.version_id === version.id) ?? [];
  const blocks = data?.blocks.filter((item) => item.version_id === version.id) ?? [];
  const successors = data?.successors.filter(
    (item) => item.version_id === version.id || item.successor_version_id === version.id,
  ) ?? [];
  const work = data?.work.filter((item) => item.version_id === version.id) ?? [];
  const deployments = data?.deployments.filter((item) => item.version_id === version.id) ?? [];
  const runs = idsOf(version, "-v-runs");
  const specs = idsOf(version, "-v-indep");
  const deps = idsOf(version, "-v-dep");
  const known = idsOf(version, "-v-bug");
  const foundIds = idsOf(version, "-v-found");
  const specRatio = valueOf(version, "-v-spec-ratio");
  const depRatio = valueOf(version, "-v-change-ratio");
  const bugRatio = valueOf(version, "-v-bug-ratio");
  // BUG-v1.23.17-01：设计清单条数来自 `用例清单`，执行进度仍来自 run 派生字段。
  const caseInfo = caseProgress(version);
  const displayContext: DisplayContext = { identityModel, contract };
  const identity = isIdentityModel(identityModel, contract);
  const releaseFacts = versionReleaseFacts(version, data, displayContext);
  const deploySummary = deploymentSummary(data?.deployments ?? []);
  const releaseDate = valueOf(version, "-v-date");
  const closeReason = valueOf(version, "-v-close-reason");
  const closedAt = valueOf(version, "-v-closed-at");
  const found = Number(valueOf(version, "-v-found-count") ?? 0);
  const owner = valueOf(version, "-v-owner");
  const testVersion = valueOf(version, "-v-test-version");
  const fieldFor = (suffix: string) =>
    versionFields.find((field) => field.id.endsWith(suffix)) ?? null;

  return (
    <div className="modal-wrap">
      <div className="backdrop" onClick={onClose} role="presentation" />
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="modal version-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="version-detail-title"
      >
        <div className="modal-head">
          <div>
            <div className="modal-title">
              <h2 id="version-detail-title">{version.id}</h2>
              <span className={`chip${valueOf(version, "-v-status") === "released" ? " ok" : ""}`}>
                {releaseLabel(valueOf(version, "-v-status"))}
              </span>
              <span className={`chip${valueOf(version, "-v-cond") === true ? " ok" : ""}`}>
                发布条件 {conditionLabel(valueOf(version, "-v-cond"))}
              </span>
            </div>
            <p className="modal-sub">{String(valueOf(version, "-v-note") || "未填写变更说明")}</p>
          </div>
          <button type="button" className="drawer-close" onClick={onClose} aria-label="关闭">
            ×
          </button>
        </div>
        <div className="modal-body">
          <Section title="六节点进度">
            <StageRail
              row={version}
              init={init}
              identityModel={identityModel}
              contract={contract}
              identityAgents={identityAgents}
            />
          </Section>

          <Section
            title="版本事实"
            action={
              <button type="button" className="sec-link" onClick={onOpenRaw}>
                查看原始记录
              </button>
            }
          >
            <dl className="facts">
              <Fact name="负责人">{owner ? String(owner) : "未记录"}</Fact>
              <Fact name="发布状态">{releaseFacts.current.label}</Fact>
              <Fact name="历史正式发布">{releaseFacts.historical.label}</Fact>
              <Fact name="交付记录">{releaseFacts.delivery.label}</Fact>
              <Fact name="当前部署">{deploySummary.label}</Fact>
              <Fact name="发布条件">{conditionLabel(valueOf(version, "-v-cond"))}</Fact>
              <Fact name="测试版本号">{testVersion ? String(testVersion) : "未指定"}</Fact>
              {releaseDate ? <Fact name="发布时间">{stamp(String(releaseDate))}</Fact> : null}
              {closeReason ? <Fact name="关闭理由">{String(closeReason)}</Fact> : null}
              {closedAt ? <Fact name="关闭时间">{stamp(String(closedAt))}</Fact> : null}
            </dl>
            <p
              className="release-fact-note"
              role="group"
              aria-label={`${releaseFacts.accessibleLabel}；当前部署：${deploySummary.label}`}
            >
              当前发布状态：{releaseFacts.current.label}；历史正式发布：{releaseFacts.historical.label}（{releaseFacts.historical.detail}）；交付记录：{releaseFacts.delivery.label}（{releaseFacts.delivery.detail}）；当前部署：{deploySummary.label}。
            </p>
          </Section>

          <Section title="范围与验收">
            <div className="scope-block">
              <div className="scope-row">
                <dt>独立需求</dt>
                <dd>
                  <ScopeLink field={fieldFor("-v-indep")} ids={specs} onOpen={onOpenRelationList}>
                    <Ids ids={specs} /> {specRatio ? <span className="count-note">{String(specRatio)}</span> : null}
                  </ScopeLink>
                </dd>
              </div>
              <div className="scope-row">
                <dt>依赖需求</dt>
                <dd>
                  <ScopeLink field={fieldFor("-v-dep")} ids={deps} onOpen={onOpenRelationList}>
                    <Ids ids={deps} /> {depRatio ? <span className="count-note">{String(depRatio)}</span> : null}
                  </ScopeLink>
                </dd>
              </div>
              <div className="scope-row">
                <dt>已知缺陷</dt>
                <dd>
                  <ScopeLink field={fieldFor("-v-bug")} ids={known} onOpen={onOpenRelationList}>
                    <Ids ids={known} /> {bugRatio ? <span className="count-note">{String(bugRatio)}</span> : null}
                  </ScopeLink>
                </dd>
              </div>
              <div className="scope-row">
                <dt>本版发现</dt>
                <dd>
                  <ScopeLink field={fieldFor("-v-found")} ids={foundIds} onOpen={onOpenRelationList}>
                    <b>{found}</b> 项
                  </ScopeLink>
                </dd>
              </div>
              <div className="scope-row">
                <dt>测试用例</dt>
                <dd>
                  <ScopeLink field={fieldFor("-v-runs")} ids={runs} onOpen={onOpenRelationList}>
                    <CaseProgressView progress={caseInfo} />
                    {runs.length > 0 ? <span className="scope-open-hint">查看用例执行</span> : null}
                  </ScopeLink>
                </dd>
              </div>
            </div>
          </Section>

          <Section title="进度口径">
            {progressRates ? (
              <div className="facts progress-facts">
                <Fact name="开发完成率">
                  {progressRates.dev_completion_rate}
                  <span className="quiet">（原计划需求开发 done / 原计划总数）</span>
                </Fact>
                <Fact name="需求完成率">
                  {progressRates.dev_completion_rate}
                  <span className="quiet">（需求不再设测试状态，按开发 done 判定；测试结论只落在用例/缺陷）</span>
                </Fact>
                <Fact name="原计划完成率">
                  {progressRates.original_plan_completion_rate}
                  <span className="quiet">（原计划完整成员按需求开发 done 首次结论快照 / 原计划总数；不因重挂/顺延缩减，目标版本独立计算）</span>
                </Fact>
                <Fact name="缺陷测试通过率">
                  {progressRates.bugs
                    ? `${progressRates.bugs.passed_count ?? 0}/${progressRates.bugs.total ?? 0}（${progressRates.bugs.ratio ?? "0/0"}）`
                    : "0/0"}
                  <span className="quiet">（已知缺陷测试状态 passed / 缺陷总数，有效 na 单列）</span>
                </Fact>
                <Fact name="有效交付范围完成率">
                  {progressRates.effective_scope_completion_rate}
                  <span className="quiet">（按当前有效范围单独计算；需求按开发 done，缺陷按测试 passed）</span>
                </Fact>
                <Fact name="有效 na（缺陷）">
                  {progressRates.bugs?.valid_na_count ?? 0} 项（单列，不计入通过/完成）
                  {(progressRates.bugs?.historical_na_count ?? 0) > 0
                    ? `；历史映射 na ${progressRates.bugs?.historical_na_count ?? 0} 项（兼容标注，不计通过）`
                    : ""}
                  {(progressRates.bugs?.invalid_na_count ?? 0) > 0
                    ? `；无效 na ${progressRates.bugs?.invalid_na_count ?? 0} 项（不计通过/完成）`
                    : ""}
                </Fact>
                <Fact name="需求测试状态">
                  已停用（需求对象不再设测试通过/不通过；历史值只读保留，不参与⑥门禁/完成率）
                </Fact>
              </div>
            ) : (
              <p className="quiet">进度口径读取中或暂不可用；不在前端自行回退开发状态计算。</p>
            )}
          </Section>

          <Section title="封版来源">
            {!data ? (
              <p className="quiet">封版资料暂不可用，无法核实交付状态。</p>
            ) : delivery ? (
              <div className="subcard">
                <dl className="facts">
                  <Fact name="交付状态">{releaseFacts.delivery.label}</Fact>
                  <Fact name="历史正式发布">{releaseFacts.historical.label}</Fact>
                  <Fact name="交付编号">
                    {delivery.delivery_id} · {stamp(delivery.created_at)}
                  </Fact>
                  <Fact name="封版人">{delivery.created_by || "未记录"}</Fact>
                  <Fact name="交付线">{delivery.default_line || "未记录"}</Fact>
                  <Fact name="固定基线">{delivery.base_line || "未记录"}</Fact>
                  <Fact name="源码提交">{delivery.source_commit || "未记录"}</Fact>
                  <Fact name="实际修订">{delivery.actual_revision || "未记录"}</Fact>
                  <Fact name="增量">{delivery.differences || "未记录"}</Fact>
                  <Fact name="开发贡献">{delivery.contributors.length ? delivery.contributors.join("、") : "未记录"}</Fact>
                  <Fact name="封版时开发">{delivery.dev_agent || "未记录"}</Fact>
                  <Fact name={identity ? "封版时测试 Agent" : "封版时验收"}>{delivery.test_agent || "未记录"}</Fact>
                  <Fact name="成品摘要">
                    <span className="mono">{delivery.artifact_digest || "缺少摘要"}</span>
                  </Fact>
                  <Fact name="清单摘要">
                    <span className="mono">{delivery.manifest_digest || "缺少摘要"}</span>
                  </Fact>
                </dl>
              </div>
            ) : (
              <p className="quiet">
                交付记录：{releaseFacts.delivery.label}。本版没有封版凭证，无法核实基线、实际修订和成品摘要。
              </p>
            )}
          </Section>

          {delivery ? (
            <Section title="交付记录">
              <dl className="facts">
                <Fact name="交付记录状态">{releaseFacts.delivery.label}</Fact>
                <Fact name="交付编号">{delivery.delivery_id} · {stamp(delivery.created_at)}</Fact>
                <Fact name="历史正式发布">{releaseFacts.historical.label}</Fact>
              </dl>
              {delivery.events.length ? (
                <div className="records">
                  {delivery.events.map((event, index) => (
                    <div className="record" key={`${event.kind}-${index}`}>
                      <div className="record-head">
                        <span className="chip">{eventLabels[event.kind] ?? event.kind}</span>
                        <span>
                          {agentName(init, event.subject_id) || "未署名"}
                          {event.new_subject ? ` → ${agentName(init, event.new_subject) || "未署名"}` : ""}
                        </span>
                        <span className="quiet">{stamp(event.created_at)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="quiet">暂无其他交付事件记录。</p>
              )}
            </Section>
          ) : null}

          <Section title={identity ? "测试验收记录" : "验收记录"}>
            {!data ? (
              <p className="quiet">{identity ? "测试验收记录暂不可用，无法核实。" : "验收记录暂不可用，无法核实。"}</p>
            ) : (
              <>
                {delivery?.veto ? (
                  <div className="acceptance-summary acc-fail">
                    <b>本版已确认产品缺陷</b>
                    <p className="muted">
                      {delivery.veto.defect_id ?? "缺陷未公开"}：{delivery.veto.reason}
                    </p>
                  </div>
                ) : null}
                {attempts.length === 0 ? (
                  <p className="quiet">暂无已登记的验收尝试。</p>
                ) : (
                  <div className="records">
                    {attempts.map((attempt) => (
                      <div className="record" key={attempt.attempt_id}>
                        <div className="record-head">
                          <span className="mono">{attempt.case_id || attempt.attempt_id}</span>
                          <span className={`chip${attempt.outcome === "pass" ? " ok" : attempt.outcome === "fail" ? " bad" : " warn"}`}>
                            {outcomeLabels[attempt.outcome] ?? attempt.outcome}
                          </span>
                          <span className="quiet">
                            {agentName(init, attempt.subject_id)} · {attempt.entry} · {stamp(attempt.created_at)}
                          </span>
                        </div>
                        {attempt.steps.length ? <p>步骤：{attempt.steps.join(" → ")}</p> : null}
                        {attempt.expected ? <p>期望：{attempt.expected}</p> : null}
                        {attempt.actual ? <p>实际：{attempt.actual}</p> : null}
                        {attempt.environment ? <p>环境：{attempt.environment}</p> : null}
                        {attempt.evidence.length ? (
                          <p className="evidence">证据：{attempt.evidence.join("、")}</p>
                        ) : null}
                        {attempt.defect_id || attempt.fix_work_id ? (
                          <p className="quiet">
                            缺陷 {attempt.defect_id || "未关联"} · 修复工作 {attempt.fix_work_id || "未关联"}
                          </p>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
                {blocks.length > 0 ? (
                  <div className="subcard">
                    <h4>环境阻塞</h4>
                    {blocks.map((block) => (
                      <div className="record" key={block.block_id}>
                        <div className="record-head">
                          <span className={`chip${block.status === "open" ? " warn" : " ok"}`}>
                            {block.status === "open" ? "未恢复" : "已恢复"}
                          </span>
                          <span className="quiet">
                            {block.recovery_owner} · {stamp(block.created_at)}
                          </span>
                        </div>
                        <p>{block.reason}</p>
                        {block.resolution ? <p className="quiet">处置：{block.resolution}</p> : null}
                      </div>
                    ))}
                  </div>
                ) : null}
              </>
            )}
          </Section>

          {successors.length > 0 ? (
            <Section title="后继版本">
              {successors.map((item) => (
                <div className="record" key={`${item.version_id}-${item.successor_version_id}-${item.created_at}`}>
                  <div className="record-head">
                    <span className="chip warn">{deliveryLabels[item.status] ?? item.status}</span>
                    <span>
                      {item.version_id === version.id ? "后继" : "来源"} {item.version_id === version.id ? item.successor_version_id : item.version_id}
                    </span>
                  </div>
                  <p className="quiet">
                    缺陷 {item.defect_id || "未关联"} · 修复工作 {item.fix_work_id || "未关联"}
                    {item.fix_completed_by ? ` · 修复责任 ${agentName(init, item.fix_completed_by)}` : ""}
                    {item.scope_conflict ? ` · 范围冲突：${item.review_reason || "待核实"}` : ""}
                  </p>
                </div>
              ))}
            </Section>
          ) : null}

          {work.length > 0 ? (
            <Section title="工作与回执">
              {work.map((item) => (
                <div className="record" key={item.work_id}>
                  <div className="record-head">
                    <strong>{item.title}</strong>
                    <span className={`chip${item.status === "claimed" ? " ok" : item.status === "blocked" ? " bad" : " warn"}`}>
                      {workStatusLabels[item.status] ?? item.status}
                    </span>
                  </div>
                  <p className="quiet">
                    {item.required_role === "test" ? "验收" : "开发"} · {agentName(init, item.assignee) || "责任未核实"}
                  </p>
                  {item.waiting_reason ? <p>{item.waiting_reason}</p> : null}
                  {item.last_receipt ? (
                    <p className="quiet">
                      最近回执 · {agentName(init, item.last_receipt.subject_id) || "未署名"} · {stamp(item.last_receipt.created_at)}
                    </p>
                  ) : null}
                </div>
              ))}
            </Section>
          ) : null}

          <Section title="现场">
            {!data ? (
              <p className="quiet">现场回执不可核实。</p>
            ) : (
              <>
                <dl
                  className="facts deployment-facts"
                  role="group"
                  aria-label={`当前部署状态：${deploySummary.label}`}
                >
                  <Fact name="当前部署">{deploySummary.label}</Fact>
                  {deploySummary.facts.map((fact) => (
                    <Fact key={fact.target} name={`部署 · ${fact.target}`}>{fact.label}</Fact>
                  ))}
                </dl>
                {deployments.length === 0 ? (
                  <p className="quiet">
                    {deploySummary.state === "unverified"
                      ? "本版暂无现场回执，实际部署情况未核实。"
                      : "本版暂无直接部署回执；当前现场部署见上方摘要。"}
                  </p>
                ) : (
                  deployments.map((item) => (
                    <div className="record" key={item.receipt_id}>
                      <div className="record-head">
                        <strong>
                          {deliveryLabels[item.kind] ?? item.kind} · {item.target || "目标未记录"}
                        </strong>
                        <span className="quiet">
                          {agentName(init, item.subject_id)} · {stamp(item.created_at)}
                        </span>
                      </div>
                      <p className="quiet">回执 {item.receipt_id}</p>
                      {item.evidence.length ? <p className="evidence">证据：{item.evidence.join("、")}</p> : null}
                    </div>
                  ))
                )}
              </>
            )}
          </Section>
        </div>
        <div className="modal-foot">
          <span>只读视图</span>
          <span className="spacer" />
          <span>版本、证据与现场各取自有据可查的记录</span>
        </div>
      </div>
    </div>
  );
}
