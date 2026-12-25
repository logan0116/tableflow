import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  fetchHealth,
  fetchOverview,
  fetchProjectIdentity,
  fetchProjectInit,
  fetchProjects,
  fetchTable,
  fetchTables,
  fetchWorkspace,
} from "./api";
import { DataTable } from "./components/DataTable";
import { EmptyState } from "./components/EmptyState";
import { RelationListModal } from "./components/RelationListModal";
import { RelationModal } from "./components/RelationModal";
import { TopologyPage } from "./components/TopologyPage";
import { VersionManagement } from "./components/VersionManagement";
import { VersionModal } from "./components/VersionModal";
import { useRead } from "./hooks/useRead";
import { boardTables } from "./table-kind";
import type { Field, Project, TableSummary } from "./types";
import { compareVersion, latestVersionId } from "./ui-prefs";
import {
  isTablePage,
  pageOrder,
  relationTargetTableId,
  pageSuffix,
  pages,
  parseRoute,
  routeQuery,
  visibleRows,
  type Page,
  type Route,
  type TablePage,
} from "./workspace";

interface ListTarget {
  tableId: string;
  rowIds: string[];
  field: Field;
}

function navigationUrl(next: Route): string {
  return `${location.pathname}${routeQuery(next)}`;
}

export default function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(location.search));
  const headingRef = useRef<HTMLHeadingElement>(null);
  const previousPageRef = useRef<Page>(route.page);
  const [tick, setTick] = useState(0);
  const [identityRetry, setIdentityRetry] = useState(0);
  const [initRetry, setInitRetry] = useState(0);
  const [detailVersionId, setDetailVersionId] = useState<string | null>(null);
  const [relationList, setRelationList] = useState<ListTarget | null>(null);

  function applyRoute(next: Route, replace = false) {
    setRoute(next);
    const url = navigationUrl(next);
    if (replace) history.replaceState(null, "", url);
    else history.pushState(null, "", url);
  }
  function go(patch: Partial<Route>) {
    applyRoute({ ...route, ...patch });
  }
  function changeFilter(next: string) {
    if (next === "all") {
      go({ filter: "all" });
    } else if (next === "latest") {
      go({ filter: "latest", version: latest ?? "" });
    } else {
      go({ filter: next, version: next });
    }
  }
  function switchProject(id: string) {
    if (!id || id === projectId) return;
    go({ project: id, version: "", filter: "all", table: "", row: "" });
  }

  useEffect(() => {
    const onPop = () => setRoute(parseRoute(location.search));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const projects = useRead(`projects:${tick}`, fetchProjects);
  const projectList = projects.data ?? [];
  const project: Project | undefined = projectList.find((item) => item.id === route.project);
  const projectId = project?.id ?? "";

  useEffect(() => {
    if (!projects.data || projects.data.length === 0) return;
    if (!route.project) {
      applyRoute({ ...route, project: projects.data[0].id }, true);
    }
  }, [projects.data, route.project]);

  useEffect(() => {
    setDetailVersionId(null);
    setRelationList(null);
  }, [projectId]);

  useEffect(() => {
    setDetailVersionId(null);
    setRelationList(null);
  }, [route.page]);

  useEffect(() => {
    if (previousPageRef.current === route.page) return;
    previousPageRef.current = route.page;
    // 弹层仍在前台时继续由焦点陷阱管理；其余页签切换后把焦点落到新页标题。
    if (document.querySelector('[aria-modal="true"]')) return;
    headingRef.current?.focus({ preventScroll: true });
  }, [route.page]);

  const tables = useRead(projectId ? `tables:${projectId}:${tick}` : null, () => fetchTables(projectId));
  const allTables = tables.data ?? [];
  const board = useMemo(() => (tables.data ? boardTables(tables.data) : []), [tables.data]);
  const bySuffix = (suffix: string, source: TableSummary[] = allTables): TableSummary | undefined =>
    source.find((table) => table.id.endsWith(suffix));
  const versionTableSummary = bySuffix("-ver");
  const runTableSummary = bySuffix("-run");
  const pageTableSummary = isTablePage(route.page)
    ? bySuffix(pageSuffix[route.page], board)
    : undefined;

  const versionTableId = versionTableSummary?.id ?? null;
  const runTableId = runTableSummary?.id ?? null;
  const pageTableId = pageTableSummary?.id ?? null;

  const versionTable = useRead(
    versionTableId ? `versions:${versionTableId}:${tick}` : null,
    () => fetchTable(versionTableId as string),
  );
  const runTable = useRead(
    runTableId ? `runs:${runTableId}:${tick}` : null,
    () => fetchTable(runTableId as string),
  );
  const pageTable = useRead(
    pageTableId ? `table:${pageTableId}:${tick}` : null,
    () => fetchTable(pageTableId as string),
  );
  const init = useRead(
    projectId ? `init:${projectId}:${tick}:${initRetry}` : null,
    () => fetchProjectInit(projectId),
  );
  const identity = useRead(
    projectId ? `identity:${projectId}:${tick}:${identityRetry}` : null,
    () => fetchProjectIdentity(projectId),
  );
  const workspace = useRead(
    projectId ? `workspace:${projectId}:${tick}` : null,
    () => fetchWorkspace(projectId),
  );
  const overview = useRead(
    projectId ? `overview:${projectId}:${tick}` : null,
    () => fetchOverview(projectId),
  );
  const health = useRead(`health:${tick}`, fetchHealth);

  const versions = useMemo(
    () => [...(versionTable.data?.rows ?? [])].sort((a, b) => compareVersion(b.id, a.id)),
    [versionTable.data],
  );
  const latest = latestVersionId(versions.map((row) => row.id));
  const knownVersionIds = new Set(versions.map((row) => row.id));
  const rawFilterValid =
    route.filter === "all" ||
    route.filter === "latest" ||
    (route.filter === "latest" && latest === null) ||
    knownVersionIds.has(route.filter);
  const filter = rawFilterValid ? route.filter : "all";
  const rangeNotice =
    rawFilterValid ? null : `请求的版本筛选 ${route.filter} 不属于当前项目，已按全部版本显示。`;
  const versionNotice =
    route.version && versionTable.data && !knownVersionIds.has(route.version)
      ? `请求的版本 ${route.version} 不属于当前项目，已显示最近版本。`
      : null;
  const filterVersionId =
    filter === "all" ? "" : filter === "latest" ? latest ?? "" : filter;
  const wantedVersionId = filterVersionId || route.version || latest || "";
  const currentVersion =
    versions.find((row) => row.id === wantedVersionId) ?? versions.find((row) => row.id === latest) ?? null;
  const tableVersion =
    filter === "all"
      ? null
      : versions.find((row) => row.id === (filter === "latest" ? latest ?? "" : filter)) ?? null;

  const page = route.page;
  const tablePage = isTablePage(page) ? (page as TablePage) : null;
  const targetTable = route.table ? allTables.find((table) => table.id === route.table) : undefined;
  const targetNotice =
    route.table && tables.data && !targetTable
      ? "目标记录所属的表不属于当前项目，已忽略该链接。"
      : null;
  const relationOpen = Boolean(route.row && targetTable);

  const pageRows = useMemo(() => {
    if (!pageTable.data) return [];
    return visibleRows(pageTable.data, tableVersion, runTable.data);
  }, [pageTable.data, tableVersion, runTable.data]);

  const alerts: string[] = [];
  if (targetNotice) alerts.push(targetNotice);
  if (rangeNotice) alerts.push(rangeNotice);
  if (versionNotice) alerts.push(versionNotice);
  const confirmedLegacy =
    Boolean(identity.data) &&
    !identity.loading &&
    !identity.error &&
    !identity.data?.identity_model;
  if (page === "home") {
    if (versionTable.error) alerts.push(`版本读取失败：${versionTable.error}`);
    if (workspace.error) alerts.push(`工作与交付读取失败：${workspace.error}`);
    if (init.error && confirmedLegacy) alerts.push(`项目拓扑读取失败：${init.error}`);
    if (overview.error) alerts.push(`项目发布状态读取失败：${overview.error}`);
  }
  if (
    page === "topology" &&
    identity.data &&
    !identity.data?.identity_model &&
    !identity.loading &&
    !identity.error &&
    !init.loading &&
    !init.error &&
    init.data &&
    init.data.readiness.problems.length > 0
  ) {
    alerts.push(`项目拓扑待处理：${init.data.readiness.problems.join("；")}`);
  }
  if (tablePage && versionTable.error) alerts.push(`版本筛选读取失败：${versionTable.error}`);
  if (tablePage && tablePage === "cases" && runTable.error) alerts.push(`用例执行记录读取失败：${runTable.error}`);

  let content: ReactNode;
  if (projects.error) {
    content = <EmptyState kind="error" message={projects.error} onRetry={() => setTick((value) => value + 1)} />;
  } else if (!projects.data) {
    content = <EmptyState kind="loading" />;
  } else if (projects.data.length === 0) {
    content = <EmptyState kind="no-projects" />;
  } else if (!project) {
    content = (
      <EmptyState
        kind="error"
        message={route.project ? `项目 ${route.project} 不存在` : "正在确认项目…"}
        onRetry={() => setTick((value) => value + 1)}
      />
    );
  } else if (tables.error) {
    content = <EmptyState kind="error" message={tables.error} onRetry={() => setTick((value) => value + 1)} />;
  } else if (!tables.data) {
    content = <EmptyState kind="loading" />;
  } else if (page === "home") {
    content = versionTable.error ? (
      <EmptyState
        kind="error"
        message={versionTable.error}
        onRetry={() => setTick((value) => value + 1)}
      />
    ) : !versionTable.data ? (
      <EmptyState kind="loading" />
    ) : (
      <VersionManagement
        projectId={projectId}
        versions={versions}
        latest={latest}
        filter={filter}
        version={currentVersion}
        data={workspace.data}
        overview={overview.data}
        overviewLoading={overview.loading}
        overviewError={overview.error}
        onRetryOverview={() => setTick((value) => value + 1)}
        health={health.data}
        identityModel={identity.data?.identity_model}
        contract={identity.data?.contract ?? null}
        onFilterChange={changeFilter}
        onOpenVersion={(versionId) => setDetailVersionId(versionId)}
      />
    );
  } else if (page === "topology") {
    content = (
      <TopologyPage
        init={init.data}
        error={init.error}
        identity={identity.data}
        identityLoading={identity.loading}
        identityError={identity.error}
        onRetryIdentity={() => setIdentityRetry((value) => value + 1)}
        onRetryInit={() => setInitRetry((value) => value + 1)}
        currentVersionId={currentVersion?.id}
        onRefresh={() => setTick((value) => value + 1)}
      />
    );
  } else if (tablePage) {
    if (!pageTableSummary) {
      content = <EmptyState kind="no-tables" />;
    } else if (pageTable.error) {
      content = (
        <EmptyState
          kind="error"
          message={pageTable.error}
          onRetry={() => setTick((value) => value + 1)}
        />
      );
    } else if (!pageTable.data) {
      content = <EmptyState kind="loading" />;
    } else if (tablePage === "cases" && filter !== "all" && !runTable.data && runTable.loading) {
      content = <EmptyState kind="loading" />;
    } else {
      content = (
        <div className="card page-card">
          <div className="table-toolbar">
            <span className="toolbar-label">版本</span>
            <div className="select-wrap">
              <select
                aria-label="版本筛选"
                value={filter}
                onChange={(event) => {
                  const next = event.target.value;
                  if (next === "all") {
                    go({ filter: "all" });
                  } else if (next === "latest") {
                    go({ filter: "latest", version: latest ?? "" });
                  } else {
                    go({ filter: next, version: next });
                  }
                }}
              >
                <option value="all">全部版本</option>
                {latest ? <option value="latest">最新版本 · {latest}</option> : null}
                {[...versions].reverse().map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.id}
                  </option>
                ))}
              </select>
            </div>
            <span className="toolbar-label">共 {pageRows.length} 条</span>
            <span className="toolbar-meta">只读 · 字段由 Agent 定义</span>
          </div>
          <DataTable
            key={pageTable.data.table.id}
            tableId={pageTable.data.table.id}
            fields={pageTable.data.fields}
            rows={pageRows}
            onOpenRelation={(targetTableId, rowId) => go({ table: targetTableId, row: rowId })}
            onOpenRelationList={(targetTableId, rowIds, sourceField) =>
              setRelationList({ tableId: targetTableId, rowIds, field: sourceField })
            }
          />
          <div className="table-foot">
            <span>行来自项目 SQLite 的原始记录；字段渲染、关联与筛选沿用原实现。</span>
            <span>{tableVersion ? `范围：${tableVersion.id}` : "范围：全部版本"}</span>
          </div>
        </div>
      );
    }
  }

  const detailVersion = detailVersionId
    ? versions.find((row) => row.id === detailVersionId) ?? null
    : null;
  const relationTable = targetTable;

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect width="24" height="24" rx="6" fill="#2e4a7d" />
            <path fill="#fff" d="M5 6h14v3H5z" />
            <path fill="#fff" d="M5 11h5v7H5z" />
            <path fill="#b9c8dd" d="M12 11h7v3h-7zM12 15h4v3h-4z" />
          </svg>
          TableFlow
        </div>
        <span className="top-rule" />
        <span className="top-project">{project?.name ?? "未选择项目"}</span>
        <select
          className="top-project-select"
          aria-label="切换项目"
          value={projectId}
          onChange={(event) => switchProject(event.target.value)}
        >
          {!projectId ? <option value="">选择项目</option> : null}
          {projectList.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        <span className="spacer" />
        <div className="top-actions">
          <button
            type="button"
            className="btn icon ghost"
            aria-label="刷新数据"
            title="刷新数据"
            onClick={() => setTick((value) => value + 1)}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M20 11a8 8 0 0 0-14.9-3M4 5v4h4M4 13a8 8 0 0 0 14.9 3M20 19v-4h-4" />
            </svg>
          </button>
        </div>
      </header>

      <div className="shell">
        <aside className="sidebar" aria-label="项目导航">
          <div className="side-title">
            项目 <span>{projectList.length}</span>
          </div>
          <nav className="proj-list" aria-label="项目">
            {projectList.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`proj${item.id === projectId ? " active" : ""}`}
                aria-current={item.id === projectId ? "page" : undefined}
                onClick={() => switchProject(item.id)}
              >
                <span>{item.name}</span>
                <span className="mark" />
              </button>
            ))}
          </nav>
          <div className="side-foot">
            <span className="dot" />
            协调服务 {health.data?.version ?? "未核实"} · {health.data?.status === "ok" ? "正常" : health.data ? "异常" : "未核实"}
          </div>
        </aside>

        <main className="main">
          <div className="page-head">
            <div className="crumbs">
              <span className="project">{project?.name ?? "项目"}</span>
              <span className="sep">/</span>
              <h1 ref={headingRef} tabIndex={-1}>
                {pages[page]}
              </h1>
            </div>
          </div>
          <div className="tabs" role="tablist" aria-label="页面">
            {pageOrder.map((key) => (
              <button
                type="button"
                role="tab"
                key={key}
                className={`tab${key === page ? " active" : ""}`}
                aria-selected={key === page}
                onClick={() => go({ page: key as Page, table: "", row: "" })}
              >
                {pages[key]}
              </button>
            ))}
          </div>
          {alerts.length > 0 ? (
            <div className="view-slot">
              {alerts.map((alert) => (
                <p className="notice" role="alert" key={alert}>
                  {alert}
                </p>
              ))}
            </div>
          ) : null}
          <div className="view-slot">{content}</div>
        </main>
      </div>


      {detailVersion ? (
        <VersionModal
          version={detailVersion}
          init={init.data}
          data={workspace.data}
          versionFields={versionTable.data?.fields ?? []}
          identityModel={identity.data?.identity_model}
          contract={identity.data?.contract ?? null}
          identityAgents={identity.data?.agents ?? null}
          onClose={() => setDetailVersionId(null)}
          onOpenRaw={() => {
            setDetailVersionId(null);
            if (versionTableId) go({ table: versionTableId, row: detailVersion.id });
          }}
          onOpenRelationList={(field, rowIds) => {
            const targetTable = relationTargetTableId(field);
            if (!targetTable) return;
            setDetailVersionId(null);
            setRelationList({ tableId: targetTable, rowIds, field });
          }}
        />
      ) : null}

      {relationOpen && relationTable ? (
        <RelationModal
          tableId={relationTable.id}
          rowId={route.row}
          onClose={() => go({ table: "", row: "" })}
        />
      ) : null}

      {relationList ? (
        <RelationListModal
          field={relationList.field}
          tableId={relationList.tableId}
          rowIds={relationList.rowIds}
          onClose={() => setRelationList(null)}
          onPick={(rowId) => {
            const target = relationList;
            setRelationList(null);
            go({ table: target.tableId, row: rowId });
          }}
        />
      ) : null}
    </>
  );
}
