import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import { Btn, ErrorBox, Loading, useConfirm, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

/** Module 13: timed online test with autosave, countdown and auto-submit
 *  (the server also enforces the deadline, so closing the browser does not help). */
export default function TakeTest() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const confirm = useConfirm();
  const [att, setAtt] = useState(null);
  const [error, setError] = useState("");
  const [answers, setAnswers] = useState({});
  const [current, setCurrent] = useState(0);
  const [left, setLeft] = useState(null);
  const [saved, setSaved] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const dirty = useRef(false);
  const offset = useRef(0); // server clock minus browser clock
  const submittedRef = useRef(false);

  useEffect(() => {
    api.post(`/student/tests/${id}/start`).then((r) => {
      offset.current = new Date(r.data.server_time).getTime() - Date.now();
      setAtt(r.data);
      setAnswers(Object.fromEntries(r.data.questions.map((q) => [q.question_id, { answer_text: q.answer_text || "", selected_option: q.selected_option }])));
    }).catch((e) => setError(errMsg(e)));
  }, [id]);

  const payload = useCallback(() => ({
    answers: Object.entries(answers).map(([qid, a]) => ({ question_id: Number(qid), answer_text: a.answer_text || null,
      selected_option: a.selected_option ?? null })),
  }), [answers]);

  const submit = useCallback(async (auto = false) => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    try {
      const r = await api.post(`/student/attempts/${att.attempt_id}/submit`, payload());
      toast.success(auto ? "Time is over. Your test was submitted automatically." : "Test submitted");
      if (r.data.new_badges?.length) toast.success(`New badge earned! See “Progress & badges”.`);
    } catch (e) {
      toast.info(errMsg(e));
    }
    nav("/my/results");
  }, [att, payload, nav, toast]);

  // countdown
  useEffect(() => {
    if (!att?.deadline) return;
    const tick = () => {
      const ms = new Date(att.deadline).getTime() - (Date.now() + offset.current);
      setLeft(Math.max(0, Math.floor(ms / 1000)));
      if (ms <= 0) submit(true);
    };
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [att, submit]);

  // autosave every 30 seconds
  useEffect(() => {
    if (!att) return;
    const t = setInterval(async () => {
      if (!dirty.current || submittedRef.current) return;
      try {
        await api.put(`/student/attempts/${att.attempt_id}/answers`, payload());
        dirty.current = false;
        setSaved(new Date());
      } catch (e) {
        if (e.response?.status === 409) { toast.info(errMsg(e)); nav("/my/results"); }
      }
    }, 30000);
    return () => clearInterval(t);
  }, [att, payload, nav, toast]);

  // warn before closing the tab
  useEffect(() => {
    const h = (e) => { if (!submittedRef.current) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, []);

  if (error) return <ErrorBox error={error} />;
  if (!att) return <Loading text="Preparing your test…" />;

  const q = att.questions[current];
  const set = (patch) => { dirty.current = true; setAnswers({ ...answers, [q.question_id]: { ...answers[q.question_id], ...patch } }); };
  const isDone = (qq) => { const a = answers[qq.question_id]; return a && (a.selected_option != null || (a.answer_text || "").trim()); };
  const fmt = (s) => `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  const done = att.questions.filter(isDone).length;

  return (
    <>
      <div className="exam-bar">
        <div><b>{att.title}</b><div className="small muted">{done}/{att.questions.length} answered{saved && ` · saved ${saved.toLocaleTimeString()}`}</div></div>
        {left != null && <div className={`timer ${left < 300 ? "low" : ""}`}>⏱ {fmt(left)}</div>}
        <Btn className="btn-primary" busy={submitting} onClick={async () => {
          if (await confirm({ title: "Submit test", message: `You have answered ${done} of ${att.questions.length} questions. Submit now? You cannot change answers after submitting.`, confirmText: "Submit" })) submit(false);
        }}>Submit test</Btn>
      </div>
      <div className="grid g3" style={{ alignItems: "start" }}>
        <div className="card span2">
          <div className="card-head"><b>Question {current + 1} of {att.questions.length}</b><span className="badge">{q.marks} mark{q.marks > 1 ? "s" : ""}</span></div>
          <div className="card-body">
            {q.section && <div className={`alert ${q.attempt < q.count ? "alert-warn" : "alert-info"} small mb`}>
              <b>{q.section}</b>{q.instruction ? ` – ${q.instruction}` : ""}{q.attempt < q.count ? ` (only your best ${q.attempt} of ${q.count} answers in this part are counted)` : ""}
            </div>}
            <div className="pre" style={{ fontSize: 15 }}>{q.text}</div>
            {q.type === "mcq" ? (
              <div className="mt">{q.options.map((o) => (
                <label key={o.index} className={`opt ${answers[q.question_id]?.selected_option === o.index ? "selected" : ""}`}>
                  <input type="radio" name={`q${q.question_id}`} checked={answers[q.question_id]?.selected_option === o.index}
                    onChange={() => set({ selected_option: o.index })} /> {o.text}
                </label>
              ))}</div>
            ) : (
              <textarea className="input mt" style={{ minHeight: q.type === "long" ? 280 : 120 }} placeholder="Type your answer here…"
                value={answers[q.question_id]?.answer_text || ""} onChange={(e) => set({ answer_text: e.target.value })} />
            )}
            <div className="row between mt">
              <button className="btn" disabled={current === 0} onClick={() => setCurrent(current - 1)}>‹ Previous</button>
              <button className="btn" disabled={current === att.questions.length - 1} onClick={() => setCurrent(current + 1)}>Next ›</button>
            </div>
          </div>
        </div>
        <div className="card card-pad">
          <div className="label mb">Questions</div>
          <div className="qnav">
            {att.questions.map((qq, i) => (
              <button key={qq.question_id} className={`${isDone(qq) ? "done" : ""} ${i === current ? "current" : ""}`} onClick={() => setCurrent(i)}>{i + 1}</button>
            ))}
          </div>
          <div className="small muted mt">Answers are saved automatically every 30 seconds. The test is submitted automatically when the timer reaches zero.</div>
        </div>
      </div>
    </>
  );
}
