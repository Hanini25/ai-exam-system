import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis,
  YAxis } from "recharts";
import { ErrorBox, fmtDate, Loading, PageHeader, Stat, StatusBadge, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";

/** "R. Lakshmi" -> "Lakshmi": skip initials so the greeting uses the real name. */
const firstName = (name) => (/administrator/i.test(name) ? "Admin" : name.split(" ").find((p) => p.replace(".", "").length > 1) || name);

const COLORS = ["#9f1239", "#15803d", "#d97706", "#b91c1c", "#c2410c", "#4d7c0f"];
const STATUS_COLORS = { draft: "#a8a29e", under_review: "#d97706", approved: "#15803d", rejected: "#b91c1c" };

function ChartCard({ title, children, height = 240 }) {
  return (
    <div className="card">
      <div className="card-head"><h3>{title}</h3></div>
      <div className="card-body" style={{ height }}>{children}</div>
    </div>
  );
}

function SimpleBar({ data, x = "label", y = "count", color = "#9f1239" }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ left: -18, right: 8 }}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
        <XAxis dataKey={x} tick={{ fontSize: 12 }} interval={0} />
        <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
        <Tooltip />
        <Bar dataKey={y} fill={color} radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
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
        {user.role === "faculty" && <Link className="btn btn-ai" to="/papers/generate">✦ Generate question paper</Link>}
      </PageHeader>
      <div className="grid g4">
        <Stat label="Question bank" value={qb.total} note={`${qb.drafts} draft(s) awaiting review`} />
        <Stat label="Papers under review" value={statusMap.under_review || 0} note={`${statusMap.approved || 0} approved`} />
        <Stat label="Scripts to evaluate" value={data.pending_evaluations} note="Online test answers" />
        <Stat label="Syllabus coverage" value={cov.total_units ? `${Math.round(cov.covered_units * 100 / cov.total_units)}%` : "–"}
          note={`${cov.covered_units}/${cov.total_units} units in approved papers`} />
      </div>

      <div className="grid g3 mt">
        <ChartCard title="Question papers by status">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={data.papers_by_status.filter((s) => s.count)} dataKey="count" nameKey="status" innerRadius={50}
                outerRadius={80} paddingAngle={2} label={({ status, count }) => `${status.replace("_", " ")} (${count})`}>
                {data.papers_by_status.filter((s) => s.count).map((s) => <Cell key={s.status} fill={STATUS_COLORS[s.status]} />)}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Questions by difficulty"><SimpleBar data={qb.by_difficulty} color="#d97706" /></ChartCard>
        <ChartCard title="Questions by Bloom's level"><SimpleBar data={qb.by_bloom} color="#4d7c0f" /></ChartCard>
      </div>

      <div className="grid g2 mt">
        <ChartCard title="Question bank by unit"><SimpleBar data={qb.by_unit} /></ChartCard>
        {user.role === "admin" ? (
          <ChartCard title="System activity (last 14 days)">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.activity} margin={{ left: -18, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => d.slice(5)} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Line type="monotone" dataKey="count" stroke="#9f1239" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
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
          <ChartCard title="Users by role" height={220}><SimpleBar data={data.users_by_role} color="#c2410c" /></ChartCard>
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
        <ChartCard title="My Course Outcome performance (%)">
          {perf.co_wise.length ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={perf.co_wise} margin={{ left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
                <XAxis dataKey="co_code" /><YAxis domain={[0, 100]} /><Tooltip />
                <Bar dataKey="average_percent" radius={[4, 4, 0, 0]}>
                  {perf.co_wise.map((c, i) => <Cell key={i} fill={c.average_percent >= 60 ? COLORS[1] : COLORS[2]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="empty">Results will appear after faculty release them.</div>}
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
