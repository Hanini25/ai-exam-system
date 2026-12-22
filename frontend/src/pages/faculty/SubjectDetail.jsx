import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { downloadFile } from "../../api/client";
import { AI_NOTE, Btn, Empty, ErrorBox, Field, fmtDate, Loading, Modal, PageHeader, Tabs, useAction, useConfirm,
  useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

/** Module 3 (syllabus, units, topics) + COs + CO-PO matrix for one subject. */
export default function SubjectDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const canEdit = user.role === "admin" || user.role === "faculty";
  const { data: subject, loading, error, reload } = useFetch(`/subjects/${id}`);
  const [tab, setTab] = useState("units");
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  return (
    <>
      <PageHeader crumb={<Link to="/subjects">Subjects</Link>} title={`${subject.code} – ${subject.name}`}
        sub={`${subject.programme} · ${subject.semester} · ${subject.credits} credits`}>
        <Link className="btn" to="/questions">Question bank</Link>
        {user.role === "admin" && <DeleteSubject subject={subject} />}
      </PageHeader>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "units", label: `Units & topics (${subject.units.length})` },
        { key: "cos", label: `Course Outcomes (${subject.course_outcomes.length})` }, { key: "matrix", label: "CO–PO matrix" },
        { key: "syllabus", label: "Syllabus documents" }]} />
      {tab === "units" && <Units subject={subject} reload={reload} canEdit={canEdit} />}
      {tab === "cos" && <COs subject={subject} reload={reload} canEdit={canEdit} />}
      {tab === "matrix" && <Matrix subjectId={id} canEdit={canEdit} />}
      {tab === "syllabus" && <Syllabus subjectId={id} canEdit={canEdit} onApplied={() => { reload(); setTab("units"); }} />}
    </>
  );
}

function Units({ subject, reload, canEdit }) {
  const [busy, run] = useAction();
  const confirm = useConfirm();
  const [newTopic, setNewTopic] = useState({});
  const [unitForm, setUnitForm] = useState(null);

  const saveUnit = async () => {
    const body = { unit_no: Number(unitForm.unit_no), title: unitForm.title };
    if (await run("unit", () => (unitForm.id ? api.put(`/units/${unitForm.id}`, body) : api.post(`/subjects/${subject.id}/units`, body)), "Unit saved")) {
      setUnitForm(null);
      reload();
    }
  };
  return (
    <div className="stack">
      {canEdit && <div><button className="btn btn-primary btn-sm" onClick={() => setUnitForm({ unit_no: subject.units.length + 1, title: "" })}>+ Add unit</button>
        <span className="small muted" style={{ marginLeft: 10 }}>Tip: upload the syllabus and let AI propose units and topics.</span></div>}
      {!subject.units.length && <Empty title="No units yet">Add units manually or use the Syllabus documents tab.</Empty>}
      <div className="grid g2">
        {subject.units.map((u) => (
          <div className="card" key={u.id}>
            <div className="card-head">
              <h3>Unit {u.unit_no}: {u.title}</h3>
              {canEdit && <div className="row">
                <button className="btn btn-xs" onClick={() => setUnitForm(u)}>Edit</button>
                <button className="btn btn-xs btn-danger" onClick={async () => {
                  if (await confirm({ message: `Delete Unit ${u.unit_no}?`, danger: true }))
                    if (await run("del", () => api.delete(`/units/${u.id}`), "Unit deleted")) reload();
                }}>Delete</button></div>}
            </div>
            <div className="card-body">
              <div className="chip-select">
                {u.topics.map((t) => (
                  <span key={t.id} className="badge" style={{ padding: "4px 10px" }}>{t.title}
                    {canEdit && <button className="btn-ghost" style={{ border: "none", background: "none", cursor: "pointer", color: "#94a3b8" }}
                      onClick={async () => { if (await run("dt", () => api.delete(`/topics/${t.id}`))) reload(); }} aria-label="Delete topic"><Icon n="x" /></button>}
                  </span>
                ))}
                {!u.topics.length && <span className="muted small">No topics</span>}
              </div>
              {canEdit && (
                <div className="row mt-s">
                  <input className="input input-sm" placeholder="New topic" value={newTopic[u.id] || ""}
                    onChange={(e) => setNewTopic({ ...newTopic, [u.id]: e.target.value })} style={{ flex: 1 }} />
                  <button className="btn btn-sm" disabled={!newTopic[u.id]} onClick={async () => {
                    if (await run("t", () => api.post(`/units/${u.id}/topics`, { title: newTopic[u.id] }))) {
                      setNewTopic({ ...newTopic, [u.id]: "" });
                      reload();
                    }
                  }}>Add</button>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      {unitForm && (
        <Modal title={unitForm.id ? "Edit unit" : "Add unit"} onClose={() => setUnitForm(null)}
          footer={<><button className="btn" onClick={() => setUnitForm(null)}>Cancel</button>
            <Btn className="btn-primary" busy={busy === "unit"} onClick={saveUnit}>Save</Btn></>}>
          <div className="form-grid">
            <Field label="Unit number"><input className="input" type="number" value={unitForm.unit_no} onChange={(e) => setUnitForm({ ...unitForm, unit_no: e.target.value })} /></Field>
            <Field label="Title"><input className="input" value={unitForm.title} onChange={(e) => setUnitForm({ ...unitForm, title: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </div>
  );
}

function COs({ subject, reload, canEdit }) {
  const [form, setForm] = useState(null);
  const [busy, run] = useAction();
  const confirm = useConfirm();
  const save = async () => {
    const body = { co_code: form.co_code, description: form.description };
    if (await run("co", () => (form.id ? api.put(`/cos/${form.id}`, body) : api.post(`/subjects/${subject.id}/cos`, body)), "Saved")) {
      setForm(null);
      reload();
    }
  };
  return (
    <div className="card">
      <div className="card-head"><h3>Course Outcomes</h3>
        {canEdit && <button className="btn btn-primary btn-sm" onClick={() => setForm({ co_code: `CO${subject.course_outcomes.length + 1}`, description: "" })}>+ Add CO</button>}</div>
      <table className="table">
        <thead><tr><th style={{ width: 80 }}>Code</th><th>Statement (students will be able to…)</th><th /></tr></thead>
        <tbody>
          {subject.course_outcomes.map((c) => (
            <tr key={c.id}><td className="bold">{c.co_code}</td><td>{c.description}</td>
              <td className="nowrap">{canEdit && <>
                <button className="btn btn-xs" onClick={() => setForm(c)}>Edit</button>{" "}
                <button className="btn btn-xs btn-danger" onClick={async () => {
                  if (await confirm({ message: `Delete ${c.co_code}?`, danger: true }))
                    if (await run("d", () => api.delete(`/cos/${c.id}`), "Deleted")) reload();
                }}>Delete</button></>}</td></tr>
          ))}
        </tbody>
      </table>
      {form && (
        <Modal title={form.id ? "Edit CO" : "Add CO"} onClose={() => setForm(null)}
          footer={<><button className="btn" onClick={() => setForm(null)}>Cancel</button><Btn className="btn-primary" busy={busy === "co"} onClick={save}>Save</Btn></>}>
          <div className="stack">
            <Field label="Code"><input className="input" value={form.co_code} onChange={(e) => setForm({ ...form, co_code: e.target.value.toUpperCase() })} /></Field>
            <Field label="Statement"><textarea className="input" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          </div>
        </Modal>
      )}
    </div>
  );
}

function Matrix({ subjectId, canEdit }) {
  const { data, loading, reload } = useFetch(`/subjects/${subjectId}/matrix`);
  const [cells, setCells] = useState({});
  const [busy, run] = useAction();
  useEffect(() => {
    if (data) setCells(Object.fromEntries(data.cells.map((c) => [`${c.co_id}-${c.po_id}`, c.strength])));
  }, [data]);
  if (loading || !data) return <Loading />;
  if (!data.pos.length) return <Empty title="No Programme Outcomes defined">Ask the admin to add POs for this programme.</Empty>;
  const save = () => run("save", () => api.put(`/subjects/${subjectId}/matrix`, {
    cells: Object.entries(cells).map(([k, v]) => { const [co_id, po_id] = k.split("-").map(Number); return { co_id, po_id, strength: Number(v) || 0 }; }),
  }), "CO–PO matrix saved").then((ok) => ok && reload());
  return (
    <div className="card">
      <div className="card-head">
        <div><h3>CO–PO mapping matrix</h3><div className="small muted">3 = High, 2 = Medium, 1 = Low, – = not mapped</div></div>
        {canEdit && <Btn className="btn-primary btn-sm" busy={busy === "save"} onClick={save}>Save matrix</Btn>}
      </div>
      <div className="table-wrap">
        <table className="table matrix">
          <thead><tr><th>CO \ PO</th>{data.pos.map((p) => <th key={p.id} title={p.description}>{p.po_code}</th>)}</tr></thead>
          <tbody>
            {data.cos.map((c) => (
              <tr key={c.id}>
                <td className="bold" title={c.description} style={{ textAlign: "left" }}>{c.co_code}</td>
                {data.pos.map((p) => {
                  const k = `${c.id}-${p.id}`;
                  const v = cells[k] || 0;
                  return (
                    <td key={p.id} className={v ? `lvl-${v}` : ""}>
                      {canEdit ? (
                        <select value={v} onChange={(e) => setCells({ ...cells, [k]: Number(e.target.value) })}>
                          <option value={0}>–</option><option value={1}>1</option><option value={2}>2</option><option value={3}>3</option>
                        </select>
                      ) : (v || "–")}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card-body small muted">
        {data.pos.map((p) => <div key={p.id}><b>{p.po_code}</b>: {p.description}</div>)}
      </div>
    </div>
  );
}

function Syllabus({ subjectId, canEdit, onApplied }) {
  const { data, loading, reload } = useFetch(`/subjects/${subjectId}/syllabus`);
  const [file, setFile] = useState(null);
  const [meta, setMeta] = useState({ version: "2026", regulation: "" });
  const [proposal, setProposal] = useState(null);
  const [busy, run] = useAction();

  const upload = async () => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("version", meta.version);
    fd.append("regulation", meta.regulation);
    if (await run("up", () => api.post(`/subjects/${subjectId}/syllabus`, fd), "Syllabus uploaded and text extracted")) {
      setFile(null);
      reload();
    }
  };
  const extract = async (vid) => {
    const r = await run(`ex${vid}`, () => api.post(`/syllabus/${vid}/extract-units`));
    if (r) setProposal(r.data.units);
  };
  const apply = async () => {
    if (await run("apply", () => api.post(`/subjects/${subjectId}/units/apply`, { units: proposal, replace: false }), "Units and topics saved")) {
      setProposal(null);
      onApplied();
    }
  };

  if (loading) return <Loading />;
  return (
    <div className="stack">
      {canEdit && (
        <div className="card card-pad">
          <h3>Upload syllabus</h3>
          <div className="row mt-s">
            <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files[0])} />
            <input className="input" style={{ width: 120 }} placeholder="Version" value={meta.version} onChange={(e) => setMeta({ ...meta, version: e.target.value })} />
            <input className="input" style={{ width: 180 }} placeholder="Regulation (e.g. N-Scheme)" value={meta.regulation}
              onChange={(e) => setMeta({ ...meta, regulation: e.target.value })} />
            <Btn className="btn-primary" busy={busy === "up"} disabled={!file} onClick={upload}>Upload</Btn>
          </div>
          <div className="hint mt-s">PDF, DOCX or TXT. Text is extracted automatically; scanned images cannot be read.</div>
        </div>
      )}
      <div className="card">
        <div className="card-head"><h3>Versions</h3></div>
        {!data?.length ? <Empty title="No syllabus uploaded" /> : (
          <table className="table">
            <thead><tr><th>Version</th><th>File</th><th>Uploaded</th><th>Text</th><th /></tr></thead>
            <tbody>
              {data.map((v) => (
                <tr key={v.id}>
                  <td><b>{v.version}</b> {v.regulation && <span className="muted">({v.regulation})</span>} {v.is_active && <span className="badge b-green">Active</span>}</td>
                  <td>{v.original_name}</td><td className="small">{fmtDate(v.uploaded_at)}</td>
                  <td className="small muted">{v.text_length} characters</td>
                  <td className="nowrap">
                    <button className="btn btn-xs" onClick={() => downloadFile(`/syllabus/${v.id}/download`, v.original_name)}>Download</button>{" "}
                    {canEdit && <Btn className="btn-ai btn-xs" busy={busy === `ex${v.id}`} onClick={() => extract(v.id)}><Icon n="ai" /> AI: extract units</Btn>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {proposal && (
        <Modal size="lg" title="AI proposal: units and topics" onClose={() => setProposal(null)}
          footer={<><button className="btn" onClick={() => setProposal(null)}>Discard</button>
            <Btn className="btn-primary" busy={busy === "apply"} onClick={apply}>Save confirmed units</Btn></>}>
          <div className="ai-note mb"><Icon n="ai" /> {AI_NOTE} Existing units with the same number are updated and new topics are added.</div>
          {proposal.map((u, i) => (
            <div key={i} className="card card-pad mb">
              <div className="row">
                <input className="input input-sm" type="number" style={{ width: 70 }} value={u.unit_no}
                  onChange={(e) => setProposal(proposal.map((x, j) => (j === i ? { ...x, unit_no: Number(e.target.value) } : x)))} />
                <input className="input input-sm" style={{ flex: 1 }} value={u.title}
                  onChange={(e) => setProposal(proposal.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} />
                <button className="btn btn-xs btn-danger" onClick={() => setProposal(proposal.filter((_, j) => j !== i))}>Remove</button>
              </div>
              <textarea className="input mt-s" style={{ minHeight: 60 }} value={u.topics.join("\n")}
                onChange={(e) => setProposal(proposal.map((x, j) => (j === i ? { ...x, topics: e.target.value.split("\n").filter((t) => t.trim()) } : x)))} />
              <div className="hint">One topic per line</div>
            </div>
          ))}
        </Modal>
      )}
    </div>
  );
}


/** Admin: delete a subject (only when it has no questions; units, topics and COs go with it). */
function DeleteSubject({ subject }) {
  const confirm = useConfirm();
  const nav = useNavigate();
  const [busy, run] = useAction();
  return (
    <Btn className="btn-danger" busy={busy === "del"} onClick={async () => {
      if (!(await confirm({ title: `Delete ${subject.code}?`, danger: true, confirmText: "Delete",
        message: `${subject.name} will be deleted with its units, topics and COs. Subjects that still have questions `
          + "cannot be deleted (delete the questions first). This cannot be undone." }))) return;
      if (await run("del", () => api.delete(`/subjects/${subject.id}`), "Subject deleted")) nav("/subjects");
    }}><Icon n="trash" /> Delete subject</Btn>
  );
}

