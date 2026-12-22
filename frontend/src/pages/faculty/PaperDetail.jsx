import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ColumnChart } from "../../components/charts";
import api, { downloadFile, openPdf } from "../../api/client";
import QuestionEditor from "../../components/QuestionEditor";
import { AI_NOTE, Btn, Empty, ErrorBox, Field, fmtDate, Loading, Modal, PageHeader, QuestionMeta, QuestionText, StatusBadge,
  Tabs, useAction, useConfirm, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

/** Paper workspace: Modules 4, 5, 6, 8, 16, 17, 18, 19. */
export default function PaperDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const { data: paper, setData: setPaper, loading, error, reload } = useFetch(`/papers/${id}`, [id]);
  const [tab, setTab] = useState("questions");
  const [subject, setSubject] = useState(null);
  const [busy, run] = useAction();
  const [submitOpen, setSubmitOpen] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const confirm = useConfirm();
  const nav = useNavigate();

  useEffect(() => {
    if (paper?.subject_id) api.get(`/subjects/${paper.subject_id}`).then((r) => setSubject(r.data));
  }, [paper?.subject_id]);

  if (loading && !paper) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  const isSetter = user.role === "admin" || (user.role === "faculty" && paper.created_by_id === user.id);
  const editable = isSetter && ["draft", "rejected"].includes(paper.status);
  const canReview = ["admin", "reviewer"].includes(user.role) && paper.status === "under_review" && paper.created_by_id !== user.id;
  const draftCount = paper.items.filter((i) => i.question.status !== "approved").length;
  const act = async (key, fn, msg) => {
    const r = await run(key, fn, msg);
    if (r?.data?.items) setPaper(r.data);
    return r;
  };

  return (
    <>
      <PageHeader crumb={<><Link to="/papers">Question papers</Link> / {paper.subject_code}</>}
        title={<span className="row">{paper.exam_name} · Set {paper.set_label} <StatusBadge status={paper.status} /></span>}
        sub={`${paper.subject_code} – ${paper.subject_name} · ${paper.template_name} · ${paper.total_marks} marks · ${paper.duration_minutes} min · v${paper.version} · set by ${paper.created_by}`}>
        <button className="btn" onClick={() => openPdf(`/papers/${paper.id}/preview`)}><Icon n="eye" /> Preview PDF</button>
        {editable && <button className="btn btn-primary" onClick={() => setSubmitOpen(true)}>Submit for review</button>}
        {paper.status === "under_review" && isSetter && (
          <Btn busy={busy === "withdraw"} onClick={async () => {
            if (await confirm({ title: "Withdraw from review", confirmText: "Withdraw",
              message: "Take this paper back from the HOD's review queue so you can correct it? You can submit it again afterwards." }))
              act("withdraw", () => api.post(`/papers/${paper.id}/withdraw`), "Paper withdrawn – you can edit it now");
          }}><Icon n="undo" /> Withdraw from review</Btn>
        )}
        {paper.status === "rejected" && isSetter && (
          <Btn busy={busy === "reopen"} onClick={() => act("reopen", () => api.post(`/papers/${paper.id}/reopen`), "Paper reopened as draft")}>Reopen for edits</Btn>
        )}
        {canReview && <>
          <button className="btn btn-danger" onClick={() => setRejectOpen(true)}>Reject</button>
          <Btn className="btn-success" busy={busy === "approve"} disabled={draftCount > 0} onClick={async () => {
            if (await confirm({ title: "Approve paper", message: "Approving locks the paper, records you as approver and adds a QR code for authenticity. Continue?", confirmText: "Approve" }))
              act("approve", () => api.post(`/papers/${paper.id}/approve`, { comment: "Approved" }), "Paper approved");
          }}><Icon n="check" /> Approve</Btn>
        </>}
        {(user.role === "admin" || (user.role === "reviewer" && paper.status !== "approved")
          || (user.role === "faculty" && paper.created_by_id === user.id && ["draft", "rejected"].includes(paper.status))) && (
          <button className="btn btn-danger" onClick={async () => {
            if (await confirm({ title: "Delete this paper?", danger: true, confirmText: "Delete",
              message: `${paper.exam_name} (Set ${paper.set_label}) will be deleted with its versions and comments. `
                + (paper.status === "approved" ? "It is an APPROVED (official) paper. " : "") + "This cannot be undone." }))
              if (await run("del", () => api.delete(`/papers/${paper.id}`), "Paper deleted")) nav("/papers");
          }}><Icon n="trash" /> Delete</button>)}
      </PageHeader>

      {paper.status === "rejected" && <div className="alert alert-danger mb">This paper was rejected. See the Review tab for comments, then reopen it to make corrections.</div>}
      {draftCount > 0 && (
        <div className="ai-note mb" style={{ flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ flex: 1, minWidth: 220 }}><Icon n="ai" /> {draftCount} question(s) are drafts (new AI questions). Read each one (use
            <b> Review / edit</b> to change it), then approve them. {AI_NOTE}</span>
          {editable && <Btn className="btn-success btn-sm" busy={busy === "apprall"} onClick={async () => {
            if (await confirm({ title: "Approve reviewed questions", confirmText: "Yes, approve all",
              message: `Confirm that you have read and checked all ${paper.items.length} questions and their answer keys. They will be marked as faculty-approved (this is recorded in the audit log).` }))
              act("apprall", () => api.post(`/papers/${paper.id}/approve-reviewed`), "Questions and answer keys approved");
          }}><Icon n="check" /> I reviewed them – approve all</Btn>}
        </div>
      )}
      {paper.validation_override && <div className="alert alert-warn mb"><b>Validation override by setter:</b> {paper.validation_override}</div>}
      {paper.sets.length > 1 && (
        <div className="row mb"><span className="label">Sets:</span>
          {paper.sets.map((s) => <Link key={s.id} to={`/papers/${s.id}`} className={`chip ${s.id === paper.id ? "on" : ""}`}>Set {s.set_label} <StatusBadge status={s.status} /></Link>)}
        </div>
      )}

      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "questions", label: `Questions (${paper.items.length})` }, { key: "validation", label: "Validation & quality" },
        { key: "copo", label: "CO–PO mapping" }, { key: "review", label: `Review (${paper.comments.length})` },
        { key: "versions", label: "Versions" }, ...(paper.sets.length > 1 ? [{ key: "sets", label: "Compare sets" }] : []),
        { key: "export", label: "Export & QR" }]} />

      {tab === "questions" && <QuestionsTab paper={paper} subject={subject} editable={editable} act={act} busy={busy} reload={reload} />}
      {tab === "validation" && <ValidationTab paper={paper} editable={editable} act={act} busy={busy} />}
      {tab === "copo" && <CoPoTab paper={paper} />}
      {tab === "review" && <ReviewTab paper={paper} act={act} busy={busy} />}
      {tab === "versions" && <VersionsTab paper={paper} />}
      {tab === "sets" && <SetsTab paper={paper} />}
      {tab === "export" && <ExportTab paper={paper} setPaper={setPaper} user={user} />}

      {submitOpen && <SubmitModal paper={paper} act={act} busy={busy} onClose={() => setSubmitOpen(false)}
        onSubmit={async (reason) => { const r = await act("submit", () => api.post(`/papers/${paper.id}/submit`, { override_reason: reason || null }), "Submitted for review"); if (r) setSubmitOpen(false); }}
        />}
      {rejectOpen && <RejectModal busy={busy === "reject"} onClose={() => setRejectOpen(false)}
        onReject={async (c) => { if (await act("reject", () => api.post(`/papers/${paper.id}/reject`, { comment: c }), "Paper rejected")) setRejectOpen(false); }} />}
    </>
  );
}

/* ------------------------------------------------------------------ Questions */
function QuestionsTab({ paper, subject, editable, act, busy, reload }) {
  const [openQ, setOpenQ] = useState(null);
  const [replaceFor, setReplaceFor] = useState(null);
  const [addTo, setAddTo] = useState(null);
  const sections = paper.template.sections;
  return (
    <>
      {sections.map((s) => {
        const items = paper.items.filter((i) => i.section === s.name);
        return (
          <div className="card mb" key={s.name}>
            <div className="section-title">
              <span>{s.name} <span className="muted small">· {s.instruction || (s.attempt < s.count ? `Answer any ${s.attempt}` : "Answer all")}</span></span>
              <span className="row">{s.attempt} × {s.marks} = {s.attempt * s.marks}
                <span className={`badge ${items.length === s.count ? "b-green" : "b-red"}`}>{items.length}/{s.count}</span>
                {editable && items.length < s.count && <button className="btn btn-xs" onClick={() => setAddTo(s)}>+ Add</button>}</span>
            </div>
            <div className="q-list">
              {items.map((it) => (
                <div key={it.item_id} className="q-item">
                  <div className="q-no">Q{it.question_no}</div>
                  <div><QuestionText q={it.question} showAnswer /><QuestionMeta q={it.question} /></div>
                  <div className="q-actions">
                    <button className="btn btn-xs" onClick={() => setOpenQ(it.question.id)}>{editable ? "Review / edit" : "View"}</button>
                    {editable && <>
                      <button className="btn btn-xs" onClick={() => setReplaceFor(it)}>Replace</button>
                      <Btn className="btn-ai btn-xs" busy={busy === `regen${it.item_id}`} onClick={() =>
                        act(`regen${it.item_id}`, () => api.post(`/papers/${paper.id}/items/${it.item_id}/regenerate`), "New AI question added as draft")}><Icon n="ai" /> Regenerate</Btn>
                      <button className="btn btn-xs btn-danger" onClick={() => act("rm", () => api.delete(`/papers/${paper.id}/items/${it.item_id}`), "Removed")}>Remove</button>
                    </>}
                  </div>
                </div>
              ))}
              {!items.length && <Empty title="No questions in this section" />}
            </div>
          </div>
        );
      })}
      {openQ && subject && <QuestionEditor subject={subject} questionId={openQ} readOnly={!editable} onClose={() => { setOpenQ(null); reload(); }} />}
      {replaceFor && <PickQuestion title={`Replace Q${replaceFor.question_no}`} url={`/papers/${paper.id}/items/${replaceFor.item_id}/alternatives`}
        onClose={() => setReplaceFor(null)} onPick={async (q) => {
          if (await act("rep", () => api.put(`/papers/${paper.id}/items/${replaceFor.item_id}`, { question_id: q.id }), "Question replaced")) setReplaceFor(null);
        }} />}
      {addTo && <PickQuestion title={`Add to ${addTo.name}`} url={`/questions-search?subject_id=${paper.subject_id}&type=${addTo.type}&marks=${addTo.marks}`}
        exclude={paper.items.map((i) => i.question.id)} onClose={() => setAddTo(null)} onPick={async (q) => {
          if (await act("add", () => api.post(`/papers/${paper.id}/items`, { question_id: q.id, section: addTo.name }), "Question added")) setAddTo(null);
        }} />}
    </>
  );
}

function PickQuestion({ title, url, onClose, onPick, exclude = [] }) {
  const { data, loading } = useFetch(url);
  const [search, setSearch] = useState("");
  const rows = (data || []).filter((q) => !exclude.includes(q.id) && q.text.toLowerCase().includes(search.toLowerCase()));
  return (
    <Modal size="lg" title={title} onClose={onClose}>
      <input className="input mb" placeholder="Filter…" value={search} onChange={(e) => setSearch(e.target.value)} />
      {loading ? <Loading /> : !rows.length ? <Empty title="No matching questions in the bank" /> : (
        <div className="q-list card">
          {rows.map((q) => (
            <div key={q.id} className="q-item">
              <div className="q-no small muted">#{q.id}</div>
              <div><QuestionText q={q} /><QuestionMeta q={q} /></div>
              <div className="q-actions"><button className="btn btn-primary btn-xs" onClick={() => onPick(q)}>Use this</button></div>
            </div>
          ))}
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------------ Validation */
function AutoFixButton({ paper, act, busy, onDone, className = "btn-ai btn-sm" }) {
  return (
    <Btn className={className} busy={busy === "autofix"} onClick={async () => {
      const r = await act("autofix", () => api.post(`/papers/${paper.id}/auto-fix`));
      if (r) onDone?.(r.data);
    }}>{busy === "autofix" ? "Fixing with AI… (up to a minute)" : <><Icon n="ai" /> Fix problems automatically</>}</Btn>
  );
}

function fixSummary(r) {
  if (!r) return "";
  const parts = [];
  if (r.units_added?.length) parts.push(`added questions for unit ${r.units_added.join(", ")}`);
  if (r.duplicates_replaced) parts.push(`replaced ${r.duplicates_replaced} duplicate question(s)`);
  if (r.answer_keys_drafted) parts.push(`drafted ${r.answer_keys_drafted} answer key(s)`);
  let msg = parts.length ? `Fixed: ${parts.join(", ")}.` : "Nothing needed fixing automatically.";
  if (r.stopped) msg += ` Stopped early: ${r.stopped} Click the button again later to finish.`;
  return msg;
}

function ValidationTab({ paper, editable, act, busy }) {
  const { data, loading, reload } = useFetch(`/papers/${paper.id}/validate?v=${paper.version}`);
  const [fixMsg, setFixMsg] = useState("");
  const { data: sim, loading: simLoading } = useFetch(`/papers/${paper.id}/similarity?v=${paper.version}`);
  if (loading) return <Loading text="Running blueprint and quality checks…" />;
  const icon = { ok: <Icon n="check" weight="bold" />, warn: <Icon n="warning" weight="bold" />, fail: <Icon n="x" weight="bold" /> };
  return (
    <div className="grid g2" style={{ alignItems: "start" }}>
      <div className="card">
        <div className="card-head">
          <h3>Quality audit</h3>
          <div className="row"><span className="badge b-green">{data.summary.ok} passed</span>
            <span className="badge b-amber">{data.summary.warn} warnings</span><span className="badge b-red">{data.summary.fail} failed</span>
            <button className="btn btn-xs" onClick={reload}>Re-run</button></div>
        </div>
        {editable && (data.summary.fail > 0 || data.summary.warn > 0) && (
          <div className="card-body row" style={{ borderBottom: "1px solid var(--border)" }}>
            <AutoFixButton paper={paper} act={act} busy={busy} onDone={(d) => setFixMsg(fixSummary(d.fix_result))} />
            <span className="small muted" style={{ flex: 1, minWidth: 200 }}>AI adds questions for missing units/COs, replaces duplicates and drafts missing answer keys. You still review and approve.</span>
          </div>
        )}
        {fixMsg && <div className="card-body"><div className="alert alert-success">{fixMsg} Review the new questions, then approve them.</div></div>}
        {data.checks.map((c) => (
          <div key={c.key} className="check-row">
            <span className={`dot dot-${c.status}`}>{icon[c.status]}</span>
            <div><div className="bold">{c.label}</div><div className="small muted">{c.detail}</div></div>
          </div>
        ))}
        <div className="card-body small muted">Rule-based checks against the blueprint. Faculty make the final academic decision;
          failed checks can only be overridden with a written justification, which is logged.</div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Similar questions elsewhere in the bank</h3></div>
        {simLoading ? <Loading text="Comparing meanings (semantic similarity)…" /> : !sim?.length ? (
          <div className="card-body"><div className="alert alert-success">No question in this paper closely matches other bank questions.</div></div>
        ) : sim.map((s) => (
          <div key={s.item_id} className="card-body" style={{ borderBottom: "1px solid var(--border)" }}>
            <div className="bold">Q{s.question_no}</div>
            {s.matches.map((m) => (
              <div key={m.id} className="mt-s small"><span className={`badge ${m.level === "duplicate" ? "b-red" : "b-amber"}`}>{m.level} {Math.round(m.score * 100)}%</span> #{m.id}: {m.text}</div>
            ))}
          </div>
        ))}
        {data.repeats.length > 0 && (
          <div className="card-body"><div className="alert alert-warn">
            <b>Repeated from recent papers:</b>
            <ul className="list-plain">{data.repeats.map((r) => <li key={r.question_id}>Question #{r.question_id}: {r.papers.join(", ")}</li>)}</ul>
          </div></div>
        )}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ CO-PO */
function CoPoTab({ paper }) {
  const { data, loading } = useFetch(`/papers/${paper.id}/co-po?v=${paper.version}`);
  const [busy, run] = useAction();
  if (loading) return <Loading />;
  return (
    <div className="stack">
      <div className="grid g2">
        <div className="card">
          <div className="card-head"><h3>Marks weight per Course Outcome</h3>
            <Btn className="btn-sm" busy={busy === "pdf"} onClick={async () => {
              const r = await run("pdf", () => api.post(`/papers/${paper.id}/export?kind=copo_report&fmt=pdf`));
              if (r) downloadFile(`/documents/${r.data.document_id}/download`, r.data.file_name);
            }}><Icon n="download" /> CO–PO report (PDF)</Btn></div>
          <div className="chart-body" style={{ height: 240 }}>
            <ColumnChart data={data.co_rows} x="co_code" y="weight_percent" name="Share of marks" unit="%" valueLabels />
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h3>CO-wise distribution</h3></div>
          <table className="table">
            <thead><tr><th>CO</th><th>Questions</th><th>Marks</th><th>Weight</th></tr></thead>
            <tbody>{data.co_rows.map((r) => (
              <tr key={r.co_code}><td className="bold" title={data.cos.find((c) => c.co_code === r.co_code)?.description}>{r.co_code}</td>
                <td className="small">{r.questions.join(", ") || <span className="badge b-red">Not assessed</span>}</td>
                <td>{r.marks}</td><td>{r.weight_percent}%</td></tr>
            ))}</tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Programme Outcome coverage (through the CO–PO matrix)</h3></div>
        <div className="table-wrap"><table className="table">
          <thead><tr><th>PO</th><th>Linked COs</th><th>Covered by this paper</th><th>Coverage score</th></tr></thead>
          <tbody>{data.po_rows.map((r) => (
            <tr key={r.po_code}><td className="bold">{r.po_code}</td><td>{r.linked_cos.join(", ") || "-"}</td>
              <td>{r.covered ? r.covered_cos.join(", ") : <span className="badge">Not covered</span>}</td><td>{r.coverage_score}</td></tr>
          ))}</tbody>
        </table></div>
        <div className="card-body small muted">Coverage score = Σ(CO marks weight % × CO–PO strength) ÷ 3.</div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Question-wise mapping</h3></div>
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Q</th><th>Section</th><th>Question</th><th>Unit</th><th>CO</th><th>Marks</th><th>Difficulty</th><th>Bloom</th></tr></thead>
          <tbody>{data.questions.map((q) => (
            <tr key={q.question_no}><td>{q.question_no}</td><td>{q.section}</td><td className="q-cell small">{q.text}</td><td>{q.unit_no || "-"}</td>
              <td>{q.co_code || <span className="badge b-red">none</span>}</td><td>{q.marks}</td><td>{q.difficulty}</td><td>{q.bloom_level}</td></tr>
          ))}</tbody>
        </table></div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Review */
function ReviewTab({ paper, act, busy }) {
  const [comment, setComment] = useState("");
  const badge = { submit: "b-blue", approve: "b-green", reject: "b-red", reopen: "b-amber", comment: "" };
  return (
    <div className="card">
      <div className="card-head"><h3>Review history & comments</h3></div>
      <div className="card-body stack">
        {!paper.comments.length && <div className="muted">No comments yet.</div>}
        {paper.comments.map((c) => (
          <div key={c.id} className="row" style={{ alignItems: "flex-start" }}>
            <div className="avatar">{c.user[0]}</div>
            <div style={{ flex: 1 }}>
              <div className="row"><b>{c.user}</b><span className="small muted">{c.role}</span>
                {c.action && <span className={`badge ${badge[c.action] || ""}`}>{c.action}</span>}
                <span className="small muted right">{fmtDate(c.created_at)}</span></div>
              <div className="mt-s">{c.comment}</div>
            </div>
          </div>
        ))}
        <div className="row">
          <input className="input" style={{ flex: 1 }} placeholder="Add a review comment…" value={comment} onChange={(e) => setComment(e.target.value)} />
          <Btn className="btn-primary" busy={busy === "comment"} disabled={!comment.trim()} onClick={async () => {
            if (await act("comment", () => api.post(`/papers/${paper.id}/comment`, { comment }), "Comment added")) setComment("");
          }}>Post</Btn>
        </div>
      </div>
    </div>
  );
}

function SubmitModal({ paper, onClose, onSubmit, busy, act }) {
  const { data, loading } = useFetch(`/papers/${paper.id}/validate?s=1&v=${paper.version}`);
  const [reason, setReason] = useState("");
  const [fixMsg, setFixMsg] = useState("");
  const failed = data?.checks.filter((c) => c.status === "fail") || [];
  return (
    <Modal title="Submit for review" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button>
        <Btn className="btn-primary" busy={busy === "submit"} disabled={loading || (failed.length > 0 && reason.trim().length < 10)} onClick={() => onSubmit(reason)}>
          {failed.length ? "Submit with override" : "Submit"}</Btn></>}>
      {loading ? <Loading text="Validating…" /> : failed.length ? (
        <div className="stack">
          <div className="alert alert-danger"><b>{failed.length} check(s) failed:</b>
            <ul className="list-plain">{failed.map((c) => <li key={c.key}>{c.label}: {c.detail}</li>)}</ul></div>
          <div className="card card-pad stack" style={{ gap: 8 }}>
            <b>Recommended: let AI fix these problems</b>
            <AutoFixButton paper={paper} act={act} busy={busy} className="btn-ai"
              onDone={(d) => setFixMsg(fixSummary(d.fix_result))} />
            {fixMsg && <div className="alert alert-success">{fixMsg} Close this window, review and approve the questions, then submit again.</div>}
          </div>
          <div className="small muted center">or, only if the paper is intentionally different from the blueprint:</div>
          <Field label="Override justification (min. 10 characters, recorded in the audit log)">
            <textarea className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
        </div>
      ) : <div className="alert alert-success">All blocking checks passed ({data.summary.warn} warning(s)). The paper will be locked for review.</div>}
    </Modal>
  );
}

function RejectModal({ onClose, onReject, busy }) {
  const [c, setC] = useState("");
  return (
    <Modal title="Reject paper" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><Btn className="btn-danger" busy={busy} disabled={!c.trim()} onClick={() => onReject(c)}>Reject</Btn></>}>
      <Field label="Reason / corrections needed"><textarea className="input" value={c} onChange={(e) => setC(e.target.value)} /></Field>
    </Modal>
  );
}

/* ------------------------------------------------------------------ Versions */
function VersionsTab({ paper }) {
  const { data, loading } = useFetch(`/papers/${paper.id}/versions?v=${paper.version}`);
  const [pair, setPair] = useState([]);
  const [diff, setDiff] = useState(null);
  const [busy, run] = useAction();
  if (loading) return <Loading />;
  const toggle = (vid) => setPair((p) => (p.includes(vid) ? p.filter((x) => x !== vid) : [...p, vid].slice(-2)));
  return (
    <div className="stack">
      <div className="card">
        <div className="card-head"><h3>Version history</h3>
          <Btn className="btn-sm" disabled={pair.length !== 2} busy={busy === "diff"} onClick={async () => {
            const [a, b] = [...pair].sort((x, y) => x - y);
            const r = await run("diff", () => api.get(`/papers/${paper.id}/versions/diff?a=${a}&b=${b}`));
            if (r) setDiff(r.data);
          }}>Compare selected (2)</Btn></div>
        <table className="table">
          <thead><tr><th /><th>Version</th><th>Change</th><th>By</th><th>When</th></tr></thead>
          <tbody>{data.map((v) => (
            <tr key={v.id}><td><input type="checkbox" checked={pair.includes(v.id)} onChange={() => toggle(v.id)} /></td>
              <td className="bold">v{v.version}</td><td>{v.note}</td><td>{v.changed_by}</td><td className="small muted">{fmtDate(v.changed_at)}</td></tr>
          ))}</tbody>
        </table>
      </div>
      {diff && (
        <div className="card">
          <div className="card-head"><h3>v{diff.a.version} → v{diff.b.version}: {diff.changed} change(s)</h3></div>
          <table className="table">
            <thead><tr><th>Slot</th><th>Change</th><th>Before</th><th>After</th></tr></thead>
            <tbody>{diff.rows.filter((r) => r.change !== "same").map((r, i) => (
              <tr key={i} className={`diff-${r.change}`}><td className="nowrap">{r.section} Q{r.question_no}</td><td>{r.change}</td>
                <td className="small">{r.old || "-"}</td><td className="small">{r.new || "-"}</td></tr>
            ))}</tbody>
          </table>
          {!diff.changed && <Empty title="No differences" />}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ Multi-set comparison */
function SetsTab({ paper }) {
  const { data, loading } = useFetch(`/papers/${paper.id}/compare-sets`);
  if (loading) return <Loading text="Comparing sets…" />;
  const cos = [...new Set(data.sets.flatMap((s) => Object.keys(s.co_marks)))].sort();
  return (
    <div className="card">
      <div className="card-head"><h3>Equivalence of Sets {data.sets.map((s) => s.set_label).join(", ")}</h3>
        <span className={`badge ${data.shared_questions ? "b-red" : "b-green"}`}>{data.shared_questions} shared question(s)</span></div>
      <div className="table-wrap"><table className="table">
        <thead><tr><th>Measure</th>{data.sets.map((s) => <th key={s.id}><Link to={`/papers/${s.id}`}>Set {s.set_label}</Link></th>)}</tr></thead>
        <tbody>
          <tr><td>Status</td>{data.sets.map((s) => <td key={s.id}><StatusBadge status={s.status} /></td>)}</tr>
          <tr><td>Questions</td>{data.sets.map((s) => <td key={s.id}>{s.questions}</td>)}</tr>
          {["Easy", "Medium", "Hard"].map((d) => <tr key={d}><td>{d} (% marks)</td>{data.sets.map((s) => <td key={s.id}>{s.difficulty_percent[d] || 0}%</td>)}</tr>)}
          {cos.map((c) => <tr key={c}><td>{c} marks</td>{data.sets.map((s) => <td key={s.id}>{s.co_marks[c] || 0}</td>)}</tr>)}
          <tr><td>Validation</td>{data.sets.map((s) => <td key={s.id}><span className="badge b-green">{s.validation.ok}</span> <span className="badge b-amber">{s.validation.warn}</span> <span className="badge b-red">{s.validation.fail}</span></td>)}</tr>
        </tbody>
      </table></div>
    </div>
  );
}

/* ------------------------------------------------------------------ Export & QR */
function ExportTab({ paper, setPaper, user }) {
  const [busy, run] = useAction();
  const approved = paper.status === "approved";
  const exp = async (kind, fmt) => {
    const r = await run(`${kind}${fmt}`, () => api.post(`/papers/${paper.id}/export?kind=${kind}&fmt=${fmt}`), "Document generated and stored securely");
    if (r) downloadFile(`/documents/${r.data.document_id}/download`, r.data.file_name);
  };
  const verifyUrl = paper.qr_token ? `${window.location.origin}/verify/${paper.qr_token}` : null;
  return (
    <div className="grid g2" style={{ alignItems: "start" }}>
      <div className="card">
        <div className="card-head"><h3>Export in college format</h3></div>
        <div className="card-body stack">
          {!approved && <div className="alert alert-info">Final exports are available after approval. Use <b>Preview PDF</b> while drafting.</div>}
          {[["paper", "Question paper"], ["answer_key", "Answer key & marking scheme"]].map(([k, l]) => (
            <div key={k} className="row between">
              <span className="bold">{l}</span>
              <div className="row">
                <Btn className="btn-sm" busy={busy === `${k}pdf`} disabled={!approved} onClick={() => exp(k, "pdf")}><Icon n="download" /> PDF</Btn>
                <Btn className="btn-sm" busy={busy === `${k}docx`} disabled={!approved} onClick={() => exp(k, "docx")}><Icon n="download" /> DOCX</Btn>
              </div>
            </div>
          ))}
          <div className="row between"><span className="bold">CO–PO mapping report</span>
            <Btn className="btn-sm" busy={busy === "copo_reportpdf"} onClick={() => exp("copo_report", "pdf")}><Icon n="download" /> PDF</Btn></div>
          <div className="small muted">Every export is stored in secure document storage, versioned and logged. See <Link to="/documents">Documents</Link>.</div>
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Authenticity (QR code)</h3></div>
        <div className="card-body stack">
          {approved && verifyUrl ? (
            <>
              <div>The printed paper carries a QR code linking to the public verification page. It shows the subject, exam, set, version and approver, never the questions, and detects changes made after approval.</div>
              <div className="row"><code style={{ wordBreak: "break-all" }}>{verifyUrl}</code></div>
              <div className="row"><a className="btn btn-sm" href={verifyUrl} target="_blank" rel="noreferrer">Open verify page ↗</a></div>
              <div className="small muted">Approved by {paper.approved_by} on {fmtDate(paper.approved_at)}</div>
            </>
          ) : <div className="muted">A QR token is created automatically when the paper is approved.</div>}
          {approved && user.role !== "student" && (
            <div className="row between" style={{ borderTop: "1px solid var(--border)", paddingTop: 12 }}>
              <div><b>Release to students</b><div className="small muted">After the exam, students can see it as a previous paper.</div></div>
              <Btn className="btn-sm" busy={busy === "rel"} onClick={async () => {
                const r = await run("rel", () => api.post(`/papers/${paper.id}/release`));
                if (r) setPaper({ ...paper, released: r.data.released });
              }}>{paper.released ? "Unrelease" : "Release"}</Btn>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
