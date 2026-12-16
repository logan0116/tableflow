/* TableFlow 工作台重设计 · 方案预览共用组件与交互
   设计稿，不进入前端构建；数据见 mock-data.js。 */
(function () {
  const M = window.TF_MOCK;
  const TF = (window.TF = window.TF || {});

  const STAGE = [
    { key: "plan", label: "版本需求设计", group: "dev" },
    { key: "test-design", label: "测试设计", group: "dev" },
    { key: "dev", label: "开发", group: "dev" },
    { key: "dev-accept", label: "开发验收", group: "dev" },
    { key: "test", label: "测试", group: "test" },
    { key: "test-accept", label: "测试验收", group: "test" },
  ];
  const STATE = { done: "已完成", doing: "进行中", failed: "失败", todo: "未开始", unknown: "未核实" };
  const GLYPH = { done: "✓", doing: "•", failed: "×", todo: "○", unknown: "?" };
  const STATUS = { planned: "计划中", released: "已发布", dropped: "已终止" };
  const TAB_LABEL = {
    ver: "版本管理",
    specs: "独立规格需求",
    deps: "依赖变更需求",
    bugs: "缺陷",
    cases: "测试用例",
  };
  const TAB_COUNT = {
    ver: () => M.versions.length,
    specs: () => M.tables.specs.length,
    deps: () => M.tables.deps.length,
    bugs: () => M.tables.bugs.length,
    cases: () => M.tables.cases.length,
  };

  const svg = (inner, size = 16) =>
    `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
  const ICON = {
    chevronRight: svg('<path d="m9 6 6 6-6 6"/>', 15),
    chevronDown: svg('<path d="m6 9 6 6 6-6"/>', 14),
    close: svg('<path d="M6 6l12 12M18 6 6 18"/>', 16),
    arrow: svg('<path d="M5 12h14M13 6l6 6-6 6"/>', 15),
    lock: svg('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>', 17),
    device: svg('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>', 17),
    agent: svg('<rect x="4" y="7" width="16" height="12" rx="3"/><path d="M12 3v4M9 12h.01M15 12h.01M9 16h6"/>', 17),
    refresh: svg('<path d="M20 11a8 8 0 0 0-14.9-3M4 5v4h4M4 13a8 8 0 0 0 14.9 3M20 19v-4h-4"/>', 15),
  };

  const esc = (value) =>
    String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const V = (id) => M.versions.find((v) => v.id === id) || null;
  const latest = () => M.versions[0];
  const statusLabel = (v) => STATUS[v.status] || "未核实";
  const statusClass = (v) => (v.status === "released" ? "ok" : "");
  const statusChip = (v, mini) => `<span class="chip ${statusClass(v)}${mini ? " mini" : ""}">${statusLabel(v)}</span>`;

  function lights(v) {
    const list = STAGE.map((s) => {
      const st = v.stages[s.key] || "unknown";
      return `<i class="light" data-state="${st}" title="${s.label}：${STATE[st]}">${GLYPH[st]}</i>`;
    }).join("");
    const label = STAGE.map((s) => `${s.label}${STATE[v.stages[s.key] || "unknown"]}`).join("，");
    return `<span class="lights" role="img" aria-label="六节点进度：${label}">${list}</span>`;
  }

  function rail(v) {
    const step = (s) => {
      const st = v.stages[s.key] || "unknown";
      return `<li class="step" data-state="${st}"><span class="step-dot" aria-hidden="true">${GLYPH[st]}</span><span class="step-label">${s.label}</span><span class="step-state">${STATE[st]}</span></li>`;
    };
    const dev = STAGE.filter((s) => s.group === "dev").map(step).join("");
    const test = STAGE.filter((s) => s.group === "test").map(step).join("");
    return `<div class="rail">
      <div class="rail-group dev"><div class="rail-group-head"><b>开发</b><span class="owner">A · 1–4 灯</span></div><ol class="rail-steps">${dev}</ol></div>
      <div class="seal-mark" aria-hidden="true"><span>封版</span></div>
      <div class="rail-group test"><div class="rail-group-head"><b>验收</b><span class="owner">B · 5–6 灯</span></div><ol class="rail-steps">${test}</ol></div>
    </div>`;
  }

  function nextPanel(v, opts = {}) {
    const n = v.next;
    return `<div class="next-panel" data-tone="${n.tone}">
      <div class="next-label">下一步</div>
      <div class="next-title">${esc(n.title)}</div>
      <div class="next-reason">${esc(n.reason)}</div>
      ${n.receipt ? `<div class="next-receipt">最近回执 · ${esc(n.receipt)}</div>` : ""}
      ${opts.action ? `<div class="next-side"><button class="btn primary" data-open-version="${v.id}">${opts.actionLabel || "查看交付与验收"} ${ICON.arrow}</button></div>` : ""}
    </div>`;
  }

  function rowsFor(kind, scope) {
    if (kind === "ver") return scope ? [scope] : M.versions;
    const rows = M.tables[kind] || [];
    if (!scope) return rows;
    if (kind === "specs") return rows.filter((r) => scope.specs.ids.includes(r.id));
    if (kind === "deps") return rows.filter((r) => scope.deps.ids.includes(r.id));
    if (kind === "bugs") return rows.filter((r) => [...scope.known.ids, ...scope.found.ids].includes(r.id));
    if (kind === "cases") return rows.filter((r) => scope.cases.ids.includes(r.id));
    return rows;
  }

  function versionTable(rows) {
    if (!rows.length) return `<div class="empty-row">当前范围内没有版本。</div>`;
    const body = rows.map((v) => {
      const isLatest = v.id === latest().id;
      return `<tr tabindex="0" data-open-version="${v.id}" aria-label="查看 ${v.id} 版本详情">
        <td><span class="ver-cell"><span class="ver-id">${v.id}</span>${isLatest ? '<span class="chip mini">最新</span>' : ""}</span></td>
        <td>${lights(v)}</td>
        <td><span class="cell-stack"><span class="chip ${statusClass(v)}">${statusLabel(v)}</span><span class="${v.condition ? "cond-yes" : "quiet"}">发布条件 ${v.condition ? "是" : "否"}</span></span></td>
        <td><span class="cell-stack"><span>独立 <b>${v.specs.done}/${v.specs.total}</b></span><span>依赖 <b>${v.deps.done}/${v.deps.total}</b></span></span></td>
        <td><span class="cell-stack"><span>用例 <b>${v.cases.done}/${v.cases.total}</b></span><span class="${v.found.count ? "found-note" : "quiet"}">本版发现 <b>${v.found.count}</b></span></span></td>
        <td class="side-only-wide"><span class="mono">${esc(v.owner)}</span></td>
        <td class="side-only-wide"><div class="cell-note" title="${esc(v.note)}">${esc(v.note)}</div></td>
        <td>${ICON.chevronRight}</td>
      </tr>`;
    }).join("");
    return `<div class="table-scroll"><table class="grid-table">
      <thead><tr><th>版本</th><th>六节点进度</th><th>发布</th><th>范围</th><th>验收</th><th class="side-only-wide">负责人</th><th class="side-only-wide">变更说明</th><th></th></tr></thead>
      <tbody>${body}</tbody>
    </table></div>`;
  }

  function tableFor(kind, scope) {
    const rows = rowsFor(kind, scope);
    if (kind === "ver") return versionTable(rows);
    if (!rows.length) return `<div class="empty-row">当前范围内没有${TAB_LABEL[kind]}记录。</div>`;
    let head = "";
    let body = "";
    if (kind === "specs") {
      head = "<th>编号</th><th>条款</th><th>规格目录</th><th>验收状态</th><th>负责人</th>";
      body = rows.map((r) => `<tr>
        <td><span class="ver-id" style="font-size:12.5px">${esc(r.id)}</span></td>
        <td><div class="cell-clamp" title="${esc(r.clause)}">${esc(r.clause)}</div></td>
        <td><span class="mono">${esc(r.dir)}</span></td>
        <td><span class="chip ${r.acceptance === "accepted" ? "ok" : "warn"}">${r.acceptance === "accepted" ? "已验收" : r.acceptance === "pending" ? "待验收" : esc(r.acceptance || "未核实")}</span></td>
        <td><span class="mono">${esc(r.owner)}</span></td>
      </tr>`).join("");
    } else if (kind === "deps") {
      head = "<th>编号</th><th>条款</th><th>回归状态</th><th>负责人</th>";
      body = rows.map((r) => `<tr>
        <td><span class="ver-id" style="font-size:12.5px">${esc(r.id)}</span></td>
        <td><div class="cell-clamp" title="${esc(r.clause)}">${esc(r.clause)}</div></td>
        <td><span class="chip ${r.regress === "passed" ? "ok" : "warn"}">${r.regress === "passed" ? "回归通过" : r.regress === "todo" ? "待回归" : esc(r.regress || "未核实")}</span></td>
        <td><span class="mono">${esc(r.owner)}</span></td>
      </tr>`).join("");
    } else if (kind === "bugs") {
      head = "<th>编号</th><th>标题</th><th>状态</th><th>严重度</th><th>发现版本</th><th>解决版本</th>";
      body = rows.map((r) => `<tr>
        <td><span class="ver-id" style="font-size:12.5px">${esc(r.id)}</span></td>
        <td><div class="cell-clamp" title="${esc(r.title)}">${esc(r.title)}</div></td>
        <td><span class="chip ${r.status === "closed" ? "ok" : "warn"}">${r.status === "closed" ? "已关闭" : "待修复"}</span></td>
        <td>${r.severity === "blocker" ? "阻断" : r.severity === "major" ? "严重" : "一般"}</td>
        <td>${(r.found || []).map((x) => `<span class="id-chip">${esc(x)}</span>`).join(" ") || "—"}</td>
        <td>${(r.fixed || []).map((x) => `<span class="id-chip">${esc(x)}</span>`).join(" ") || "—"}</td>
      </tr>`).join("");
    } else if (kind === "cases") {
      head = "<th>用例号</th><th>用例名</th><th>来源规格</th><th>优先级</th><th>负责人</th>";
      body = rows.map((r) => `<tr>
        <td><span class="ver-id" style="font-size:12.5px">${esc(r.id)}</span></td>
        <td><div class="cell-clamp" title="${esc(r.name)}">${esc(r.name)}</div></td>
        <td>${(r.spec || []).map((x) => `<span class="id-chip">${esc(x)}</span>`).join(" ") || "—"}</td>
        <td>${esc(r.priority || "—")}</td>
        <td><span class="mono">${esc(r.owner || "—")}</span></td>
      </tr>`).join("");
    }
    return `<div class="table-scroll"><table class="grid-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function chipList(ids, suffix) {
    if (!ids.length) return "无关联";
    return ids.map((id) => `<span class="id-chip">${esc(id)}${suffix ? `<b>${suffix}</b>` : ""}</span>`).join(" ");
  }

  function sealSection(v) {
    if (!v.seal.sealed) {
      return `<div class="seal-empty">${ICON.lock}<div><strong>尚未封版</strong>${esc(v.seal.reason)}</div></div>`;
    }
    const s = v.seal;
    return `<div class="subcard"><dl class="facts">
      <div class="fact"><dt>交付编号</dt><dd>${esc(s.deliveryId)} · ${esc(s.sealedAt)}</dd></div>
      <div class="fact"><dt>封版人</dt><dd>${esc(v.owner)}</dd></div>
      <div class="fact"><dt>固定基线</dt><dd>${esc(s.baseline)}</dd></div>
      <div class="fact"><dt>实际修订</dt><dd>${esc(s.revision)}</dd></div>
      <div class="fact"><dt>开发贡献</dt><dd>${esc(s.contributors)}</dd></div>
      <div class="fact"><dt>成品摘要</dt><dd><span class="mono">${esc(s.digest)}</span></dd></div>
      <div class="fact"><dt>清单摘要</dt><dd><span class="mono">${esc(s.manifest)}</span></dd></div>
    </dl></div>`;
  }

  function acceptanceSection(v) {
    const a = v.acceptance;
    const cls = a.state === "pass" ? "acc-pass" : a.state === "fail" ? "acc-fail" : a.state === "found" ? "acc-found" : "";
    const records = (a.records || []).length
      ? `<div class="records">${a.records.map((r) => `<div class="record">
          <span class="mono">${esc(r.case)}</span>
          <span class="chip ${r.result === "pass" ? "ok" : r.result === "fail" ? "bad" : "warn"}">${r.result === "pass" ? "通过" : r.result === "fail" ? "失败" : "已记录"}</span>
          <span class="evidence">${esc(r.evidence)}</span>
        </div>`).join("")}</div>`
      : "";
    return `<div class="acceptance-summary ${cls}"><b>${esc(a.summary)}</b></div>
      <p style="margin-top:4px;font-size:12.5px;color:var(--ink-2)">${esc(a.detail)}</p>${records}`;
  }

  function site() {
    return `<dl class="facts">
      <div class="fact"><dt>目标环境</dt><dd>${esc(M.site.target)}</dd></div>
      <div class="fact"><dt>实际部署</dt><dd class="quiet">${esc(M.site.deployed)} · ${esc(M.site.deployedNote)}</dd></div>
      <div class="fact"><dt>看板最近发布</dt><dd>${esc(M.site.latestRelease)}</dd></div>
      <div class="fact"><dt>协调服务</dt><dd>${esc(M.site.coordinator)}</dd></div>
    </dl>`;
  }

  function drawer(v) {
    const specScope = `<div class="scope-block">
      <div class="scope-row"><dt>独立需求</dt><dd>${v.specs.ids.length ? `<b>${v.specs.done} / ${v.specs.total}</b> 已完成<div class="id-list">${chipList(v.specs.ids)}</div>` : "无关联"}</dd></div>
      <div class="scope-row"><dt>依赖需求</dt><dd>${v.deps.ids.length ? `<b>${v.deps.done} / ${v.deps.total}</b> 已完成<div class="id-list">${chipList(v.deps.ids)}</div>` : "无关联"}</dd></div>
      <div class="scope-row"><dt>已知缺陷</dt><dd>${v.known.ids.length ? `<b>${v.known.fixed} / ${v.known.total}</b> 已关闭<div class="id-list">${chipList(v.known.ids)}</div>` : "无关联"}</dd></div>
      <div class="scope-row"><dt>本版发现</dt><dd>${v.found.count ? `<b>${v.found.count}</b> 项<div class="id-list">${chipList(v.found.ids)}</div>` : "无"}</dd></div>
      <div class="scope-row"><dt>测试用例</dt><dd><b>${v.cases.done} / ${v.cases.total}</b> 已执行</dd></div>
    </div>`;
    return `<div class="tf-overlay">
      <div class="backdrop" data-close></div>
      <aside class="drawer" role="dialog" aria-modal="true" aria-label="${v.id} 版本详情">
        <div class="drawer-head">
          <div class="drawer-top"><span class="drawer-eyebrow">版本详情</span><button class="drawer-close" data-close aria-label="关闭">${ICON.close}</button></div>
          <div class="drawer-title-row"><h2>${v.id}</h2>${statusChip(v)}<span class="chip ${v.condition ? "ok" : ""}">发布条件 ${v.condition ? "是" : "否"}</span></div>
          <p class="drawer-note">${esc(v.note)}</p>
        </div>
        <div class="drawer-body">
          <div class="drawer-section" style="padding-top:14px">${nextPanel(v)}</div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">六节点进度</span></div>${rail(v)}</div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">版本事实</span></div><dl class="facts">
            <div class="fact"><dt>负责人</dt><dd><span class="mono">${esc(v.owner)}</span></dd></div>
            <div class="fact"><dt>发布状态</dt><dd>${statusLabel(v)}</dd></div>
            <div class="fact"><dt>发布条件</dt><dd>${v.condition ? "是" : "否"}</dd></div>
            <div class="fact"><dt>测试版本号</dt><dd>${esc(v.testVersion || "未指定")}</dd></div>
          </dl></div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">范围与验收</span></div>${specScope}</div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">封版来源</span></div>${sealSection(v)}</div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">验收记录</span><button class="sec-link" data-open-records="${v.id}">查看原始记录</button></div>${acceptanceSection(v)}</div>
          <div class="drawer-section"><div class="sec-head"><span class="sec-title">现场</span></div>${site()}</div>
        </div>
        <div class="drawer-foot"><span>只读视图</span><span class="spacer"></span><span>版本、证据与现场各取自有据可查的记录</span></div>
      </aside>
    </div>`;
  }

  /* ---------- 初始化弹层 ---------- */
  let initState = { tab: "project", verId: latest().id };
  const WIRES = `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
    <path class="dash" d="M0 50 C 42 50 56 24 100 24"/>
    <path d="M0 50 C 42 50 56 76 100 76"/>
  </svg>`;

  function agentNode(roleName, roleText, agentId, detail) {
    return `<div class="node">
      <span class="node-ic">${ICON.agent}</span>
      <div class="node-text"><strong>${roleName} · ${roleText}</strong><small>${detail}</small><small class="node-state-line">已联测 · ${agentId}</small></div>
    </div>`;
  }

  function projectInit() {
    const i = M.init;
    return `<div class="init-banner"><span class="ok-mark">✓</span><b>已初始化</b><span class="quiet">配置修订 ${i.configRevision} · 受管试点${i.managedPilot ? "已启用" : "未启用"} · 最近更新 12-15 10:04</span></div>
      <div class="init-grid">
        <div class="topo-card">
          <div class="topo-head"><h3>设备 ↔ Agent</h3><p>1 台设备 · 2 个 Agent · 2 个有效入口</p></div>
          <div class="topo-canvas"><div class="topo">
            <div class="node"><span class="node-ic">${ICON.device}</span><div class="node-text"><strong>${i.device.name}</strong><small>${i.device.platform} · ${i.device.entry}</small></div></div>
            <div class="wire">${WIRES}</div>
            <div class="stack">
              ${agentNode("A", "开发", "agent-a-dev", "dsh 终端")}
              ${agentNode("B", "验收", "agent-b-test", "dsh 终端")}
            </div>
          </div></div>
        </div>
        <div class="init-side">
          <section><div class="sec-title">默认分工</div>
            <dl>
              <div class="kv"><dt>开发</dt><dd>A · agent-a-dev</dd></div>
              <div class="kv"><dt>验收</dt><dd>B · agent-b-test</dd></div>
              <div class="kv"><dt>配置检查</dt><dd>无缺项</dd></div>
            </dl>
          </section>
          <section><div class="sec-title">隔离披露</div>
            <div class="iso-list">${i.isolation.map((x) => `<div class="iso-row"><span class="iso-item">${x.item}</span><span class="iso-state ${x.state === "已核验" ? "" : "shared"}">${x.state}</span><span class="iso-note">${x.note}</span></div>`).join("")}</div>
          </section>
          <section><div class="sec-title">最近演练</div>
            <div class="drill-row"><span class="ok-mark">✓</span><span>${i.drill.text}</span></div>
          </section>
          <p class="init-hint">配置由获授权 Agent 通过 tf-init 提交，本页只读。拓扑是可用关系，不代表进程在线或已经接手。</p>
        </div>
      </div>`;
  }

  function versionInit(verId, selectAttr) {
    const i = M.init;
    const ids = Object.keys(i.versions);
    let current = verId || initState.verId;
    if (!ids.includes(current)) current = ids[ids.length - 1];
    const v = V(current);
    const info = i.versions[current];
    const attr = selectAttr || "data-init-version";
    const options = ids.map((id) => `<option value="${id}" ${id === current ? "selected" : ""}>${id}</option>`).join("");
    return `<div class="ver-toolbar"><span class="toolbar-label">版本</span><div class="select-wrap"><select ${attr} aria-label="选择版本">${options}</select>${ICON.chevronDown}</div><span class="quiet">分工生效后才能开工 · 第一灯前完成</span></div>
      <div class="init-grid">
        <div class="topo-card">
          <div class="topo-head"><h3>版本 ↔ Agent</h3><p>${esc(info.source)} · 无冲突</p></div>
          <div class="topo-canvas"><div class="topo">
            <div class="node version-node"><span class="ver-id">${current}</span><small>${v.seal.sealed ? "已封版 · 只读" : "六节点进度见版本详情"}</small></div>
            <div class="wire">${WIRES}</div>
            <div class="stack">
              <div class="node"><span class="node-ic">${ICON.agent}</span><div class="node-text"><strong>A · 开发</strong><small>负责 1–4 灯 · dsh 终端</small></div></div>
              <div class="node"><span class="node-ic">${ICON.agent}</span><div class="node-text"><strong>B · 验收</strong><small>负责 5–6 灯 · dsh 终端</small></div></div>
            </div>
          </div></div>
        </div>
        <div class="init-side">
          <section><div class="sec-title">本版分工</div>
            <dl>
              <div class="kv"><dt>来源</dt><dd>${esc(info.source)}</dd></div>
              <div class="kv"><dt>状态</dt><dd>${esc(info.status)} · 修订 ${info.revision}</dd></div>
              <div class="kv"><dt>冲突</dt><dd>${info.problems.length ? esc(info.problems.join("；")) : "无"}</dd></div>
              <div class="kv"><dt>本版范围</dt><dd>${v.specs.ids.concat(v.deps.ids).map(esc).join("、") || "仅缺陷修复"}</dd></div>
            </dl>
          </section>
          <section><div class="sec-title">封版后的变化</div>
            <p class="init-hint">${v.seal.sealed ? "本版已封版，原交付、分工与验收责任只读。后续变化只追加验收移交事件，不改原版。" : "尚未封版。封版时冻结当时的分工、贡献者与唯一主验收；之后不再改原版。"}</p>
          </section>
          <p class="init-hint">版本分工由获授权 Agent 提交。已有既存记录时只追加，不覆盖历史。</p>
        </div>
      </div>`;
  }

  function initModal() {
    const tab = initState.tab;
    return `<div class="tf-overlay">
      <div class="modal-wrap">
      <div class="backdrop" data-close></div>
      <div class="modal" role="dialog" aria-modal="true" aria-label="项目初始化">
        <div class="modal-head">
          <div><div class="modal-title"><h2>项目初始化</h2><span class="proj-tag">${esc(M.meta.project)}</span></div><p class="modal-sub">只读视图 · 由获授权 Agent 维护</p></div>
          <button class="drawer-close" data-close aria-label="关闭">${ICON.close}</button>
        </div>
        <div class="modal-tabs" role="tablist">
          <button role="tab" aria-selected="${tab === "project"}" data-init-tab="project">项目初始化</button>
          <button role="tab" aria-selected="${tab === "version"}" data-init-tab="version">版本初始化</button>
        </div>
        <div class="modal-body">${tab === "project" ? projectInit() : versionInit()}</div>
        <div class="modal-foot"><span>配置与分工的变更只经原受控渠道提交</span><span class="spacer"></span><button class="btn" data-close>关闭</button></div>
      </div>
      </div>
    </div>`;
  }

  /* ---------- 遮罩层管理 ---------- */
  let overlay = null;
  function ensureRoot() {
    let el = document.getElementById("tf-overlay-root");
    if (!el) {
      el = document.createElement("div");
      el.id = "tf-overlay-root";
      document.body.appendChild(el);
    }
    return el;
  }
  function renderOverlay() {
    const root = ensureRoot();
    if (!overlay) {
      root.innerHTML = "";
      document.body.style.overflow = "";
      return;
    }
    document.body.style.overflow = "hidden";
    root.innerHTML = overlay.type === "drawer" ? drawer(V(overlay.id)) : initModal();
    const closeBtn = root.querySelector(".drawer-close");
    if (closeBtn) closeBtn.focus({ preventScroll: true });
  }
  function openDrawer(id) {
    if (!V(id)) return;
    overlay = { type: "drawer", id };
    renderOverlay();
  }
  function openInit(tab) {
    overlay = { type: "init", tab: tab || initState.tab || "project" };
    if (overlay.tab) initState.tab = overlay.tab;
    renderOverlay();
  }
  function closeOverlay() {
    overlay = null;
    renderOverlay();
  }

  document.addEventListener("click", (e) => {
    const t = e.target;
    if (!(t instanceof Element)) return;
    const openV = t.closest("[data-open-version]");
    if (openV) {
      e.preventDefault();
      openDrawer(openV.getAttribute("data-open-version"));
      return;
    }
    const openInitBtn = t.closest("[data-open-init]");
    if (openInitBtn) {
      e.preventDefault();
      openInit("project");
      return;
    }
    const records = t.closest("[data-open-records]");
    if (records) {
      e.preventDefault();
      const id = records.getAttribute("data-open-records");
      closeOverlay();
      if (typeof TF.onOpenRecords === "function") TF.onOpenRecords(id);
      else toast("演示稿：跳转到业务数据原表");
      return;
    }
    const tab = t.closest("[data-init-tab]");
    if (tab) {
      initState.tab = tab.getAttribute("data-init-tab");
      overlay = { type: "init" };
      renderOverlay();
      return;
    }
    if (t.closest("[data-close]")) {
      e.preventDefault();
      closeOverlay();
    }
  });

  document.addEventListener("change", (e) => {
    const t = e.target;
    if (t instanceof HTMLSelectElement && t.hasAttribute("data-init-version")) {
      initState.verId = t.value;
      overlay = { type: "init" };
      renderOverlay();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && overlay) {
      closeOverlay();
      return;
    }
    if ((e.key === "Enter" || e.key === " ") && document.activeElement instanceof HTMLElement && document.activeElement.matches("tr[data-open-version]")) {
      e.preventDefault();
      openDrawer(document.activeElement.getAttribute("data-open-version"));
    }
  });

  let toastTimer = null;
  function toast(message) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = message;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.remove(), 2400);
  }

  Object.assign(TF, {
    M,
    STAGE,
    STATE,
    GLOW: GLYPH,
    ICON,
    esc,
    V,
    latest,
    statusLabel,
    statusChip,
    lights,
    rail,
    nextPanel,
    projectInit,
    versionInit,
    TAB_LABEL,
    TAB_COUNT,
    rowsFor,
    tableFor,
    versionTable,
    chipList,
    site,
    drawer,
    openDrawer,
    openInit,
    closeOverlay,
    toast,
  });
})();
