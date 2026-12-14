import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { AI_NOTE, Btn, Field, PageHeader, TypeLabel, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

/** Module 4 + 17: AI-based question paper generation (single or multi-set). */
export default function GeneratePaper() {
  const nav = useNavigate();
  const toast = useToast();
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const [subject, setSubject] = useState(null);
  const [templates, setTemplates] = useState([]);
  const [form, setForm] = useState({ template_id: "", exam_name: "", exam_date: "", unit_ids: [], ai_percent: 50, sets: 1,
    difficulty_mix: { Easy: 30, Medium: 50, Hard: 20 } });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!subjectId) return;
    api.get(`/subjects/${subjectId}`).then((r) => {
      setSubject(r.data);
      setForm((f) => ({ ...f, unit_ids: r.data.units.map((u) => u.id) }));
    });
    api.get(`/templates?subject_id=${subjectId}`).then((r) => {
      setTemplates(r.data);
      if (r.data[0]) setForm((f) => ({ ...f, template_id: r.data[0].id, difficulty_mix: { Easy: 0, Medium: 0, Hard: 0, ...r.data[0].difficulty_mix } }));
    });
  }, [subjectId]);

  const template = templates.find((t) => t.id === Number(form.template_id));
  const requiredNos = template?.required_units?.length ? template.required_units : (subject?.units || []).map((u) => u.unit_no);
  const selectedNos = (subject?.units || []).filter((u) => form.unit_ids.includes(u.id)).map((u) => u.unit_no);
  const missingRequired = requiredNos.filter((n) => !selectedNos.includes(n));
  const mixTotal = Object.values(form.difficulty_mix).reduce((a, b) => a + Number(b), 0);
  const plan = useMemo(() => template?.sections.map((s) => {
    const ai = Math.round((s.count * form.ai_percent) / 100);
    return { ...s, ai, bank: s.count - ai };
  }) || [], [template, form.ai_percent]);

  async function generate() {
    if (!form.exam_name.trim()) return toast.error("Enter the examination name");
    if (mixTotal !== 100) return toast.error("Difficulty mix must add up to 100%");
    setBusy(true);
    try {
      const r = await api.post("/papers/generate", {
        subject_id: subjectId, template_id: Number(form.template_id), exam_name: form.exam_name, exam_date: form.exam_date || null,
        unit_ids: form.unit_ids, ai_percent: Number(form.ai_percent), sets: Number(form.sets),
        difficulty_mix: Object.fromEntries(Object.entries(form.difficulty_mix).filter(([, v]) => Number(v) > 0)),
      });
      toast.success(`${r.data.papers.length} draft paper(s) created · ${r.data.ai_questions} new AI question(s) to review`);
      nav(`/papers/${r.data.papers[0].id}`);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Generate question paper" sub="Combine approved bank questions with new AI-drafted questions, following the selected blueprint">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={setSubjectId} />
      </PageHeader>
      <div className="grid g3" style={{ alignItems: "start" }}>
        <div className="card span2">
          <div className="card-head"><h3>Paper settings</h3></div>
          <div className="card-body stack">
            <div className="form-grid">
              <Field label="Examination name" className="full">
                <input className="input" placeholder="e.g. Internal Assessment Test 2" value={form.exam_name} onChange={(e) => setForm({ ...form, exam_name: e.target.value })} />
              </Field>
              <Field label="Blueprint">
                <select className="input" value={form.template_id} onChange={(e) => {
                  const t = templates.find((x) => x.id === Number(e.target.value));
                  setForm({ ...form, template_id: e.target.value, difficulty_mix: { Easy: 0, Medium: 0, Hard: 0, ...(t?.difficulty_mix || {}) } });
                }}>
                  {templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </select>
              </Field>
              <Field label="Exam date (optional)"><input className="input" type="date" value={form.exam_date} onChange={(e) => setForm({ ...form, exam_date: e.target.value })} /></Field>
            </div>
            <Field label="Units to include">
              <div className="chip-select">
                {subject?.units.map((u) => {
                  const on = form.unit_ids.includes(u.id);
                  return <button key={u.id} type="button" className={`chip ${on ? "on" : ""}`}
                    onClick={() => setForm({ ...form, unit_ids: on ? form.unit_ids.filter((x) => x !== u.id) : [...form.unit_ids, u.id] })}>
                    Unit {u.unit_no}: {u.title}</button>;
                })}
              </div>
            </Field>
            {missingRequired.length > 0 && (
              <div className="alert alert-warn">This blueprint requires unit(s) {missingRequired.join(", ")}. If you leave them out,
                the paper will fail the syllabus/CO coverage check. Select them, or use a blueprint meant for fewer units.</div>
            )}
            <div className="grid g2">
              <div>
                <div className="label">Difficulty mix (% of marks) <span className={mixTotal === 100 ? "muted" : "error-text"}>= {mixTotal}%</span></div>
                {["Easy", "Medium", "Hard"].map((d) => (
                  <div key={d} className="range-row mt-s"><span>{d}</span>
                    <input type="range" min={0} max={100} step={5} value={form.difficulty_mix[d] || 0}
                      onChange={(e) => setForm({ ...form, difficulty_mix: { ...form.difficulty_mix, [d]: Number(e.target.value) } })} />
                    <span>{form.difficulty_mix[d] || 0}%</span></div>
                ))}
              </div>
              <div>
                <div className="label">Source of questions</div>
                <div className="range-row mt-s"><span>AI share</span>
                  <input type="range" min={0} max={100} step={10} value={form.ai_percent} onChange={(e) => setForm({ ...form, ai_percent: Number(e.target.value) })} />
                  <span>{form.ai_percent}%</span></div>
                <div className="hint">0% = only approved bank questions. If the bank runs short, AI fills the gap.</div>
                <div className="label mt">Number of sets (multi-set, no shared questions)</div>
                <div className="chip-select mt-s">
                  {[1, 2, 3, 4].map((n) => <button key={n} type="button" className={`chip ${form.sets === n ? "on" : ""}`}
                    onClick={() => setForm({ ...form, sets: n })}>{n === 1 ? "Single" : `Sets A–${"ABCD"[n - 1]}`}</button>)}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="stack">
          <div className="card">
            <div className="card-head"><h3>Generation plan</h3></div>
            {template ? (
              <>
                <table className="table">
                  <thead><tr><th>Section</th><th>Qs</th><th>Bank</th><th>AI</th></tr></thead>
                  <tbody>{plan.map((s) => (
                    <tr key={s.name}><td><b>{s.name}</b><div className="small muted">{TypeLabel[s.type]} · {s.marks}m{s.attempt < s.count ? ` · any ${s.attempt}` : ""}</div></td>
                      <td>{s.count}</td><td>{s.bank}</td><td>{s.ai}</td></tr>
                  ))}</tbody>
                </table>
                <div className="card-body small">
                  <div><b>Total:</b> {template.total_marks} marks · {template.duration_minutes} min</div>
                  <div><b>Sets:</b> {form.sets} {form.sets > 1 && "(each set is validated separately)"}</div>
                </div>
              </>
            ) : <div className="empty">Ask the admin to create an exam blueprint.</div>}
          </div>
          <div className="ai-note"><Icon n="ai" /> {AI_NOTE} New AI questions are saved as <b>drafts</b>; approve them before submitting the paper.</div>
          <Btn className="btn-ai" style={{ height: 44 }} busy={busy} disabled={!template || !form.unit_ids.length} onClick={generate}>
            {busy ? "Generating… (AI may take up to a minute)" : <><Icon n="ai" /> Generate draft paper</>}
          </Btn>
        </div>
      </div>
    </>
  );
}
