import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import api from "../../api/client";
import { Btn, Empty, fmtDate, Loading, Modal, PageHeader, StatusBadge, useAction, useConfirm, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

export default function Papers() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "";
  const { data, loading, reload } = useFetch(`/papers${status ? `?status=${status}` : ""}`);
  const rows = (data || []).filter((p) => user.role !== "faculty" || p.created_by_id === user.id || p.status === "approved");
  const confirm = useConfirm();
  const [busy, run] = useAction();
  const [picked, setPicked] = useState([]);
  const [report, setReport] = useState(null);
  // same rules as the server: setter (own draft/rejected), HOD (any but approved), admin (all)
  const canDelete = (p) => user.role === "admin"
    || (user.role === "reviewer" && p.status !== "approved")
    || (user.role === "faculty" && p.created_by_id === user.id && ["draft", "rejected"].includes(p.status));
  const deletable = rows.filter(canDelete);
  const shown = picked.filter((id) => deletable.some((p) => p.id === id));
  const toggle = (id) => setPicked((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id]));

  async function removePapers(ids) {
    const names = rows.filter((p) => ids.includes(p.id)).map((p) => `${p.exam_name} (Set ${p.set_label})`);
    const approved = rows.filter((p) => ids.includes(p.id) && p.status === "approved").length;
    if (!(await confirm({
      title: ids.length > 1 ? `Delete ${ids.length} papers?` : "Delete this paper?", danger: true, confirmText: "Delete",
      message: `${names.slice(0, 6).join(", ")}${names.length > 6 ? ` and ${names.length - 6} more` : ""}. `
        + (approved ? `${approved} of them ${approved > 1 ? "are" : "is"} APPROVED (official). ` : "")
        + "This cannot be undone. Papers used by an online test are kept.",
    }))) return;
    const r = await run("del", () => api.post("/papers/bulk-delete", { ids }));
    if (!r) return;
    setPicked([]);
    reload();
    setReport(r.data);
  }

  return (
    <>
      <PageHeader title={status === "under_review" ? "Pending reviews" : "Question papers"}
        sub="Draft → Under review → Approved (QR-verified) · Rejected papers return to the setter">
        {shown.length > 0 && (
          <Btn className="btn-danger" busy={busy === "del"} onClick={() => removePapers(shown)}>
            <Icon n="trash" /> Delete {shown.length} selected</Btn>
        )}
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
              <thead><tr>
                {deletable.length > 0 && <th style={{ width: 36 }}>
                  <input type="checkbox" aria-label="Select all papers you can delete"
                    checked={shown.length > 0 && shown.length === deletable.length}
                    onChange={(e) => setPicked(e.target.checked ? deletable.map((p) => p.id) : [])} /></th>}
                <th>Examination</th><th>Subject</th><th>Set</th><th>Blueprint</th><th>Status</th><th>Version</th><th>Setter</th><th>Created</th>{deletable.length > 0 && <th />}</tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id} className={`clickable ${shown.includes(p.id) ? "row-picked" : ""}`} onClick={() => nav(`/papers/${p.id}`)}>
                    {deletable.length > 0 && <td onClick={(e) => e.stopPropagation()}>
                      {canDelete(p) && <input type="checkbox" aria-label={`Select ${p.exam_name} set ${p.set_label}`}
                        checked={shown.includes(p.id)} onChange={() => toggle(p.id)} />}</td>}
                    <td className="bold">{p.exam_name}{p.released && <span className="badge b-cyan" style={{ marginLeft: 6 }}>Released</span>}</td>
                    <td>{p.subject_code}</td>
                    <td>{p.set_label}{p.group_code && <span className="small muted"> (multi-set)</span>}</td>
                    <td className="small">{p.template_name}</td>
                    <td><StatusBadge status={p.status} /></td>
                    <td>v{p.version}</td>
                    <td className="small">{p.created_by}</td>
                    <td className="small muted">{fmtDate(p.created_at, false)}</td>
                    {deletable.length > 0 && <td onClick={(e) => e.stopPropagation()}>
                      {canDelete(p) && <button className="btn btn-ghost btn-xs" aria-label={`Delete ${p.exam_name} set ${p.set_label}`}
                        title="Delete" onClick={() => removePapers([p.id])}><Icon n="trash" /></button>}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {report && (
        <Modal title="Delete papers" onClose={() => setReport(null)} footer={<button className="btn btn-primary" onClick={() => setReport(null)}>OK</button>}>
          <div className="stack">
            <div className="alert alert-success"><Icon n="check" /><span>{report.deleted.length} paper(s) deleted.</span></div>
            {report.skipped.length > 0 && (<>
              <b>{report.skipped.length} kept:</b>
              <ul className="list-plain">{report.skipped.map((s) => <li key={s.id}><b>{s.paper || `Paper #${s.id}`}</b> – {s.reason}</li>)}</ul>
            </>)}
          </div>
        </Modal>
      )}
    </>
  );
}
