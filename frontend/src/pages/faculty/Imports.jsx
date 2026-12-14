import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { AI_NOTE, Btn, Empty, Field, fmtDate, Loading, PageHeader, useConfirm, useFetch, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

const TYPES = [["mcq", "MCQ"], ["short", "Short"], ["long", "Long"], ["fill", "Fill-in"]];
const BLOOMS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"];
const DIFFS = ["Easy", "Medium", "Hard"];

/** New feature: import a previous-year question paper → AI splits & tags → add chosen questions to the bank. */
export default function Imports() {
  const { id } = useParams();
  return id ? <ImportReview id={Number(id)} /> : <ImportHome />;
}

function ImportHome() {
  const nav = useNavigate();
  const toast = useToast();
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const [files, setFiles] = useState([]);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const { data: list, loading, reload } = useFetch(subjectId ? `/imports?subject_id=${subjectId}` : null, [subjectId]);

  async function upload() {
    const fd = new FormData();
    fd.append("subject_id", subjectId);
    fd.append("title", title);
    fd.append("text", text);
    files.forEach((f) => fd.append("files", f));
    setBusy(true);
    try {
      const r = await api.post("/imports", fd, { timeout: 600000 });
      toast.success(`Found ${r.data.question_count} questions (${r.data.method})`);
      nav(`/imports/${r.data.id}`);
    } catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(false); reload(); }
  }

  return (
    <>
      <PageHeader title="Import old question papers"
        sub="Upload a previous-year paper. AI splits it into questions, tags unit, CO, Bloom level and marks, and flags questions already in your bank.">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={setSubjectId} />
      </PageHeader>
      <div className="grid g2" style={{ alignItems: "start" }}>
        <div className="card card-pad stack">
          <h3>1. Upload the paper</h3>
          <Field label="Title (optional)" hint="For example: April 2024 End Semester">
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="April 2024 End Semester" />
          </Field>
          <label className="dropzone" style={{ cursor: "pointer" }}>
            <input type="file" multiple hidden accept=".pdf,.docx,.txt,.jpg,.jpeg,.png,.webp"
              onChange={(e) => setFiles([...e.target.files])} />
            {files.length ? (
              <div className="stack-s center">{files.map((f) => <div key={f.name}><Icon n="file" /> {f.name} <span className="muted small">({Math.round(f.size / 1024)} KB)</span></div>)}
                <span className="small link">Choose other files</span></div>
            ) : (
              <div className="center"><Icon n="import" style={{ width: 34, height: 34, color: "var(--primary)" }} /><b>Choose PDF, Word, text or photos</b>
                <div className="small muted">Photos of printed papers need Gemini or a vision model in Ollama</div></div>
            )}
          </label>
          <details>
            <summary className="link small">…or paste the text of the paper</summary>
            <textarea className="input mt-s" rows={8} value={text} onChange={(e) => setText(e.target.value)}
              placeholder={"PART A\n1. Which keyword defines a function? (a) func (b) def (c) define (d) lambda\n2. Define a list. (2 marks)"} />
          </details>
          <div className="ai-note"><Icon n="ai" /> <span>{AI_NOTE}</span></div>
          <Btn className="btn-ai" busy={busy} disabled={!subjectId || (!files.length && !text.trim())} onClick={upload}>
            {busy ? "Reading the paper… (local AI can take a minute)" : <><Icon n="ai" /> Read questions with AI</>}</Btn>
        </div>
        <div className="card">
          <div className="card-head"><h3>Imported papers</h3></div>
          {loading ? <Loading /> : list?.length ? (
            <div className="table-wrap"><table className="table">
              <thead><tr><th>Paper</th><th>Questions</th><th>Added</th><th>Date</th></tr></thead>
              <tbody>{list.map((p) => (
                <tr key={p.id} className="clickable" onClick={() => nav(`/imports/${p.id}`)}>
                  <td className="bold">{p.title}{p.duplicates > 0 && <span className="badge b-amber" style={{ marginLeft: 6 }}>{p.duplicates} already in bank</span>}</td>
                  <td>{p.question_count}</td>
                  <td>{p.saved_count ? <span className="badge b-green">{p.saved_count} added</span> : <span className="badge">Not yet</span>}</td>
                  <td className="small muted">{fmtDate(p.created_at, false)}</td>
                </tr>))}
              </tbody></table></div>
          ) : <Empty title="No papers imported yet">Upload last year's paper to fill your question bank quickly.</Empty>}
        </div>
      </div>
    </>
  );
}

function ImportReview({ id }) {
  const nav = useNavigate();
  const toast = useToast();
  const confirm = useConfirm();
  const { data, setData, loading, error } = useFetch(`/imports/${id}`);
  const [qs, setQs] = useState([]);
  const [meta, setMeta] = useState({ units: [], cos: [] });
  const [busy, setBusy] = useState(null);
  const [dirty, setDirty] = useState(false);

  useEffect(() => { if (data) { setQs(data.questions); setDirty(false); } }, [data]);
  useEffect(() => {
    if (!data) return;
    api.get(`/subjects/${data.subject_id}`)
      .then((r) => setMeta({ units: r.data.units, cos: r.data.course_outcomes })).catch(() => {});
  }, [data?.subject_id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading) return <Loading />;
  if (error) return <div className="alert alert-danger">{error}</div>;
  const upd = (i, patch) => { setQs((xs) => xs.map((q, k) => (k === i ? { ...q, ...patch } : q))); setDirty(true); };
  const selected = qs.filter((q) => q.selected && !q.saved_id).length;

  async function saveEdits() {
    const r = await api.put(`/imports/${id}`, { questions: qs });
    setData(r.data);
    return r.data;
  }
  async function addToBank() {
    setBusy("save");
    try {
      if (dirty) await saveEdits();
      const r = await api.post(`/imports/${id}/save`);
      setData(r.data.import);
      toast.success(`${r.data.created.length} question(s) added to the bank as drafts`);
      if (r.data.skipped.length) toast.error(`Skipped: ${r.data.skipped.map((s) => `Q${s.no} (${s.reason})`).join(", ")}`);
    } catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(null); }
  }
  async function remove() {
    if (!(await confirm({ title: "Delete this import", danger: true, confirmText: "Delete",
      message: "The extracted list is deleted. Questions already added to the bank stay there." }))) return;
    await api.delete(`/imports/${id}`);
    nav("/imports");
  }

  return (
    <>
      <PageHeader title={data.title} crumb="Import old papers" sub={`${data.subject} · ${qs.length} questions found`}>
        <button className="btn btn-danger" onClick={remove}>Delete</button>
        {dirty && <Btn busy={busy === "edit"} onClick={async () => { setBusy("edit"); try { await saveEdits(); toast.success("Saved"); } catch (e) { toast.error(errMsg(e)); } setBusy(null); }}>Save changes</Btn>}
        <Btn className="btn-primary" busy={busy === "save"} disabled={!selected} onClick={addToBank}>
          ＋ Add {selected} to question bank</Btn>
      </PageHeader>
      <div className="ai-note mb"><Icon n="ai" /> Check each question: the AI may mis-read text or pick the wrong unit/CO. Questions marked “already in bank” are unticked. MCQs need the correct option before they can be added.</div>
      <div className="card">
        <div className="section-title">
          <label className="check"><input type="checkbox" checked={qs.length > 0 && qs.every((q) => q.selected || q.saved_id)}
            onChange={(e) => { setQs(qs.map((q) => ({ ...q, selected: q.saved_id ? q.selected : e.target.checked }))); setDirty(true); }} /> Select all</label>
          <span className="small muted">{selected} selected</span>
        </div>
        {qs.map((q, i) => {
          const dup = (q.matches || []).find((m) => m.level === "duplicate");
          const sim = !dup && (q.matches || [])[0];
          return (
            <div key={i} className={`imp-q ${dup ? "dup" : ""}`}>
              <input type="checkbox" disabled={!!q.saved_id} checked={!!q.selected} onChange={(e) => upd(i, { selected: e.target.checked })} />
              <div className="stack-s">
                <div className="row between">
                  <b>Q{q.no}</b>
                  <span className="row">
                    {q.saved_id && <span className="badge b-green"><Icon n="check" /> In bank (#{q.saved_id})</span>}
                    {dup && <span className="badge b-amber" title={dup.text}>Already in bank · {Math.round(dup.score * 100)}%</span>}
                    {sim && <span className="badge b-cyan" title={sim.text}>Similar to bank Q#{sim.id} · {Math.round(sim.score * 100)}%</span>}
                  </span>
                </div>
                <textarea className="input" rows={2} disabled={!!q.saved_id} value={q.text} onChange={(e) => upd(i, { text: e.target.value })} />
                {q.type === "mcq" && (
                  <div className="stack-s">
                    {(q.options || []).map((o, k) => (
                      <label key={k} className="row small" style={{ flexWrap: "nowrap" }}>
                        <input type="radio" name={`c${i}`} disabled={!!q.saved_id} checked={q.correct_option === k} onChange={() => upd(i, { correct_option: k })} />
                        <span className="muted">{String.fromCharCode(65 + k)}.</span>
                        <input className="input input-sm" disabled={!!q.saved_id} value={o}
                          onChange={(e) => upd(i, { options: q.options.map((x, j) => (j === k ? e.target.value : x)) })} />
                      </label>
                    ))}
                    {q.correct_option == null && !q.saved_id && <span className="error-text">Choose the correct option</span>}
                  </div>
                )}
                <div className="row small">
                  <select className="input input-sm" disabled={!!q.saved_id} value={q.type}
                    onChange={(e) => upd(i, { type: e.target.value, ...(e.target.value === "mcq" && !q.options ? { options: ["", "", "", ""] } : {}) })}>
                    {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                  <input className="input input-sm" type="number" min={1} max={100} style={{ width: 70 }} disabled={!!q.saved_id} value={q.marks || ""}
                    onChange={(e) => upd(i, { marks: Number(e.target.value) })} title="Marks" />
                  <select className="input input-sm" disabled={!!q.saved_id} value={q.unit_no || ""} onChange={(e) => upd(i, { unit_no: Number(e.target.value) || null })}>
                    <option value="">Unit?</option>{meta.units.map((u) => <option key={u.id} value={u.unit_no}>Unit {u.unit_no}: {u.title.slice(0, 30)}</option>)}</select>
                  <select className="input input-sm" disabled={!!q.saved_id} value={q.co_code || ""} onChange={(e) => upd(i, { co_code: e.target.value || null })}>
                    <option value="">CO?</option>{meta.cos.map((c) => <option key={c.id} value={c.co_code}>{c.co_code}</option>)}</select>
                  <select className="input input-sm" disabled={!!q.saved_id} value={q.bloom_level} onChange={(e) => upd(i, { bloom_level: e.target.value })}>
                    {BLOOMS.map((b) => <option key={b}>{b}</option>)}</select>
                  <select className="input input-sm" disabled={!!q.saved_id} value={q.difficulty} onChange={(e) => upd(i, { difficulty: e.target.value })}>
                    {DIFFS.map((b) => <option key={b}>{b}</option>)}</select>
                </div>
              </div>
            </div>
          );
        })}
        {!qs.length && <Empty title="No questions" />}
      </div>
    </>
  );
}
