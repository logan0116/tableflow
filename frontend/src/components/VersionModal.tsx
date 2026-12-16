import { useEffect, type ReactNode } from "react";

import type { Field, ProjectInitView, Row } from "../types";
import type { WorkspaceData } from "../workspace-data";
import {
  actionFor,
  agentName,
  conditionLabel,
  deliveryLabels,
  idsOf,
  outcomeLabels,
  nameAgents,
  releaseLabel,
  valueOf,
  workEventLabels,
  workStatusLabels,
} from "../workspace";
import { useFocusTrap } from "../hooks/useFocusTrap";
import { StageRail } from "./VersionProgress";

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

export function VersionModal({
  version,
  init,
  data,
  versionFields,
  onClose,
  onOpenRaw,
  onOpenRelationList,
}: {
  version: Row;
  init: ProjectInitView | null;
  data: WorkspaceData | null;
  versionFields: Field[];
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

  const hint = actionFor(init, data, version.id);
  const hintTitle = nameAgents(init, hint.title);
  const hintReason = nameAgents(init, hint.reason);
  const receiptWork = hint.workId ? data?.work.find((item) => item.work_id === hint.workId) : undefined;
  const receipt = receiptWork?.last_receipt;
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
  const caseDone = Number(valueOf(version, "-v-case-done-count") ?? 0);
  const caseTotal = Number(valueOf(version, "-v-case-total") ?? 0);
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
          <div className="drawer-section" style={{ paddingTop: 14 }}>
            <div className="next-panel">
              <div className="next-label">下一步</div>
              <div className="next-title">{hintTitle}</div>
              <div className="next-reason">{hintReason}</div>
              {receipt ? (
                <div className="next-receipt">
                  最近回执 · {agentName(init, receipt.subject_id) || "未署名"} {workEventLabels[receipt.kind] ?? receipt.kind} · {stamp(receipt.created_at)}
                </div>
              ) : null}
            </div>
          </div>

          <Section title="六节点进度">
            <StageRail row={version} init={init} />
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
              <Fact name="发布状态">{releaseLabel(valueOf(version, "-v-status"))}</Fact>
              <Fact name="发布条件">{conditionLabel(valueOf(version, "-v-cond"))}</Fact>
              <Fact name="测试版本号">{testVersion ? String(testVersion) : "未指定"}</Fact>
            </dl>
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
                    <b>
                      {caseDone} / {caseTotal}
                    </b>{" "}
                    已执行
                    {runs.length > 0 ? <span className="scope-open-hint">查看用例执行</span> : null}
                  </ScopeLink>
                </dd>
              </div>
            </div>
          </Section>

          <Section title="封版来源">
            {!data ? (
              <p className="quiet">封版资料暂不可用，无法核实交付状态。</p>
            ) : delivery ? (
              <div className="subcard">
                <dl className="facts">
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
                  <Fact name="封版时验收">{delivery.test_agent || "未记录"}</Fact>
                  <Fact name="成品摘要">
                    <span className="mono">{delivery.artifact_digest || "缺少摘要"}</span>
                  </Fact>
                  <Fact name="清单摘要">
                    <span className="mono">{delivery.manifest_digest || "缺少摘要"}</span>
                  </Fact>
                </dl>
              </div>
            ) : (
              <p className="quiet">本版没有封版凭证，无法核实基线、实际修订和成品摘要。</p>
            )}
          </Section>

          {delivery?.events.length ? (
            <Section title="交付记录">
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
            </Section>
          ) : null}

          <Section title="验收记录">
            {!data ? (
              <p className="quiet">验收记录暂不可用，无法核实。</p>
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
            ) : deployments.length === 0 ? (
              <p className="quiet">本版暂无现场回执，实际部署情况未核实。</p>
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
