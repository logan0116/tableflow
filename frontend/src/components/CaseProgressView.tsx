import type { CaseProgress } from "../case-progress";

/**
 * 162-AR：版本列表/详情共用的设计数量与执行进度分行展示。
 * 文案直接可见并带可访问名称，不依赖 title 悬停或颜色区分。
 */
export function CaseProgressView({
  progress,
  className = "",
}: {
  progress: CaseProgress;
  className?: string;
}) {
  return (
    <span
      className={`case-progress${className ? ` ${className}` : ""}`}
      role="group"
      aria-label={`用例进度：${progress.ariaLabel}`}
    >
      {progress.designedLabel ? (
        <span className="case-progress-line" data-kind="designed">
          {progress.designedLabel}
        </span>
      ) : null}
      <span className="case-progress-line" data-kind="execution">
        {progress.executionLabel}
      </span>
    </span>
  );
}
