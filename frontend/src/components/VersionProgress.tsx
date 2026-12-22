import type { ProjectInitView, Row } from "../types";
import { agentName, glyphs, stageFacts, statuses } from "../workspace";
import {
  IDENTITY_RESPONSIBILITY,
  isIdentityModel,
  identityStageGroups,
  roleDisplayLabel,
  stageOrdinal,
  stageOwner,
  stageOwnerFallback,
  stageDisplayName,
} from "../responsibility";

export function VersionLights({
  row,
  identityModel,
  contract,
}: {
  row: Row;
  identityModel?: boolean | null;
  contract?: string | null;
}) {
  const facts = stageFacts(row);
  const identity = isIdentityModel(identityModel, contract);
  const label = facts
    .map((fact, index) =>
      identity
        ? `${stageOrdinal(index)}${fact.label}（${stageDisplayName(stageOwner(index, true), true)}）${statuses[fact.state]}`
        : `${fact.label}${statuses[fact.state]}`,
    )
    .join("，");
  return (
    <span className="lights" role="img" aria-label={`六节点进度：${label}`}>
      {facts.map((fact, index) => (
        <i
          className="light"
          key={fact.label}
          data-state={fact.state}
          title={
            identity
              ? `${stageOrdinal(index)}${fact.label}（${stageDisplayName(stageOwner(index, true), true)}）：${statuses[fact.state]}`
              : `${fact.label}：${statuses[fact.state]}`
          }
        >
          {glyphs[fact.state]}
        </i>
      ))}
    </span>
  );
}

export function StageRail({
  row,
  init,
  identityModel,
  contract,
  identityAgents,
}: {
  row: Row;
  init: ProjectInitView | null;
  identityModel?: boolean | null;
  contract?: string | null;
  identityAgents?: Array<{ id: string; name: string; role?: string }> | null;
}) {
  const facts = stageFacts(row);
  const identity = isIdentityModel(identityModel, contract);
  const assignment = init?.versions?.[row.id];
  if (identity) {
    const resolveName = (agentId: string | null | undefined): string | null => {
      if (!agentId) return null;
      const known = identityAgents?.find((agent) => agent.id === agentId)?.name;
      if (known) return known;
      return agentName(init, agentId);
    };
    const dev = stageOwnerFallback(
      resolveName(assignment?.dev_agent ?? null),
      "dev",
      true,
    );
    const test = stageOwnerFallback(
      resolveName(assignment?.test_agent ?? null),
      "test",
      true,
    );
    const groups = identityStageGroups(facts);
    const step = (fact: (typeof facts)[number], index: number) => {
      const role = stageOwner(index, true);
      const ownerName = role === "dev" ? dev : test;
      const roleLabel = roleDisplayLabel(role, true);
      return (
        <li
          className="step"
          data-state={fact.state}
          data-owner={role}
          data-stage-index={index + 1}
          key={`${index}-${fact.label}`}
          aria-label={`${stageOrdinal(index)}${fact.label}，责任主体：${roleLabel} ${ownerName}，状态：${statuses[fact.state]}`}
        >
          <span className="step-dot" aria-hidden="true">
            {glyphs[fact.state]}
          </span>
          <span className="step-title">
            <span className="step-ordinal" aria-hidden="true">
              {stageOrdinal(index)}
            </span>
            <span className="step-label">{fact.label}</span>
          </span>
          <span className="step-owner">
            {roleLabel} · {ownerName}
          </span>
          <span className="step-state">{statuses[fact.state]}</span>
        </li>
      );
    };
    return (
      <div
        className="rail rail-identity"
        aria-label={`六节点进度：${IDENTITY_RESPONSIBILITY}`}
      >
        <p className="rail-responsibility">{IDENTITY_RESPONSIBILITY}</p>
        <p className="rail-order-note">
          阶段顺序：①版本需求设计 → ②测试设计 → ③开发 → ④开发验收 → ⑤测试 → ⑥测试验收
        </p>
        <div
          className="rail-group dev"
          role="group"
          aria-label={`开发 Agent ${dev} 负责①版本需求设计、③开发、④开发验收`}
        >
          <div className="rail-group-head">
            <b>开发 Agent</b>
            <span className="owner">{dev} · ①③④</span>
          </div>
          <ol className="rail-steps">
            {groups.dev.map(({ fact, index }) => step(fact, index))}
          </ol>
        </div>
        <div className="seal-mark" aria-hidden="true">
          <span>封版</span>
        </div>
        <div
          className="rail-group test"
          role="group"
          aria-label={`测试 Agent ${test} 负责②测试设计、⑤测试、⑥测试验收`}
        >
          <div className="rail-group-head">
            <b>测试 Agent</b>
            <span className="owner">{test} · ②⑤⑥</span>
          </div>
          <ol className="rail-steps">
            {groups.test.map(({ fact, index }) => step(fact, index))}
          </ol>
        </div>
      </div>
    );
  }
  const dev = agentName(init, assignment?.dev_agent ?? init?.defaults?.dev?.agent_id) ?? "A";
  const test = agentName(init, assignment?.test_agent ?? init?.defaults?.test?.agent_id) ?? "B";
  const step = (fact: (typeof facts)[number]) => (
    <li className="step" data-state={fact.state} key={fact.label}>
      <span className="step-dot" aria-hidden="true">
        {glyphs[fact.state]}
      </span>
      <span className="step-label">{fact.label}</span>
      <span className="step-state">{statuses[fact.state]}</span>
    </li>
  );
  return (
    <div className="rail" aria-label="六节点进度">
      <div className="rail-group dev">
        <div className="rail-group-head">
          <b>开发</b>
          <span className="owner">{dev} · 1–4 灯</span>
        </div>
        <ol className="rail-steps">{facts.slice(0, 4).map(step)}</ol>
      </div>
      <div className="seal-mark" aria-hidden="true">
        <span>封版</span>
      </div>
      <div className="rail-group test">
        <div className="rail-group-head">
          <b>验收</b>
          <span className="owner">{test} · 5–6 灯</span>
        </div>
        <ol className="rail-steps">{facts.slice(4).map(step)}</ol>
      </div>
    </div>
  );
}
