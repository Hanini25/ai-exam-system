import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { Btn, Empty, Field, fmtDate, Loading, Modal, PageHeader, StatusBadge, useAction, useConfirm, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";

const toLocalInput = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

/** Module 13 (faculty side): schedule timed online tests and practice tests. */
export default function Tests() {
  const { user } = useAuth();
  const canEdit = user.role !== "reviewer";
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const { data, loading, reload } = useFetch(subjectId ? `/tests?subject_id=${subjectId}` : null);
  const [creating, setCreating] = useState(false);
  const [busy, run] = useAction();
  const confirm = useConfirm();

  const patch = (t, body, msg) => run(`p${t.id}`, () => api.put(`/tests/${t.id}`, body), msg).then((ok) => ok && reload());

  return (
    <>
      <PageHeader title="Online tests" sub="Timed tests from approved papers or question pools, with server-side auto-submit and instant MCQ grading">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={setSubjectId} />
        {canEdit && <button className="btn btn-primary" onClick={() => setCreating(true)}>+ Schedule test</button>}
      </PageHeader>
      <div className="card">
        {loading ? <Loading /> : !data?.length ? <Empty title="No tests for this subject yet" /> : (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Test</th><th>Window</th><th>Duration</th><th>State</th><th>Attempts</th><th>To evaluate</th><th>Results</th><th /></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id}>
                <td><b>{t.title}</b>{t.is_practice && <span className="badge b-purple" style={{ marginLeft: 6 }}>Practice</span>}
                  {!t.published && <span className="badge" style={{ marginLeft: 6 }}>Unpublished</span>}
                  <div className="small muted">{t.paper_label || `${t.question_count} pooled questions`} · {t.max_marks} marks</div></td>
                <td className="small">{t.is_practice ? "Any time" : <>{fmtDate(t.start_time)}<br />to {fmtDate(t.end_time)}</>}</td>
                <td>{t.duration_minutes} min</td>
                <td><StatusBadge status={t.state} /></td>
                <td>{t.submitted}/{t.attempts}</td>
                <td>{t.pending_evaluation ? <span className="badge b-amber">{t.pending_evaluation}</span> : "–"}</td>
                <td>{t.results_released ? <span className="badge b-green">Released</span> : <span className="badge">Hidden</span>}</td>
                <td className="nowrap">
                  <Link className="btn btn-xs" to={`/evaluation/${t.id}`}>Evaluate</Link>{" "}
                  {canEdit && <>
                    <button className="btn btn-xs" onClick={() => patch(t, { results_released: !t.results_released }, t.results_released ? "Results hidden" : "Results released to students")}>
                      {t.results_released ? "Hide results" : "Release results"}</button>{" "}
                    <button className="btn btn-xs" onClick={() => patch(t, { published: !t.published }, "Updated")}>{t.published ? "Unpublish" : "Publish"}</button>{" "}
                    {t.attempts === 0 && <button className="btn btn-xs btn-danger" onClick={async () => {
                      if (await confirm({ message: `Delete "${t.title}"?`, danger: true })) if (await run("d", () => api.delete(`/tests/${t.id}`), "Deleted")) reload();
                    }}>Delete</button>}
                  </>}
                </td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </div>
      {creating && <CreateTest subjectId={subjectId} busy={busy === "create"} onClose={() => setCreating(false)}
        onCreate={async (body) => { if (await run("create", () => api.post("/tests", body), "Test scheduled")) { setCreating(false); reload(); } }} />}
    </>
  );
}

function CreateTest({ subjectId, onClose, onCreate, busy }) {
  const now = new Date();
  const [f, setF] = useState({ title: "", source: "paper", paper_id: "", question_ids: [], is_practice: false, randomise: true,
    start_time: toLocalInput(new Date(now.getTime() + 3600e3)), end_time: toLocalInput(new Date(now.getTime() + 3 * 3600e3)), duration_minutes: 60 });
  const [papers, setPapers] = useState([]);
  const [pool, setPool] = useState([]);
  useEffect(() => {
    api.get(`/papers-for-subject/${subjectId}`).then((r) => { setPapers(r.data); if (r.data[0]) setF((x) => ({ ...x, paper_id: r.data[0].id })); });
    api.get(`/questions?subject_id=${subjectId}&status=approved&size=200`).then((r) => setPool(r.data.items));
  }, [subjectId]);

  const submit = () => onCreate({
    title: f.title, subject_id: subjectId, paper_id: f.source === "paper" ? Number(f.paper_id) || null : null,
    question_ids: f.source === "pool" ? f.question_ids : [], is_practice: f.is_practice, randomise: f.randomise,
    duration_minutes: Number(f.duration_minutes), published: true,
    start_time: f.is_practice ? null : new Date(f.start_time).toISOString(), end_time: f.is_practice ? null : new Date(f.end_time).toISOString(),
  });

  return (
    <Modal size="lg" title="Schedule online test" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><Btn className="btn-primary" busy={busy} disabled={!f.title} onClick={submit}>Create test</Btn></>}>
      <div className="form-grid">
        <Field label="Title" className="full"><input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="Questions from">
          <select className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>
            <option value="paper">An approved question paper</option><option value="pool">Selected bank questions (pool)</option>
          </select>
        </Field>
        {f.source === "paper" ? (
          <Field label="Approved paper">
            <select className="input" value={f.paper_id} onChange={(e) => setF({ ...f, paper_id: e.target.value })}>
              {!papers.length && <option value="">No approved papers</option>}
              {papers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </Field>
        ) : <div className="field"><label>Selected</label><div className="input" style={{ display: "flex", alignItems: "center" }}>{f.question_ids.length} question(s)</div></div>}
        <label className="check"><input type="checkbox" checked={f.is_practice} onChange={(e) => setF({ ...f, is_practice: e.target.checked })} /> Practice test (no time window, instant results)</label>
        <label className="check"><input type="checkbox" checked={f.randomise} onChange={(e) => setF({ ...f, randomise: e.target.checked })} /> Randomise question & option order per student</label>
        {!f.is_practice && <>
          <Field label="Opens at"><input className="input" type="datetime-local" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></Field>
          <Field label="Closes at"><input className="input" type="datetime-local" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} /></Field>
        </>}
        <Field label="Duration per student (minutes)" hint="Server auto-submits when time is up">
          <input className="input" type="number" value={f.duration_minutes} onChange={(e) => setF({ ...f, duration_minutes: e.target.value })} /></Field>
      </div>
      {f.source === "pool" && (
        <div className="card mt" style={{ maxHeight: 280, overflowY: "auto" }}>
          {pool.map((q) => (
            <label key={q.id} className="check" style={{ padding: "8px 12px", borderBottom: "1px solid var(--border)", display: "flex" }}>
              <input type="checkbox" checked={f.question_ids.includes(q.id)} onChange={(e) =>
                setF({ ...f, question_ids: e.target.checked ? [...f.question_ids, q.id] : f.question_ids.filter((x) => x !== q.id) })} />
              <span className="small"><span className="badge">{q.type} · {q.marks}m · U{q.unit_no}</span> {q.text}</span>
            </label>
          ))}
        </div>
      )}
    </Modal>
  );
}
