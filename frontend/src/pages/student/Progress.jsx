import { useParams } from "react-router-dom";
import { ChartCard, ColumnChart, TrendChart } from "../../components/charts";
import { Empty, Loading, PageHeader, Stat, useFetch } from "../../components/ui";
import Icon, { BADGE_ICON } from "../../components/Icon";

/** New feature: student progress (score trend, strengths, streak) and achievement badges.
 *  Students see their own page; staff open /progress/students/:id from "Student progress". */
export default function Progress() {
  const { id } = useParams();
  const { data, loading, error } = useFetch(id ? `/progress/students/${id}` : "/progress/me", [id]);
  if (loading) return <Loading />;
  if (error) return <div className="alert alert-danger">{error}</div>;
  const s = data.stats;
  const earned = data.badges.filter((b) => b.earned);
  const locked = data.badges.filter((b) => !b.earned).sort((a, b) => b.progress - a.progress);
  const timeline = data.timeline.map((t, i) => ({ ...t, n: i + 1, short: new Date(t.date).toLocaleDateString(undefined, { day: "numeric", month: "short" }) }));
  const units = data.unit_wise.length ? data.unit_wise.map((u) => ({ label: `Unit ${u.unit_no}`, value: u.average_percent }))
    : data.practice_units.map((u) => ({ label: `${u.subject} U${u.unit_no}`, value: u.percent }));

  return (
    <>
      <PageHeader title={id ? `${data.student.name}'s progress` : "My progress & badges"}
        crumb={id ? "Student progress" : undefined}
        sub={id ? data.student.register_no : "Every test and practice paper counts. Keep your streak going!"} />

      <div className="grid g4 mb">
        <div className="card card-pad streak">
          <span className="streak-flame"><Icon n={s.current_streak ? "fire" : "sprout"} weight="fill" /></span>
          <div><div className="stat-label">Practice streak</div><div className="stat-value">{s.current_streak} day{s.current_streak === 1 ? "" : "s"}</div>
            <div className="stat-note">Best: {s.best_streak} · {s.active_days} active days</div></div>
        </div>
        <Stat label="Average score" value={s.average_percent != null ? `${s.average_percent}%` : "–"} note={s.best_percent != null ? `Best ${s.best_percent}%` : "No marks yet"} />
        <Stat label="Tests & practice" value={s.tests_taken + s.practice_done} note={`${s.tests_taken} tests · ${s.practice_done} practice`} />
        <Stat label="Badges" value={`${data.earned_count} / ${data.badges.length}`} note={earned.length ? `Latest: ${earned[earned.length - 1].title}` : "Earn your first one!"} />
      </div>

      <div className="grid g2 mb">
        <ChartCard title="Score trend" icon="chartUp" tone="teal" sub="Each test and practice paper, oldest to newest" height={250}
          empty={!timeline.length && "No scores yet. Take a practice paper to see your trend."}
          table={{ columns: ["Date", "Paper", "Score"], rows: timeline.map((t) => [t.short, t.label, `${t.percent}%`]) }}>
          <TrendChart data={timeline} x="short" y="percent" name="Score" unit="%" domain={[0, 100]}
            labelOf={(r) => `${r.short} · ${r.label}`} />
        </ChartCard>
        <ChartCard title="Strength by unit" icon="books" tone="blue" sub={data.unit_wise.length ? "Average in released test results" : "Average in practice papers"} height={250}
          empty={!units.length && "No unit data yet."}
          table={{ columns: ["Unit", "Average %"], rows: units.map((u) => [u.label, `${u.value}%`]) }}>
          <ColumnChart data={units} x="label" y="value" name="Average" unit="%" domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} />
        </ChartCard>
      </div>

      {data.weak_topics?.length > 0 && (
        <div className="card card-pad mb">
          <h3>Topics to revise</h3>
          <div className="row mt-s">{data.weak_topics.map((t) => (
            <span key={`${t.unit_no}-${t.topic}`} className="badge b-amber">Unit {t.unit_no} · {t.topic} · {t.average_percent}%</span>))}</div>
        </div>
      )}

      <div className="card card-pad">
        <div className="row between mb"><h3>Badges</h3><span className="small muted">{data.earned_count} earned</span></div>
        <div className="badge-grid">
          {[...earned, ...locked].map((b) => (
            <div key={b.code} className={`badge-tile ${b.earned ? "" : "locked"} ${data.new_badges.includes(b.code) ? "celebrate" : ""}`}
              title={b.earned ? `Earned ${new Date(b.earned_at).toLocaleDateString()}` : "Locked"}>
              <div className="b-ico"><Icon n={BADGE_ICON[b.code] || "medal"} weight={b.earned ? "fill" : "regular"} /></div>
              <div className="b-title">{b.title}</div>
              <div className="b-desc">{b.description}</div>
              {b.earned ? <span className="badge b-green">Earned</span>
                : <div className="progress" aria-label={`${Math.round(b.progress * 100)}% done`}><div style={{ width: `${Math.round(b.progress * 100)}%` }} /></div>}
            </div>))}
        </div>
      </div>
    </>
  );
}
