import { useState } from "react";
import api from "../../api/client";
import { useSubjects } from "../../components/SubjectSelect";
import { Btn, Empty, Field, Loading, Modal, PageHeader, TypeLabel, useAction, useConfirm, useFetch } from "../../components/ui";
import Icon from "../../components/Icon";

const BLANK = {
  name: "", subject_id: "", total_marks: 50, duration_minutes: 120, instructions: "",
  sections: [{ name: "PART A", type: "mcq", count: 10, attempt: 10, marks: 1, instruction: "Answer all questions" }],
  required_units: [], difficulty_mix: { Easy: 30, Medium: 50, Hard: 20 }, bloom_mix: {}, require_all_cos: false,
};
const BLOOMS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"];

/** Module 2/5: exam blueprint builder. */
export default function Templates() {
  const { data, loading, reload } = useFetch("/templates");
  const subjects = useSubjects();
  const [edit, setEdit] = useState(null);
  const [busy, run] = useAction();
  const confirm = useConfirm();

  const computed = edit ? edit.sections.reduce((s, x) => s + Number(x.attempt || x.count) * Number(x.marks), 0) : 0;
  const mixSum = (m) => Object.values(m || {}).reduce((a, b) => a + Number(b || 0), 0);

  function setSec(i, patch) {
    setEdit({ ...edit, sections: edit.sections.map((s, j) => (j === i ? { ...s, ...patch } : s)) });
  }

  async function save() {
    const body = {
      ...edit, subject_id: edit.subject_id ? Number(edit.subject_id) : null,
      total_marks: Number(edit.total_marks), duration_minutes: Number(edit.duration_minutes),
      sections: edit.sections.map((s) => ({ ...s, count: Number(s.count), attempt: Number(s.attempt || s.count), marks: Number(s.marks) })),
      required_units: String(edit.required_units_text ?? edit.required_units.join(",")).split(",").map((x) => Number(x.trim())).filter(Boolean),
      difficulty_mix: Object.fromEntries(Object.entries(edit.difficulty_mix).filter(([, v]) => Number(v) > 0).map(([k, v]) => [k, Number(v)])),
      bloom_mix: Object.fromEntries(Object.entries(edit.bloom_mix || {}).filter(([, v]) => Number(v) > 0).map(([k, v]) => [k, Number(v)])),
    };
    delete body.required_units_text;
    delete body.computed_total;
    const ok = await run("save", () => (edit.id ? api.put(`/templates/${edit.id}`, body) : api.post("/templates", body)), "Blueprint saved");
    if (ok) {
      setEdit(null);
      reload();
    }
  }

  async function remove(t) {
    if (await confirm({ message: `Delete blueprint "${t.name}"?`, danger: true, confirmText: "Delete" }))
      if (await run("del", () => api.delete(`/templates/${t.id}`), "Deleted")) reload();
  }

  return (
    <>
      <PageHeader title="Examination blueprints" sub="Sections, marks, choice rules, unit coverage and difficulty / Bloom's mix used for generation and validation">
        <button className="btn btn-primary" onClick={() => setEdit(structuredClone(BLANK))}>+ New blueprint</button>
      </PageHeader>
      {loading ? <Loading /> : !data?.length ? <Empty title="No blueprints yet" /> : (
        <div className="grid g2">
          {data.map((t) => (
            <div className="card" key={t.id}>
              <div className="card-head">
                <div><h3>{t.name}</h3><div className="small muted">{t.total_marks} marks · {t.duration_minutes} min
                  {t.subject_id ? " · subject-specific" : " · all subjects"}</div></div>
                <div className="row">
                  <button className="btn btn-sm" onClick={() => setEdit({ ...structuredClone(t), required_units_text: t.required_units.join(",") })}>Edit</button>
                  <button className="btn btn-sm btn-danger" onClick={() => remove(t)}>Delete</button>
                </div>
              </div>
              <table className="table">
                <thead><tr><th>Section</th><th>Type</th><th>Questions</th><th>Answer</th><th>Marks</th><th>Total</th></tr></thead>
                <tbody>
                  {t.sections.map((s) => (
                    <tr key={s.name}><td className="bold">{s.name}</td><td>{TypeLabel[s.type]}</td><td>{s.count}</td>
                      <td>{s.attempt < s.count ? `any ${s.attempt}` : "all"}</td><td>{s.marks}</td><td>{s.attempt * s.marks}</td></tr>
                  ))}
                </tbody>
              </table>
              <div className="card-body small">
                <div><b>Difficulty mix:</b> {Object.entries(t.difficulty_mix).map(([k, v]) => `${k} ${v}%`).join(", ") || "not set"}</div>
                <div><b>Required units:</b> {t.required_units.join(", ") || "all units of the subject"}</div>
                <div><b>All COs required:</b> {t.require_all_cos ? "Yes" : "No (warning only)"}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {edit && (
        <Modal size="lg" title={edit.id ? "Edit blueprint" : "New blueprint"} onClose={() => setEdit(null)}
          footer={<>
            <span className={`small ${computed === Number(edit.total_marks) ? "muted" : "error-text"}`} style={{ marginRight: "auto" }}>
              Sections add up to <b>{computed}</b> of {edit.total_marks} marks</span>
            <button className="btn" onClick={() => setEdit(null)}>Cancel</button>
            <Btn className="btn-primary" busy={busy === "save"} onClick={save}>Save blueprint</Btn></>}>
          <div className="form-grid">
            <Field label="Blueprint name" className="full"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="Total marks"><input className="input" type="number" value={edit.total_marks} onChange={(e) => setEdit({ ...edit, total_marks: e.target.value })} /></Field>
            <Field label="Duration (minutes)"><input className="input" type="number" value={edit.duration_minutes} onChange={(e) => setEdit({ ...edit, duration_minutes: e.target.value })} /></Field>
            <Field label="Subject (optional)">
              <select className="input" value={edit.subject_id || ""} onChange={(e) => setEdit({ ...edit, subject_id: e.target.value })}>
                <option value="">All subjects</option>
                {subjects.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}</option>)}
              </select>
            </Field>
            <Field label="Required units" hint="Comma separated, e.g. 1,2,3. Blank = all units">
              <input className="input" value={edit.required_units_text ?? edit.required_units.join(",")}
                onChange={(e) => setEdit({ ...edit, required_units_text: e.target.value })} /></Field>
            <Field label="General instructions" className="full"><textarea className="input" style={{ minHeight: 60 }} value={edit.instructions || ""}
              onChange={(e) => setEdit({ ...edit, instructions: e.target.value })} /></Field>
          </div>

          <h3 className="mt">Sections</h3>
          <table className="table mt-s">
            <thead><tr><th>Name</th><th>Type</th><th>Questions</th><th>Answer</th><th>Marks each</th><th>Instruction</th><th /></tr></thead>
            <tbody>
              {edit.sections.map((s, i) => (
                <tr key={i}>
                  <td><input className="input input-sm" style={{ width: 90 }} value={s.name} onChange={(e) => setSec(i, { name: e.target.value })} /></td>
                  <td><select className="input input-sm" value={s.type} onChange={(e) => setSec(i, { type: e.target.value })}>
                    {Object.entries(TypeLabel).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
                  <td><input className="input input-sm" type="number" style={{ width: 64 }} value={s.count} onChange={(e) => setSec(i, { count: e.target.value })} /></td>
                  <td><input className="input input-sm" type="number" style={{ width: 64 }} value={s.attempt} onChange={(e) => setSec(i, { attempt: e.target.value })} /></td>
                  <td><input className="input input-sm" type="number" style={{ width: 64 }} value={s.marks} onChange={(e) => setSec(i, { marks: e.target.value })} /></td>
                  <td><input className="input input-sm" value={s.instruction || ""} onChange={(e) => setSec(i, { instruction: e.target.value })} /></td>
                  <td><button className="btn btn-xs btn-danger" onClick={() => setEdit({ ...edit, sections: edit.sections.filter((_, j) => j !== i) })} aria-label="Remove section"><Icon n="x" /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <button className="btn btn-sm mt-s" onClick={() => setEdit({ ...edit, sections: [...edit.sections,
            { name: `PART ${"ABCDEFG"[edit.sections.length]}`, type: "short", count: 5, attempt: 5, marks: 2, instruction: "" }] })}>+ Add section</button>

          <div className="grid g2 mt">
            <div>
              <h3>Difficulty mix (% of marks) <span className={`small ${mixSum(edit.difficulty_mix) === 100 ? "muted" : "error-text"}`}>= {mixSum(edit.difficulty_mix)}%</span></h3>
              {["Easy", "Medium", "Hard"].map((d) => (
                <div key={d} className="range-row mt-s"><span>{d}</span>
                  <input type="range" min={0} max={100} step={5} value={edit.difficulty_mix[d] || 0}
                    onChange={(e) => setEdit({ ...edit, difficulty_mix: { ...edit.difficulty_mix, [d]: Number(e.target.value) } })} />
                  <span>{edit.difficulty_mix[d] || 0}%</span></div>
              ))}
            </div>
            <div>
              <h3>Bloom's mix (optional) <span className="small muted">= {mixSum(edit.bloom_mix)}%</span></h3>
              {BLOOMS.map((b) => (
                <div key={b} className="range-row mt-s"><span>{b}</span>
                  <input type="range" min={0} max={100} step={5} value={(edit.bloom_mix || {})[b] || 0}
                    onChange={(e) => setEdit({ ...edit, bloom_mix: { ...(edit.bloom_mix || {}), [b]: Number(e.target.value) } })} />
                  <span>{(edit.bloom_mix || {})[b] || 0}%</span></div>
              ))}
            </div>
          </div>
          <label className="check mt"><input type="checkbox" checked={edit.require_all_cos}
            onChange={(e) => setEdit({ ...edit, require_all_cos: e.target.checked })} /> Every Course Outcome must be assessed (otherwise a warning only)</label>
        </Modal>
      )}
    </>
  );
}
