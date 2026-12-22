import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api from "../../api/client";
import QuestionEditor from "../../components/QuestionEditor";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { Btn, Empty, Loading, Modal, PageHeader, Pagination, QuestionMeta, QuestionText, useAction, useConfirm, useFetch,
  useToast } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

/** Module 3: question bank with filters, search, bulk approve, duplicate scan and CSV/Excel import. */
export default function QuestionBank() {
  const { user } = useAuth();
  const canEdit = user.role === "admin" || user.role === "faculty";
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const [params, setParams] = useSearchParams();
  const [subject, setSubject] = useState(null);
  const [f, setF] = useState({ unit_id: "", co_id: "", difficulty: "", bloom_level: "", type: "", status: "", source: "", search: "" });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState([]);
  const [editor, setEditor] = useState(params.get("open") ? Number(params.get("open")) : null);
  const [importOpen, setImportOpen] = useState(false);
  const [dupOpen, setDupOpen] = useState(false);
  const [busy, run] = useAction();
  const confirm = useConfirm();
  const toast = useToast();

  useEffect(() => {
    if (subjectId) api.get(`/subjects/${subjectId}`).then((r) => setSubject(r.data));
  }, [subjectId]);

  const qs = new URLSearchParams({ subject_id: subjectId || 0, page, size: 15,
    ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)) });
  const { data, loading, reload } = useFetch(subjectId ? `/questions?${qs}` : null);
  const set = (k, v) => { setF({ ...f, [k]: v }); setPage(1); };

  async function deleteSelected() {
    if (!(await confirm({ title: `Delete ${selected.length} question(s)?`, danger: true, confirmText: "Delete",
      message: "Questions used in a question paper are kept. This cannot be undone." }))) return;
    const r = await run("delsel", () => api.post("/questions/bulk-delete", { ids: selected }));
    if (r) {
      const s = r.data.skipped.length ? ` (${r.data.skipped.length} kept: used in a paper)` : "";
      toast.success(`${r.data.deleted.length} question(s) deleted${s}`);
      setSelected([]);
      reload();
    }
  }

  async function approveSelected() {
    const r = await run("approve", () => api.post("/questions/approve", { ids: selected }));
    if (r) {
      const s = r.data.skipped.length ? ` (${r.data.skipped.length} skipped: no CO)` : "";
      toast.success(`${r.data.approved.length} question(s) approved${s}`);
      setSelected([]);
      reload();
    }
  }

  async function remove(q) {
    if (await confirm({ message: "Delete this question permanently?", danger: true, confirmText: "Delete" }))
      if (await run("del", () => api.delete(`/questions/${q.id}`), "Question deleted")) reload();
  }

  return (
    <>
      <PageHeader title="Question bank" sub="Subject-wise reusable questions with CO, Bloom's level, difficulty and answer keys">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={(id) => { setSubjectId(id); setPage(1); setSelected([]); }} />
        {canEdit && <>
          <button className="btn" onClick={() => setDupOpen(true)}><Icon n="search" /> Duplicate scan</button>
          <button className="btn" onClick={() => setImportOpen(true)}><Icon n="upload" /> Import</button>
          <button className="btn btn-primary" onClick={() => setEditor("new")} disabled={!subject}>+ New question</button>
        </>}
      </PageHeader>

      <div className="card">
        <div className="card-head">
          <div className="filters">
            <input className="input" style={{ width: 220 }} placeholder="Search text…" value={f.search} onChange={(e) => set("search", e.target.value)} />
            <select className="input" value={f.unit_id} onChange={(e) => set("unit_id", e.target.value)}>
              <option value="">All units</option>
              {subject?.units.map((u) => <option key={u.id} value={u.id}>Unit {u.unit_no}</option>)}
            </select>
            <select className="input" value={f.co_id} onChange={(e) => set("co_id", e.target.value)}>
              <option value="">All COs</option>
              {subject?.course_outcomes.map((c) => <option key={c.id} value={c.id}>{c.co_code}</option>)}
            </select>
            <select className="input" value={f.type} onChange={(e) => set("type", e.target.value)}>
              <option value="">All types</option><option value="mcq">MCQ</option><option value="short">Short</option>
              <option value="long">Long</option><option value="fill">Fill-in</option>
            </select>
            <select className="input" value={f.difficulty} onChange={(e) => set("difficulty", e.target.value)}>
              <option value="">All difficulty</option>{["Easy", "Medium", "Hard"].map((d) => <option key={d}>{d}</option>)}
            </select>
            <select className="input" value={f.bloom_level} onChange={(e) => set("bloom_level", e.target.value)}>
              <option value="">All Bloom's</option>{["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"].map((d) => <option key={d}>{d}</option>)}
            </select>
            <select className="input" value={f.status} onChange={(e) => set("status", e.target.value)}>
              <option value="">Any status</option><option value="draft">Draft</option><option value="approved">Approved</option>
            </select>
            <select className="input" value={f.source} onChange={(e) => set("source", e.target.value)}>
              <option value="">Any source</option><option value="AI">AI</option><option value="manual">Manual</option><option value="import">Import</option>
            </select>
          </div>
          {canEdit && selected.length > 0 && (
            <div className="row">
              <Btn className="btn-success btn-sm" busy={busy === "approve"} onClick={approveSelected}>Approve {selected.length} selected</Btn>
              <Btn className="btn-danger btn-sm" busy={busy === "delsel"} onClick={deleteSelected}><Icon n="trash" /> Delete {selected.length} selected</Btn>
            </div>
          )}
        </div>
        {loading ? <Loading /> : !data?.items.length ? <Empty title="No questions match these filters" /> : (
          <div className="q-list">
            {data.items.map((q) => (
              <div key={q.id} className="q-item">
                <div className="q-no">
                  {canEdit && <input type="checkbox" checked={selected.includes(q.id)}
                    onChange={(e) => setSelected(e.target.checked ? [...selected, q.id] : selected.filter((x) => x !== q.id))} />}
                  <div className="small muted">#{q.id}</div>
                </div>
                <div>
                  <QuestionText q={q} showAnswer />
                  <QuestionMeta q={q} />
                </div>
                <div className="q-actions">
                  <button className="btn btn-xs" onClick={() => setEditor(q.id)}>{canEdit ? "Open" : "View"}</button>
                  {canEdit && <button className="btn btn-xs" onClick={async () => {
                    if (await run("dup", () => api.post(`/questions/${q.id}/duplicate`), "Copy created as draft")) reload();
                  }}>Duplicate</button>}
                  {canEdit && <button className="btn btn-xs btn-danger" onClick={() => remove(q)}>Delete</button>}
                </div>
              </div>
            ))}
          </div>
        )}
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
      </div>

      {editor && subject && (
        <QuestionEditor subject={subject} questionId={editor === "new" ? null : editor} readOnly={!canEdit}
          onClose={() => { setEditor(null); if (params.get("open")) setParams({}); }} onSaved={() => reload()} />
      )}
      {importOpen && subject && <ImportModal subject={subject} onClose={() => setImportOpen(false)} onDone={reload} />}
      {dupOpen && subject && <DuplicateScan subjectId={subject.id} onClose={() => setDupOpen(false)} />}
    </>
  );
}

function ImportModal({ subject, onClose, onDone }) {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, run] = useAction();
  const template = "unit_no,topic,text,type,marks,difficulty,bloom_level,co_code,options,correct_option\n" +
    "1,Features of Python,What is Python?,short,2,Easy,Remember,CO1,,\n" +
    "1,Operators and expressions,Which operator gives the remainder?,mcq,1,Easy,Remember,CO1,/|//|%|**,c\n";
  async function upload() {
    const fd = new FormData();
    fd.append("subject_id", subject.id);
    fd.append("file", file);
    const r = await run("up", () => api.post("/questions/import", fd));
    if (r) {
      setResult(r.data);
      onDone();
    }
  }
  return (
    <Modal title="Bulk import questions" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Close</button><Btn className="btn-primary" busy={busy === "up"} disabled={!file} onClick={upload}>Import</Btn></>}>
      <div className="stack">
        <p>Upload a CSV or Excel (.xlsx) file. Imported questions are saved as <b>drafts</b> for review.</p>
        <a href={`data:text/csv;charset=utf-8,${encodeURIComponent(template)}`} download="question_import_template.csv"><Icon n="download" /> Download CSV template</a>
        <div className="small muted">MCQ options are separated with <code>|</code>; correct_option is a letter (a–d) or index (0–3).</div>
        <input type="file" accept=".csv,.xlsx" onChange={(e) => setFile(e.target.files[0])} />
        {result && (
          <div className={`alert ${result.errors.length ? "alert-warn" : "alert-success"}`}>
            {result.created} question(s) imported.
            {result.errors.length > 0 && <ul className="list-plain">{result.errors.slice(0, 10).map((e) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>}
          </div>
        )}
      </div>
    </Modal>
  );
}

function DuplicateScan({ subjectId, onClose }) {
  const { data, loading } = useFetch(`/subjects/${subjectId}/duplicates`);
  return (
    <Modal size="lg" title="Duplicate & reworded question scan" onClose={onClose}>
      {loading ? <Loading text="Comparing every question (semantic similarity)…" /> : !data?.length ? (
        <div className="alert alert-success">No duplicate or similar pairs found in this subject.</div>
      ) : (
        <table className="table">
          <thead><tr><th>Similarity</th><th>Question A</th><th>Question B</th></tr></thead>
          <tbody>{data.map((p, i) => (
            <tr key={i}><td><span className={`badge ${p.level === "duplicate" ? "b-red" : "b-amber"}`}>{p.level} {Math.round(p.score * 100)}%</span></td>
              <td className="small"><b>#{p.a}</b> {p.a_text}</td><td className="small"><b>#{p.b}</b> {p.b_text}</td></tr>
          ))}</tbody>
        </table>
      )}
    </Modal>
  );
}
