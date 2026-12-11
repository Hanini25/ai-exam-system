import { Link } from "react-router-dom";
import { Empty, fmtDate, Loading, PageHeader, StatusBadge, useFetch } from "../../components/ui";

export default function MyTests() {
  const { data, loading } = useFetch("/student/tests");
  return (
    <>
      <PageHeader title="My tests" sub="Timed tests are submitted automatically when the time is over. Your answers are saved every 30 seconds." />
      <div className="card">
        {loading ? <Loading /> : !data?.length ? <Empty title="No tests published yet" /> : (
          <table className="table">
            <thead><tr><th>Test</th><th>Subject</th><th>Window</th><th>Duration</th><th>Status</th><th /></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id}>
                <td className="bold">{t.title}{t.is_practice && <span className="badge b-purple" style={{ marginLeft: 6 }}>Practice</span>}
                  <div className="small muted">{t.question_count} questions</div></td>
                <td className="small">{t.subject}</td>
                <td className="small">{t.is_practice ? "Any time" : <>{fmtDate(t.start_time)} –<br />{fmtDate(t.end_time)}</>}</td>
                <td>{t.duration_minutes} min</td>
                <td>{t.submitted ? <StatusBadge status={t.attempt_status} /> : <StatusBadge status={t.state} />}</td>
                <td>
                  {t.submitted ? <Link className="btn btn-xs" to="/my/results">View result</Link>
                    : t.state === "open" ? <Link className="btn btn-primary btn-xs" to={`/my/tests/${t.id}`}>{t.attempt_status ? "Resume" : "Start"}</Link>
                      : <span className="muted small">{t.state === "upcoming" ? "Not yet open" : "Closed"}</span>}
                </td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </div>
    </>
  );
}
