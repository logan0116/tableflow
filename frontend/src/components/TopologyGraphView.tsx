import { useEffect, useMemo, useRef, useState } from "react";

import {
  GRAPH_WIDTH,
  NODE_HEIGHT,
  NODE_WIDTH,
  layoutTopology,
  type TopologyEdge,
  type TopologyGraph,
  type TopologyNode,
} from "../topology";

interface Offset {
  dx: number;
  dy: number;
}

function truncate(value: string, max = 24): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

function edgePath(
  edge: TopologyEdge,
  positions: Record<string, { x: number; y: number }>,
): { d: string; labelX: number; labelY: number } | null {
  const from = positions[edge.from];
  const to = positions[edge.to];
  if (!from || !to) return null;
  const x1 = from.x + NODE_WIDTH;
  const y1 = from.y + NODE_HEIGHT / 2;
  const x2 = to.x;
  const y2 = to.y + NODE_HEIGHT / 2;
  const control = Math.max(40, Math.abs(x2 - x1) * 0.4);
  const c1x = x1 + control;
  const c2x = x2 - control;
  const d = `M ${x1} ${y1} C ${c1x} ${y1}, ${c2x} ${y2}, ${x2} ${y2}`;
  const t = 0.5;
  const labelX =
    (1 - t) ** 3 * x1 + 3 * (1 - t) ** 2 * t * c1x + 3 * (1 - t) * t ** 2 * c2x + t ** 3 * x2;
  const labelY =
    (1 - t) ** 3 * y1 + 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t ** 2 * y2 + t ** 3 * y2 + edge.labelOffset;
  return { d, labelX, labelY };
}

export function TopologyGraphView({
  graph,
  ariaLabel,
}: {
  graph: TopologyGraph;
  ariaLabel: string;
}) {
  const base = useMemo(() => layoutTopology(graph), [graph]);
  const [offsets, setOffsets] = useState<Record<string, Offset>>({});
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<{ id: string; startX: number; startY: number; dx: number; dy: number } | null>(
    null,
  );

  useEffect(() => {
    setOffsets({});
  }, [graph]);

  if (graph.nodes.length === 0) {
    return <p className="topology-empty">{graph.empty}</p>;
  }

  const positions: Record<string, { x: number; y: number }> = {};
  for (const node of graph.nodes) {
    const point = base[node.id] ?? { x: 0, y: 0 };
    const offset = offsets[node.id] ?? { dx: 0, dy: 0 };
    positions[node.id] = { x: point.x + offset.dx, y: point.y + offset.dy };
  }

  const nodeById = new Map(graph.nodes.map((node) => [node.id, node]));
  const nodeLabel = (node: TopologyNode) =>
    [node.title, node.subtitle, node.meta, ...node.details].filter(Boolean).join("；");
  const edgeLabel = (edge: TopologyEdge) => {
    const from = nodeById.get(edge.from)?.title ?? edge.from;
    const to = nodeById.get(edge.to)?.title ?? edge.to;
    return `${from} 到 ${to}：${edge.label}；${edge.sublabel}`;
  };

  const scale = () => {
    const rect = svgRef.current?.getBoundingClientRect();
    return rect && rect.width > 0 ? GRAPH_WIDTH / rect.width : 1;
  };

  const onPointerDown = (event: React.PointerEvent<SVGGElement>, nodeId: string) => {
    const current = offsets[nodeId] ?? { dx: 0, dy: 0 };
    dragRef.current = {
      id: nodeId,
      startX: event.clientX,
      startY: event.clientY,
      dx: current.dx,
      dy: current.dy,
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };
  const onPointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    if (!drag) return;
    const factor = scale();
    const dx = drag.dx + (event.clientX - drag.startX) * factor;
    const dy = drag.dy + (event.clientY - drag.startY) * factor;
    setOffsets((previous) => ({ ...previous, [drag.id]: { dx, dy } }));
  };
  const onPointerUp = () => {
    dragRef.current = null;
  };

  return (
    <div className="topology-panel">
      <div className="topology-toolbar">
        <span className="topology-note">{graph.note}</span>
        <button
          type="button"
          className="btn ghost topo-reset-button"
          onClick={() => setOffsets({})}
          disabled={Object.keys(offsets).length === 0}
        >
          重置布局
        </button>
      </div>
      {graph.empty ? <p className="topology-warning">{graph.empty}</p> : null}
      <div
        className="topology-graph-frame"
        role="group"
        aria-label={`${ariaLabel}画布`}
      >
        <svg
          ref={svgRef}
          className="topology-graph"
          viewBox={`0 0 ${GRAPH_WIDTH} ${graph.height}`}
          role="img"
          aria-label={ariaLabel}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerLeave={onPointerUp}
        >
          {graph.edges.map((edge) => {
            const geometry = edgePath(edge, positions);
            if (!geometry) return null;
            return (
              <g key={edge.id} className={`topology-edge topology-edge-${edge.tone}`}>
                <path d={geometry.d} />
                <text x={geometry.labelX} y={geometry.labelY} textAnchor="middle">
                  <tspan className="topology-edge-label">{edge.label}</tspan>
                  <tspan className="topology-edge-sub" x={geometry.labelX} dy="15">
                    {edge.sublabel}
                  </tspan>
                </text>
              </g>
            );
          })}
          {graph.nodes.map((node: TopologyNode) => {
            const point = positions[node.id];
            if (!point) return null;
            return (
              <g
                key={node.id}
                className={`topology-node topology-node-${node.kind} topology-tone-${node.tone}${
                  node.kind === "agent" && node.role ? ` topology-node-role-${node.role}` : ""
                }`}
                transform={`translate(${point.x}, ${point.y})`}
                tabIndex={0}
                role="img"
                aria-label={nodeLabel(node)}
                onPointerDown={(event) => onPointerDown(event, node.id)}
              >
                <title>{node.details.join("\n")}</title>
                <rect width={NODE_WIDTH} height={NODE_HEIGHT} rx={12} />
                <text className="topology-node-title" x={12} y={25}>
                  {truncate(node.title)}
                </text>
                <text className="topology-node-subtitle" x={12} y={44}>
                  {truncate(node.subtitle, 28)}
                </text>
                {node.meta ? (
                  <text className="topology-node-meta" x={12} y={62}>
                    {truncate(node.meta, 30)}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
      </div>
      <div className="topology-a11y sr-only" aria-label={`${ariaLabel}文字列表`}>
        <h4>文字列表（键盘 / 窄屏）</h4>
        <ol aria-label={`${ariaLabel}节点`}>
          {graph.nodes.map((node) => (
            <li key={node.id}>
              {nodeLabel(node)}
            </li>
          ))}
        </ol>
        {graph.edges.length > 0 ? (
          <ol aria-label={`${ariaLabel}连线`}>
            {graph.edges.map((edge) => (
              <li key={edge.id}>
                {edgeLabel(edge)}
              </li>
            ))}
          </ol>
        ) : null}
      </div>
      <p className="topology-hint">拖动节点可临时排布（只改本地预览，不写业务）；重置布局恢复默认位置。</p>
    </div>
  );
}
