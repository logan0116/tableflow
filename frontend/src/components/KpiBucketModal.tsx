import { useEffect, useState } from "react";

import { fetchOverviewBucket } from "../api";
import type { BucketName, BucketResponse } from "../types";
import { useFocusTrap } from "../hooks/useFocusTrap";
import { EnumTag } from "./EnumTag";

interface KpiBucketModalProps {
  projectId: string;
  bucket: BucketName;
  label: string;
  onClose: () => void;
}

type ModalState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: BucketResponse };

/**
 * 统计计数明细（069 修订）：按桶读取该计数包含的行，编号 + 判据状态两列。
 * 数据与计数同源，条数即格子上的数字；读取失败只在弹窗内提示。
 */
export function KpiBucketModal({ projectId, bucket, label, onClose }: KpiBucketModalProps) {
  const [state, setState] = useState<ModalState>({ status: "loading" });
  const [retryTick, setRetryTick] = useState(0);
  const dialogRef = useFocusTrap<HTMLDivElement>();

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    fetchOverviewBucket(projectId, bucket)
      .then((data) => {
        if (!cancelled) {
          setState({ status: "ready", data });
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setState({ status: "error", message: error.message });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, bucket, retryTick]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div ref={dialogRef} tabIndex={-1} className="modal" role="dialog" aria-modal="true" aria-label={label}>
        <header>
          <h2>
            {label}
            {state.status === "ready" ? ` · ${state.data.rows.length} 项` : ""}
          </h2>
          <button type="button" onClick={onClose}>
            关闭
          </button>
        </header>

        {state.status === "loading" ? (
          <div className="state" role="status">正在加载明细…</div>
        ) : state.status === "error" ? (
          <div className="state">
            <p className="kpi-error" role="alert">明细读取失败：{state.message}</p>
            <button
              type="button"
              className="kpi-retry"
              onClick={() => setRetryTick((value) => value + 1)}
            >
              重试明细读取
            </button>
          </div>
        ) : (
          <table className="relation-table kpi-bucket-table">
            <thead>
              <tr>
                <th>编号</th>
                <th>{state.data.status_field}</th>
              </tr>
            </thead>
            <tbody>
              {state.data.rows.map((row) => (
                <tr key={row.id}>
                  <td className="relation-id">{row.id}</td>
                  <td>
                    <EnumTag option={{ value: row.status, label: row.label, tone: row.tone }} fallback={row.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
