import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import { Btn, Empty, ErrorBox, Field, Loading, PageHeader, fmtDate, useAction, useConfirm, useFetch, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

const STATUS = {
  ai_checked: ["b-amber", "AI checked – verify"],
  needs_typing: ["b-red", "Type answers"],
  verified: ["b-green", "Verified"],
};
const Badge = ({ s }) => <span className={`badge ${STATUS[s]?.[0] || ""}`}>{STATUS[s]?.[1] || s}</span>;

/** Innovation feature: photograph a handwritten answer booklet → AI reads it and suggests marks
 *  against the approved answer key → faculty correct and confirm. */
export default function AnswerSheets() {
  const { id } = useParams();
  return id ? <SheetDetail id={id} /> : <SheetHome />;
}

function SheetHome() {
  const nav = useNavigate();
  const toast = useToast();
  const papers = useFetch("/scripts/papers");
  const [paperId, setPaperId] = useState(() => localStorage.getItem("aes_scriptPaper") || "");
  const list = useFetch(paperId ? `/scripts?paper_id=${paperId}` : null, [paperId]);
  const [f, setF] = useState({ register_no: "", student_name: "" });
  const [pages, setPages] = useState([]); // [{file, url}]
  const [busy, setBusy] = useState(false);
  const camRef = useRef();
  const galRef = useRef();

  useEffect(() => {
    if (papers.data?.length && !papers.data.some((p) => String(p.id) === String(paperId))) setPaperId(String(papers.data[0].id));
  }, [papers.data, paperId]);
  useEffect(() => { if (paperId) localStorage.setItem("aes_scriptPaper", paperId); }, [paperId]);
  useEffect(() => () => pages.forEach((p) => URL.revokeObjectURL(p.url)), []); // eslint-disable-line

  const paper = papers.data?.find((p) => String(p.id) === String(paperId));
  const addFiles = (files) => setPages((old) => [...old, ...[...files].filter((x) => x.type.startsWith("image/")).map((file) => ({ file, url: URL.createObjectURL(file) }))].slice(0, 10));
  const move = (i, d) => setPages((old) => { const a = [...old]; const j = i + d; if (j < 0 || j >= a.length) return a; [a[i], a[j]] = [a[j], a[i]]; return a; });

  async function check() {
    const fd = new FormData();
    fd.append("paper_id", paperId);
    fd.append("register_no", f.register_no);
    fd.append("student_name", f.student_name);
    pages.forEach((p, i) => fd.append("files", p.file, `page${i + 1}.jpg`));
    setBusy(true);
    try {
      const r = await api.post("/scripts", fd);
      if (r.data.status === "needs_typing") toast.error("The AI is busy right now – the photos are saved. You can type the answers or try reading again.");
      else toast.success(`AI suggested ${r.data.ai_total} / ${r.data.total_marks}. Please verify.`);
      nav(`/scripts/${r.data.id}`);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  if (papers.loading) return <Loading />;
  if (papers.error) return <ErrorBox error={papers.error} onRetry={papers.reload} />;
  const rows = list.data || [];
  const verified = rows.filter((r) => r.status === "verified");
  const avg = verified.length ? (verified.reduce((a, r) => a + (r.final_total || 0), 0) / verified.length).toFixed(1) : null;

  return (
    <>
      <PageHeader title="Answer sheet checking" sub="Take photos of a handwritten answer booklet. AI reads the handwriting and suggests marks from the answer key – you verify and confirm." />
      {!papers.data.length ? (
        <Empty title="No approved papers yet">Answer sheets are checked against an approved paper and its answer key. <Link to="/papers">Go to question papers</Link>.</Empty>
      ) : (
        <>
          <div className="grid g3 mb" style={{ alignItems: "start" }}>
            <div className="card card-pad span2">
              <Field label="Question paper">
                <select className="input" value={paperId} onChange={(e) => setPaperId(e.target.value)}>
                  {papers.data.map((p) => <option key={p.id} value={p.id}>{p.subject} — {p.label} ({p.total_marks} marks)</option>)}
                </select>
              </Field>
              {paper?.missing_keys > 0 && <div className="alert alert-warn small">{paper.missing_keys} question(s) of this paper have no answer key – the AI will mark them less accurately.</div>}
              <div className="grid g2">
                <Field label="Register no. (optional)"><input className="input" value={f.register_no} onChange={(e) => setF({ ...f, register_no: e.target.value })} placeholder="e.g. 23CE001" /></Field>
                <Field label="Student name (optional)"><input className="input" value={f.student_name} onChange={(e) => setF({ ...f, student_name: e.target.value })} /></Field>
              </div>
              <Field label={`Answer sheet pages (${pages.length}/10)`} hint="Keep the page flat, in good light, and fill the frame. Add pages in order.">
                <div className="row">
                  <button className="btn" onClick={() => camRef.current.click()}><Icon n="camera" /> Take photo</button>
                  <button className="btn" onClick={() => galRef.current.click()}><Icon n="image" /> Choose photos</button>
                  <button className="btn btn-ghost" title="Two sample pages written by 'Arun Kumar' for the Python Unit Test I paper" onClick={async () => {
                    const files = await Promise.all([1, 2].map(async (n) => { const b = await fetch(`/demo/sample_answer_sheet_page${n}.jpg`).then((r) => r.blob()); return new File([b], `sample${n}.jpg`, { type: "image/jpeg" }); }));
                    addFiles(files); setF({ register_no: "23CE007", student_name: "Arun Kumar" });
                  }}><Icon n="paperclip" /> Sample sheet</button>
                  <input ref={camRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
                  <input ref={galRef} type="file" accept="image/*" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
                </div>
              </Field>
              <div className="dropzone" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); addFiles(e.dataTransfer.files); }}>
                {pages.length === 0 ? <span className="muted">Or drag photos here</span> : (
                  <div className="thumbs">
                    {pages.map((p, i) => (
                      <div key={p.url} className="thumb">
                        <img src={p.url} alt={`Page ${i + 1}`} />
                        <div className="thumb-bar">
                          <span>P{i + 1}</span>
                          <button title="Move left" onClick={() => move(i, -1)}>‹</button>
                          <button title="Move right" onClick={() => move(i, 1)}>›</button>
                          <button title="Remove" onClick={() => setPages(pages.filter((_, j) => j !== i))}><Icon n="x" /></button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="row mt">
                <Btn className="btn-primary" busy={busy} disabled={!pages.length || !paperId} onClick={check}>
                  {busy ? "AI is reading the handwriting…" : <><Icon n="ai" /> Check with AI</>}
                </Btn>
                <span className="small muted">Takes 20–60 seconds.</span>
              </div>
            </div>
            <div className="card card-pad">
              <b>How it works</b>
              <ol className="steps small">
                <li>Photograph each page of the student's booklet.</li>
                <li>AI reads the handwriting and writes out each answer.</li>
                <li>It compares every answer with the approved answer key and suggests marks point by point.</li>
                <li>You correct anything, change marks and confirm. Nothing is final until you confirm.</li>
              </ol>
              {paper && <div className="stat-mini mt"><div><b>{rows.length}</b><span>sheets</span></div><div><b>{verified.length}</b><span>verified</span></div><div><b>{avg ?? "—"}</b><span>avg / {paper.total_marks}</span></div></div>}
            </div>
          </div>

          <div className="card table-wrap">
            <table className="table">
              <thead><tr><th>Student</th><th>Pages</th><th>AI marks</th><th>Final marks</th><th>Status</th><th>Checked</th><th /></tr></thead>
              <tbody>
                {rows.length === 0 && <tr><td colSpan={7} className="muted">No answer sheets checked for this paper yet.</td></tr>}
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td><b>{r.student_name || "—"}</b><div className="small muted">{r.register_no || "No register no."}</div></td>
                    <td>{r.pages}</td>
                    <td>{r.ai_total ?? "—"}</td>
                    <td><b>{r.final_total ?? "—"}</b> / {r.total_marks}</td>
                    <td><Badge s={r.status} /></td>
                    <td className="small">{fmtDate(r.created_at)}</td>
                    <td><Link className="btn btn-sm" to={`/scripts/${r.id}`}>Open</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

function SheetDetail({ id }) {
  const nav = useNavigate();
  const toast = useToast();
  const confirm = useConfirm();
  const { data, setData, loading, error, reload } = useFetch(`/scripts/${id}`, [id]);
  const [busy, run] = useAction();
  const [imgs, setImgs] = useState([]);
  const [zoom, setZoom] = useState(null);
  const [edits, setEdits] = useState({});

  useEffect(() => {
    if (!data) return undefined;
    let alive = true;
    const urls = [];
    Promise.all(Array.from({ length: data.pages }, (_, i) => api.get(`/scripts/${id}/images/${i}`, { responseType: "blob" })
      .then((r) => { const u = URL.createObjectURL(r.data); urls.push(u); return u; }).catch(() => null)))
      .then((list) => alive && setImgs(list));
    return () => { alive = false; urls.forEach((u) => URL.revokeObjectURL(u)); };
  }, [id, data?.pages]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = Object.keys(edits).length > 0;
  const val = (no, k) => (edits[no]?.[k] !== undefined ? edits[no][k] : data.answers[no]?.[k]);
  const setE = (no, k, v) => setEdits((e) => ({ ...e, [no]: { ...e[no], [k]: v } }));
  const liveTotal = useMemo(() => {
    if (!data) return 0;
    let score = 0; const parts = {};
    data.questions.forEach((q) => {
      const v = Number(val(String(q.no), "final_marks") || 0);
      if (q.attempt_limit) (parts[q.section] ||= [q.attempt_limit, []])[1].push(v); else score += v;
    });
    Object.values(parts).forEach(([n, m]) => { score += m.sort((a, b) => b - a).slice(0, n).reduce((a, b) => a + b, 0); });
    return score;
  }, [data, edits]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  async function save(silent) {
    const body = { answers: Object.fromEntries(Object.entries(edits).map(([no, e]) => [no, { ...e, final_marks: e.final_marks === undefined || e.final_marks === "" ? undefined : Number(e.final_marks) }])) };
    const r = await run("save", () => api.put(`/scripts/${id}`, body), silent ? undefined : "Saved");
    if (r) { setData(r.data); setEdits({}); }
    return r;
  }
  async function recheck(nos) {
    if (dirty && !(await save(true))) return;
    const r = await run(`re${nos ? nos[0] : "all"}`, () => api.post(`/scripts/${id}/recheck`, { nos: nos || null }));
    if (r) { setData(r.data); toast.success(r.data.mode === "AI" ? "Marked again by AI" : "AI busy – marked with an offline estimate"); }
  }
  async function verify() {
    if (dirty && !(await save(true))) return;
    if (!(await confirm({ title: "Confirm marks", message: `Confirm ${liveTotal} / ${data.total_marks} as the final marks for this answer sheet?`, confirmText: "Confirm" }))) return;
    const r = await run("verify", () => api.post(`/scripts/${id}/verify`), "Marks confirmed");
    if (r) setData(r.data);
  }

  return (
    <>
      <PageHeader title={data.student_name || data.register_no || `Answer sheet #${data.id}`}
        sub={`${data.paper.subject} · ${data.paper.label}${data.register_no ? ` · Reg. ${data.register_no}` : ""}`}
        crumb={<Link to="/scripts">Answer sheet checking</Link>}>
        <Badge s={data.status} />
      </PageHeader>

      <div className="card card-pad mb">
        <div className="row between">
          <div className="row" style={{ gap: 22 }}>
            <div><div className="small muted">AI suggested</div><div className="stat-value">{data.ai_total ?? "—"}</div></div>
            <div><div className="small muted">Final (yours)</div><div className="stat-value" style={{ color: "var(--primary)" }}>{liveTotal}<span className="muted" style={{ fontSize: 15 }}> / {data.total_marks}</span></div></div>
            {data.legibility && <div><div className="small muted">Handwriting</div><div><b style={{ textTransform: "capitalize" }}>{data.legibility}</b></div></div>}
          </div>
          <div className="row">
            {dirty && <Btn busy={busy === "save"} onClick={() => save(false)}><Icon n="save" /> Save changes</Btn>}
            <Btn busy={busy === "read"} onClick={async () => { const r = await run("read", () => api.post(`/scripts/${id}/read-again`)); if (r) { setData(r.data); setEdits({}); toast[r.data.status === "needs_typing" ? "error" : "success"](r.data.status === "needs_typing" ? "AI still busy – try again in a few minutes" : "Read again"); } }}><Icon n="refresh" /> Read photos again</Btn>
            <Btn className="btn-primary" busy={busy === "verify"} disabled={data.status === "needs_typing"} onClick={verify}><Icon n="check" /> {data.status === "verified" ? "Verified" : "Confirm marks"}</Btn>
            <button className="btn btn-ghost" title="Delete" onClick={async () => {
              if (await confirm({ message: "Delete this answer sheet and its photos?", danger: true })) if (await run("del", () => api.delete(`/scripts/${id}`))) nav("/scripts");
            }}><Icon n="trash" /></button>
          </div>
        </div>
        {data.status === "needs_typing" && <div className="alert alert-warn mt-s">{data.notes || "The AI could not read the photos right now."} The photos are saved. Press <b>Read photos again</b> later, or type the answers below and press <b>Check typed answers</b>.</div>}
        {data.status !== "needs_typing" && data.notes && <div className="alert alert-info mt-s small"><Icon n="robot" /> <span>{data.notes}</span></div>}
        {data.status === "verified" && <div className="small muted mt-s">Confirmed by {data.verified_by} on {fmtDate(data.verified_at)}.</div>}
      </div>

      <div className="sheet-layout">
        <div className="sheet-pages">
          {imgs.map((u, i) => u && (
            <figure key={i} onClick={() => setZoom(u)}>
              <img src={u} alt={`Page ${i + 1}`} />
              <figcaption>Page {i + 1} · tap to zoom</figcaption>
            </figure>
          ))}
        </div>
        <div className="stack">
          {data.status === "needs_typing" && <div className="row"><Btn className="btn-primary" busy={busy === "reall"} onClick={() => recheck(null)}><Icon n="review" /> Check typed answers</Btn></div>}
          {data.questions.map((q) => {
            const no = String(q.no);
            const a = data.answers[no] || {};
            const fm = val(no, "final_marks");
            const changed = a.ai_marks != null && fm !== "" && fm != null && Number(fm) !== a.ai_marks;
            return (
              <div key={no} className="card card-pad">
                <div className="row between" style={{ alignItems: "flex-start" }}>
                  <div><b>Q{q.no}.</b> <span style={{ whiteSpace: "pre-wrap" }}>{q.text}</span>
                    {q.options && <div className="small muted mt-s">{q.options.map((o, i) => `(${"abcd"[i]}) ${o}`).join("   ")}</div>}
                  </div>
                  <span className="badge" style={{ flexShrink: 0 }}>{q.section} · {q.marks} M</span>
                </div>
                <Field label={q.type === "mcq" ? "Option written by the student (e.g. b)" : "What the student wrote (AI reading – edit if a word is wrong)"} className="mt-s">
                  <textarea className="input" rows={q.type === "mcq" ? 1 : q.type === "long" ? 6 : 3} value={val(no, "transcript") || ""}
                    placeholder={a.answered === false ? "Not answered on the sheet" : ""}
                    onChange={(e) => setE(no, "transcript", e.target.value)} />
                </Field>
                {a.points?.length > 0 && (
                  <table className="table small">
                    <tbody>{a.points.map((p, i) => <tr key={i}><td>{p.point}</td><td style={{ width: 80, textAlign: "right" }}><b>{p.awarded}</b> / {p.max}</td></tr>)}</tbody>
                  </table>
                )}
                {a.feedback && <div className="small muted mt-s"><Icon n="robot" /> {a.feedback}</div>}
                <div className="row between mt-s">
                  <div className="row" style={{ gap: 8 }}>
                    <span className="small muted">AI: <b>{a.ai_marks ?? "—"}</b></span>
                    <span className="small">Final:</span>
                    <input className="input marks-input" type="number" min={0} max={q.marks} step={0.5} value={fm ?? ""} onChange={(e) => setE(no, "final_marks", e.target.value)} />
                    <span className="small muted">/ {q.marks}</span>
                    {changed && <span className="badge b-purple">changed by you</span>}
                  </div>
                  <Btn className="btn-sm" busy={busy === `re${q.no}`} onClick={() => recheck([q.no])}><Icon n="refresh" /> Re-mark this answer</Btn>
                </div>
                <details className="mt-s"><summary className="link small"><Icon n="bookAnswer" /> Answer key</summary>
                  <div className="answer-box model mt-s small">{q.model_answer || "No model answer"}</div>
                  <div className="small muted mt-s">{q.marking_points.map((p) => `${p.point} (${p.marks})`).join(" · ")}</div>
                </details>
              </div>
            );
          })}
        </div>
      </div>
      {dirty && <div className="sticky-submit"><span className="small">You have unsaved changes · total {liveTotal} / {data.total_marks}</span><Btn className="btn-primary" busy={busy === "save"} onClick={() => save(false)}><Icon n="save" /> Save</Btn></div>}
      {zoom && <div className="zoom-overlay" onClick={() => setZoom(null)}><img src={zoom} alt="Zoomed page" /><span>Tap anywhere to close</span></div>}
    </>
  );
}
