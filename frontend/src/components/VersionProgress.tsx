import type { ProjectInitView, Row } from "../types";
import { agentName, glyphs, stageFacts, statuses } from "../workspace";

export function VersionLights({ row }: { row: Row }) {
  const facts = stageFacts(row);
  const label = facts.map((fact) => `${fact.label}${statuses[fact.state]}`).join("，");
  return (
    <span className="lights" role="img" aria-label={`六节点进度：${label}`}>
      {facts.map((fact) => (
        <i className="light" key={fact.label} data-state={fact.state} title={`${fact.label}：${statuses[fact.state]}`}>
          {glyphs[fact.state]}
        </i>
      ))}
    </span>
  );
}

export function StageRail({ row, init }: { row: Row; init: ProjectInitView | null }) {
  const facts = stageFacts(row);
  const assignment = init?.versions?.[row.id];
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
