import { useEffect, useMemo, useRef, useState } from "react";

import {
  GRAPH_WIDTH,
  NODE_HEIGHT,
  NODE_WIDTH,
  layoutEdgeLabels,
  layoutTopology,
  type EdgeLabelGeometry,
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
  const dragRef = useRef<{
    id: string;
    pointerId: number;
    target: SVGGElement | null;
    startX: number;
    startY: number;
    dx: number;
    dy: number;
  } | null>(null);

  useEffect(() => {
    setOffsets({});
  }, [graph]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    // BUG-v1.23.34-01/02：Chrome 对 SVG 内部节点矩形/组合不按 touch-action:none 阻止手势，
    // 命中节点矩形时仍会触发 pointercancel；仅在触摸起点位于拓扑节点及其任意后代时
    // 阻止浏览器默认手势（节点拖动），空白/画框 padding/连线/标签不阻止，保持原生滚动。
    const onTouchStart = (event: TouchEvent) => {
      const raw = event.target;
      const element =
        raw instanceof Element
          ? raw
          : raw instanceof Node
            ? raw.parentElement
            : null;
      if (element?.closest?.(".topology-node")) {
        event.preventDefault();
      }
    };
    svg.addEventListener("touchstart", onTouchStart, { passive: false });
    return () => {
      svg.removeEventListener("touchstart", onTouchStart);
    };
  }, [graph.nodes.length]);

  if (graph.nodes.length === 0) {
    return <p className="topology-empty">{graph.empty}</p>;
  }

  const positions: Record<string, { x: number; y: number }> = {};
  for (const node of graph.nodes) {
    const point = base[node.id] ?? { x: 0, y: 0 };
    const offset = offsets[node.id] ?? { dx: 0, dy: 0 };
    positions[node.id] = { x: point.x + offset.dx, y: point.y + offset.dy };
  }

  const labelLayout = layoutEdgeLabels(graph, positions);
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

  const endDrag = (pointerId?: number, options: { revert?: boolean } = {}) => {
    const drag = dragRef.current;
    if (!drag) return;
    if (pointerId !== undefined && drag.pointerId !== pointerId) return;
    dragRef.current = null;
    if (options.revert) {
      // 指针取消/移出画布/触摸中断：回退该次拖动偏移，避免残留错误位置。
      setOffsets((previous) => {
        const next = { ...previous };
        if (drag.dx === 0 && drag.dy === 0) {
          delete next[drag.id];
        } else {
          next[drag.id] = { dx: drag.dx, dy: drag.dy };
        }
        return next;
      });
    }
    try {
      if (drag.target?.hasPointerCapture?.(drag.pointerId)) {
        drag.target.releasePointerCapture(drag.pointerId);
      }
    } catch {
      /* 某些浏览器在指针已释放后抛错，安全忽略 */
    }
  };

  const onPointerDown = (event: React.PointerEvent<SVGGElement>, nodeId: string) => {
    // 只在节点上启动本地拖动；空白/连线/标签区域交给浏览器原生平移/滚动。
    if (event.pointerType === "mouse" && event.button !== 0) return;
    const current = offsets[nodeId] ?? { dx: 0, dy: 0 };
    const target = event.currentTarget;
    dragRef.current = {
      id: nodeId,
      pointerId: event.pointerId,
      target,
      startX: event.clientX,
      startY: event.clientY,
      dx: current.dx,
      dy: current.dy,
    };
    try {
      target.setPointerCapture?.(event.pointerId);
    } catch {
      /* 无指针捕获能力时仍由 SVG 上的 pointermove 兜底 */
    }
  };
  const onPointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const bounds = svgRef.current?.getBoundingClientRect();
    if (
      bounds &&
      (event.clientX < bounds.left ||
        event.clientX > bounds.right ||
        event.clientY < bounds.top ||
        event.clientY > bounds.bottom)
    ) {
      // 164/165：指针移出 SVG 画布时安全结束并回退，避免捕获残留。
      endDrag(event.pointerId, { revert: true });
      return;
    }
    const factor = scale();
    const dx = drag.dx + (event.clientX - drag.startX) * factor;
    const dy = drag.dy + (event.clientY - drag.startY) * factor;
    setOffsets((previous) => ({ ...previous, [drag.id]: { dx, dy } }));
  };
  const onPointerUp = (event: React.PointerEvent<SVGSVGElement>) => {
    endDrag(event.pointerId);
  };
  const onPointerCancel = (event: React.PointerEvent<SVGSVGElement>) => {
    endDrag(event.pointerId, { revert: true });
  };
  const onLostPointerCapture = (event: React.PointerEvent<SVGSVGElement>) => {
    endDrag(event.pointerId, { revert: true });
  };
  const onPointerLeave = (event: React.PointerEvent<SVGSVGElement>) => {
    endDrag(event.pointerId, { revert: true });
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
          onPointerCancel={onPointerCancel}
          onLostPointerCapture={onLostPointerCapture}
          onPointerLeave={onPointerLeave}
        >
          {graph.edges.map((edge) => {
            const geometry: EdgeLabelGeometry | undefined = labelLayout[edge.id];
            if (!geometry) return null;
            let baseline = geometry.y - geometry.height / 2 + 11;
            const linePositions = geometry.lines.map((line) => {
              const y = baseline;
              baseline += line.lineHeight;
              return y;
            });
            return (
              <g key={edge.id} className={`topology-edge topology-edge-${edge.tone}`}>
                <path d={geometry.d} />
                <text x={geometry.x} y={linePositions[0] ?? geometry.y} textAnchor="middle">
                  {geometry.lines.map((line, index) => (
                    <tspan
                      key={`${edge.id}-line-${index}`}
                      className={line.kind === "label" ? "topology-edge-label" : "topology-edge-sub"}
                      x={geometry.x}
                      y={linePositions[index]}
                    >
                      {line.text}
                    </tspan>
                  ))}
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
