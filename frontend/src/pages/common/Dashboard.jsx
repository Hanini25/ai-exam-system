import { Link } from "react-router-dom";
import { BarList, BLOOM_ORDER, bloomColor, catColors, ChartCard, ColumnChart, DIFF_COLOR, DIFF_ORDER, DonutChart, inOrder, Legend, TrendChart,
  useVizTheme } from "../../components/charts";
import { ErrorBox, fmtDate, Loading, PageHeader, Stat, StatusBadge, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

/** "R. Lakshmi" -> "Lakshmi": skip initials so the greeting uses the real name. */
const firstName = (name) => (/administrator/i.test(name) ? "Admin" : name.split(" ").find((p) => p.replace(".", "").length > 1) || name);

const STATUS_LABEL = { draft: "Draft", under_review: "Under review", approved: "Approved", rejected: "Rejected" };
const STATUS_ICON = { draft: "edit", under_review: "hourglass", approved: "checkCircle", rejected: "xCircle" };
const tableOf = (rows, a = "label", b = "count", head = ["Category", "Count"]) => ({ columns: head, rows: rows.map((r) => [r[a], r[b]]) });
const shortDate = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** Papers by status: a donut of the four states, each with its status colour, icon, number and share. */
function StatusDonut({ rows }) {
  const order = ["draft", "under_review", "approved", "rejected"];
  const by = Object.fromEntries(rows.map((r) => [r.status, r.count]));
  const data = order.map((k) => ({ status: k, label: STATUS_LABEL[k], count: by[k] || 0 }))
    .concat(rows.filter((r) => !order.includes(r.status)).map((r) => ({ ...r, label: r.status })));
  const colorOf = (d, t) => ({ draft: t.vizNeutral, under_review: t.vizWarning, approved: t.vizGood, rejected: t.vizCritical }[d.status] || t.viz1);
  return <DonutChart data={data} colorOf={colorOf} iconOf={(d) => STATUS_ICON[d.status] || "file"} centerLabel="papers" name="Papers" />;
}

/** Colour each unit bar by its subject when there are at most four subjects (fixed order, never cycled). */
const subjectOf = (label) => String(label).trim().split(/\s+/)[0];

function UnitChart({ rows }) {
  const t = useVizTheme();
  const subjects = [...new Set(rows.map((r) => subjectOf(r.label)))];
  const many = subjects.length > 4;
  const colorOf = (d, tt) => (many ? tt.viz1 : catColors(tt)[subjects.indexOf(subjectOf(d.label))]);
  return { chart: <BarList data={rows} label="label" y="count" name="Questions" labelWidth={124} colorOf={colorOf} />,
    legend: !many && subjects.length > 1 ? <Legend items={subjects.map((s, i) => ({ label: s, color: catColors(t)[i] }))} /> : null };
}

function BloomLegend() {
  const t = useVizTheme();
  return <Legend items={[{ label: "Lower-order thinking", color: t.vizLower }, { label: "Higher-order thinking", color: t.vizHigher }]} />;
}

function TargetLegend() {
  const t = useVizTheme();
  return <Legend items={[{ label: "Met target", color: t.vizGood }, { label: "Below target", color: t.vizWarning }]} />;
}

export default function Dashboard() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useFetch("/dashboard");
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  return user.role === "student" ? <StudentDash data={data} user={user} /> : <StaffDash data={data} user={user} />;
}

function StaffDash({ data, user }) {
  const statusMap = Object.fromEntries(data.papers_by_status.map((s) => [s.status, s.count]));
  const qb = data.question_bank;
  const cov = data.syllabus_coverage;
  return (
    <>
      <PageHeader title={`Welcome, ${firstName(user.name)}`}
        sub={user.role === "admin" ? "Institution overview" : user.role === "reviewer"
          ? "Papers waiting for your review and academic reports" : "Your examination preparation at a glance"}>
        {user.role === "faculty" && <Link className="btn btn-ai" to="/papers/generate"><Icon n="ai" /> Generate question paper</Link>}
      </PageHeader>
      <div className="grid g4">
        <Stat label="Question bank" value={qb.total} note={`${qb.drafts} draft(s) awaiting review`} />
        <Stat label="Papers under review" value={statusMap.under_review || 0} note={`${statusMap.approved || 0} approved`} />
        <Stat label="Scripts to evaluate" value={data.pending_evaluations} note="Online test answers" />
        <Stat label="Syllabus coverage" value={cov.total_units ? `${Math.round(cov.covered_units * 100 / cov.total_units)}%` : "–"}
          note={`${cov.covered_units}/${cov.total_units} units in approved papers`} />
      </div>

      <div className="grid g3 mt">
        <ChartCard title="Question papers by status" sub="Where every paper is in the approval workflow" icon="stamp" tone="green"
          height={190} table={{ columns: ["Status", "Papers"], rows: data.papers_by_status.map((r) => [STATUS_LABEL[r.status] || r.status, r.count]) }}>
          <StatusDonut rows={data.papers_by_status} />
        </ChartCard>
        <ChartCard title="Questions by difficulty" sub="Number of questions in the bank" icon="barbell" tone="teal" table={tableOf(inOrder(qb.by_difficulty, DIFF_ORDER), "label", "count", ["Difficulty", "Questions"])}>
          <ColumnChart data={inOrder(qb.by_difficulty, DIFF_ORDER)} x="label" y="count" name="Questions" valueLabels
            colorOf={(d, t) => DIFF_COLOR(t)[d.label] || t.viz1} />
        </ChartCard>
        <ChartCard title="Questions by Bloom's level" sub="Lower-order → higher-order thinking" icon="brain" tone="orange" footer={<BloomLegend />} table={tableOf(inOrder(qb.by_bloom, BLOOM_ORDER), "label", "count", ["Bloom's level", "Questions"])}>
          <BarList data={inOrder(qb.by_bloom, BLOOM_ORDER)} label="label" y="count" name="Questions" labelWidth={92}
            colorOf={(d, t) => bloomColor(t, d.label)} />
        </ChartCard>
      </div>

      <div className="grid g2 mt">
        <UnitCard rows={qb.by_unit} />
        {user.role === "admin" ? (
          <ChartCard title="System activity" sub="Actions per day, last 14 days" icon="chartUp" tone="teal" table={{ columns: ["Date", "Actions"], rows: data.activity.map((a) => [a.date, a.count]) }}>
            <TrendChart data={data.activity} x="date" y="count" name="Actions" tickFormatter={shortDate} labelOf={(r) => shortDate(r.date)} />
          </ChartCard>
        ) : (
          <div className="card">
            <div className="card-head"><h3>Pending reviews</h3><Link to="/papers?status=under_review" className="small">View all</Link></div>
            {data.pending_reviews.length ? (
              <table className="table"><tbody>
                {data.pending_reviews.map((p) => (
                  <tr key={p.id}><td><Link to={`/papers/${p.id}`}>{p.exam_name} · Set {p.set_label}</Link>
                    <div className="small muted">{p.subject_code} · by {p.created_by}</div></td>
                    <td className="small muted nowrap">{fmtDate(p.created_at, false)}</td></tr>
                ))}
              </tbody></table>
            ) : <div className="empty">No papers waiting for review.</div>}
          </div>
        )}
      </div>

      {user.role === "admin" && (
        <div className="grid g2 mt">
          <ChartCard title="Users by role" sub="Everyone who can sign in" icon="users" tone="amber" height={200}
            table={tableOf(data.users_by_role, "label", "count", ["Role", "Users"])}>
            <DonutChart data={[...data.users_by_role].sort((a, b) => b.count - a.count)} centerLabel="users" name="Users" />
          </ChartCard>
          <div className="card">
            <div className="card-head"><h3>Recent activity</h3><Link to="/admin/audit" className="small">Audit log</Link></div>
            <table className="table"><tbody>
              {data.recent_activity.map((a, i) => (
                <tr key={i}><td><b>{a.user}</b> <span className="muted">{a.action.replaceAll("_", " ")}</span></td>
                  <td className="small muted nowrap">{fmtDate(a.timestamp)}</td></tr>
              ))}
            </tbody></table>
          </div>
        </div>
      )}
      {data.my_papers_by_status && (
        <div className="card mt card-pad row" style={{ gap: 24 }}>
          <b>My papers:</b>
          {data.my_papers_by_status.map((s) => <span key={s.status} className="row"><StatusBadge status={s.status} /> {s.count}</span>)}
          <Link className="right" to="/papers">Open my papers →</Link>
        </div>
      )}
    </>
  );
}

function StudentDash({ data, user }) {
  const perf = data.performance;
  return (
    <>
      <PageHeader title={`Hello, ${firstName(user.name)}`} sub={`Register No. ${user.register_no || "-"}`} />
      <div className="grid g3">
        <Stat label="Tests available" value={data.upcoming_tests.length} />
        <Stat label="Tests completed" value={data.completed_tests} />
        <Stat label="Overall score" value={perf.overall_percent != null ? `${perf.overall_percent}%` : "–"}
          note="From released results" />
      </div>
      <div className="grid g2 mt">
        <div className="card">
          <div className="card-head"><h3>Open and upcoming tests</h3><Link to="/my/tests" className="small">All tests</Link></div>
          {data.upcoming_tests.length ? (
            <table className="table"><tbody>
              {data.upcoming_tests.map((t) => (
                <tr key={t.id}><td><b>{t.title}</b>{t.is_practice && <span className="badge b-purple" style={{ marginLeft: 6 }}>Practice</span>}
                  <div className="small muted">{t.start_time ? fmtDate(t.start_time) : "Any time"}</div></td>
                  <td><StatusBadge status={t.state} /></td></tr>
              ))}
            </tbody></table>
          ) : <div className="empty">No tests right now. Try the <Link to="/my/practice">practice</Link> section.</div>}
        </div>
        <ChartCard title="My Course Outcome performance" sub={`Average score per CO · target ${perf.target_percent ?? 60}%`} icon="target"
          tone="green" footer={<TargetLegend />}
          empty={!perf.co_wise.length && "Results will appear after faculty release them."}
          table={{ columns: ["CO", "Average %"], rows: perf.co_wise.map((c) => [c.co_code, `${c.average_percent}%`]) }}>
          <ColumnChart data={perf.co_wise} x="co_code" y="average_percent" name="Average" unit="%" domain={[0, 100]} ticks={[0, 25, 50, 75, 100]}
            refs={[{ value: perf.target_percent ?? 60, label: "Target", unit: "%" }]} valueLabels
            colorOf={(d, t) => (d.average_percent >= (perf.target_percent ?? 60) ? t.vizGood : t.vizWarning)} />
        </ChartCard>
      </div>
      {perf.weak_topics.length > 0 && (
        <div className="card mt">
          <div className="card-head"><h3>Topics to revise</h3></div>
          <div className="card-body chip-select">
            {perf.weak_topics.map((t, i) => <span key={i} className="badge b-amber">Unit {t.unit_no}: {t.topic} ({t.average_percent}%)</span>)}
          </div>
        </div>
      )}
    </>
  );
}

function UnitCard({ rows }) {
  const { chart, legend } = UnitChart({ rows });
  return (
    <ChartCard title="Question bank by unit" sub="Subject code and unit" icon="books" tone="blue" footer={legend}
      height={Math.min(420, Math.max(200, rows.length * 30 + 20))}
      table={tableOf(rows, "label", "count", ["Subject · unit", "Questions"])} empty={!rows.length && "No questions yet."}>
      {chart}
    </ChartCard>
  );
}
