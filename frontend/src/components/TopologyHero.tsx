export interface TopologyHeroStat {
  label: string;
  value: string | number;
  hint?: string;
}

export interface TopologyHeroBadge {
  label: string;
  tone?: "neutral" | "accent" | "ok" | "warn" | "bad";
}

/**
 * 151-AR：项目拓扑两套视图共用的页面概览区。
 * 仅展示既有数据（identity/init），不请求接口、不推断权限、不写业务。
 */
export function TopologyHero({
  title,
  subtitle,
  badges = [],
  stats = [],
  note,
}: {
  title: string;
  subtitle: string;
  badges?: TopologyHeroBadge[];
  stats?: TopologyHeroStat[];
  note?: string;
}) {
  return (
    <section className="topo-hero" aria-label="项目拓扑概览">
      <div className="topo-hero-main">
        <span className="topo-eyebrow">项目拓扑</span>
        <h2>{title}</h2>
        <p className="topo-hero-sub">{subtitle}</p>
        {note ? <p className="topo-hero-note">{note}</p> : null}
      </div>
      {badges.length > 0 || stats.length > 0 ? (
        <div className="topo-hero-side">
          {badges.length > 0 ? (
            <div className="topo-hero-badges" aria-label="项目拓扑状态">
              {badges.map((badge) => (
                <span
                  className={`chip topo-badge topo-badge-${badge.tone ?? "neutral"}`}
                  key={badge.label}
                >
                  {badge.label}
                </span>
              ))}
            </div>
          ) : null}
          {stats.length > 0 ? (
            <dl className="topo-hero-stats">
              {stats.map((item) => (
                <div className="topo-hero-stat" key={item.label}>
                  <dt>{item.label}</dt>
                  <dd>{item.value}</dd>
                  {item.hint ? <span className="topo-hero-stat-hint">{item.hint}</span> : null}
                </div>
              ))}
            </dl>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
