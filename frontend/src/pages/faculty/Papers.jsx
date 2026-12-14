import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Empty, fmtDate, Loading, PageHeader, StatusBadge, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

export default function Papers() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "";
  const { data, loading } = useFetch(`/papers${status ? `?status=${status}` : ""}`);
  const rows = (data || []).filter((p) => user.role !== "faculty" || p.created_by_id === user.id || p.status === "approved");

  return (
    <>
      <PageHeader title={status === "under_review" ? "Pending reviews" : "Question papers"}
        sub="Draft → Under review → Approved (QR-verified) · Rejected papers return to the setter">
        {(user.role === "faculty" || user.role === "admin") && <Link className="btn btn-ai" to="/papers/generate"><Icon n="ai" /> Generate paper</Link>}
      </PageHeader>
      <div className="card">
        <div className="card-head">
          <div className="chip-select">
            {[["", "All"], ["draft", "Draft"], ["under_review", "Under review"], ["approved", "Approved"], ["rejected", "Rejected"]].map(([k, l]) => (
              <button key={k} className={`chip ${status === k ? "on" : ""}`} onClick={() => setParams(k ? { status: k } : {})}>{l}</button>
            ))}
          </div>
        </div>
        {loading ? <Loading /> : !rows.length ? <Empty title="No question papers here" /> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Examination</th><th>Subject</th><th>Set</th><th>Blueprint</th><th>Status</th><th>Version</th><th>Setter</th><th>Created</th></tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id} className="clickable" onClick={() => nav(`/papers/${p.id}`)}>
                    <td className="bold">{p.exam_name}{p.released && <span className="badge b-cyan" style={{ marginLeft: 6 }}>Released</span>}</td>
                    <td>{p.subject_code}</td>
                    <td>{p.set_label}{p.group_code && <span className="small muted"> (multi-set)</span>}</td>
                    <td className="small">{p.template_name}</td>
                    <td><StatusBadge status={p.status} /></td>
                    <td>v{p.version}</td>
                    <td className="small">{p.created_by}</td>
                    <td className="small muted">{fmtDate(p.created_at, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
