import { useState } from "react";
import { Empty, fmtDate, Loading, PageHeader, Pagination, useFetch } from "../../components/ui";

/** Module 9: audit log viewer with filters. */
export default function AuditLogs() {
  const [f, setF] = useState({ action: "", entity: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ page, size: 50, ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)) });
  const { data, loading } = useFetch(`/audit-logs?${params}`);
  const { data: actions } = useFetch("/audit-logs/actions");
  const set = (k, v) => { setF({ ...f, [k]: v }); setPage(1); };

  return (
    <>
      <PageHeader title="Audit logs" sub="Every login, generation, edit, approval, export and download is recorded" />
      <div className="card">
        <div className="card-head">
          <div className="filters">
            <select className="input" value={f.action} onChange={(e) => set("action", e.target.value)}>
              <option value="">All actions</option>
              {actions?.map((a) => <option key={a} value={a}>{a.replaceAll("_", " ")}</option>)}
            </select>
            <select className="input" value={f.entity} onChange={(e) => set("entity", e.target.value)}>
              <option value="">All entities</option>
              {["user", "paper", "question", "document", "test", "attempt", "answer", "subject", "settings", "chat"].map((x) =>
                <option key={x} value={x}>{x}</option>)}
            </select>
            <input className="input" type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} />
            <span className="muted">to</span>
            <input className="input" type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} />
          </div>
        </div>
        {loading ? <Loading /> : data?.items.length ? (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Time</th><th>User</th><th>Action</th><th>Entity</th><th>Details</th><th>IP</th></tr></thead>
              <tbody>
                {data.items.map((a) => (
                  <tr key={a.id}>
                    <td className="nowrap small">{fmtDate(a.timestamp)}</td>
                    <td>{a.user} <span className="small muted">({a.role})</span></td>
                    <td><span className={`badge ${a.action.includes("denied") || a.action.includes("failed") ? "b-red" : a.action.includes("approve") ? "b-green" : ""}`}>
                      {a.action.replaceAll("_", " ")}</span></td>
                    <td className="small">{a.entity}{a.entity_id ? ` #${a.entity_id}` : ""}</td>
                    <td className="small muted" style={{ maxWidth: 380, wordBreak: "break-word" }}>{a.details}</td>
                    <td className="small muted">{a.ip}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty title="No log entries" />}
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
      </div>
    </>
  );
}
