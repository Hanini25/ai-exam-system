import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Empty, Loading, PageHeader, useFetch } from "../../components/ui";

/** Staff: badges earned by each student; click a student to open their progress page. */
export default function ClassProgress() {
  const nav = useNavigate();
  const { data, loading } = useFetch("/progress/class");
  const [q, setQ] = useState("");
  if (loading) return <Loading />;
  const rows = (data || []).filter((r) => `${r.name} ${r.register_no}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <PageHeader title="Student progress" sub="Badges and progress of every student. Click a student to see the full report.">
        <input className="input" style={{ width: 260 }} placeholder="Search name or register no." value={q} onChange={(e) => setQ(e.target.value)} />
      </PageHeader>
      <div className="card">
        {rows.length ? (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Register no.</th><th>Name</th><th>Badges</th><th /></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id} className="clickable" onClick={() => nav(`/progress/students/${r.id}`)}>
                <td className="nowrap">{r.register_no || "-"}</td>
                <td className="bold">{r.name}</td>
                <td>{r.badge_count ? <span style={{ fontSize: 18, letterSpacing: 2 }}>{r.badges.join("")}</span> : <span className="muted small">No badges yet</span>}</td>
                <td className="small link">View →</td>
              </tr>))}
            </tbody></table></div>
        ) : <Empty title="No students found" />}
      </div>
    </>
  );
}
