import { Empty, Loading, PageHeader, useFetch } from "../../components/ui";
import Icon from "../../components/Icon";

const day = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });

/** Student: my exam timetable with my hall and seat number for every paper. */
export default function MyExams() {
  const { data, loading } = useFetch("/student/exams");
  if (loading) return <Loading />;
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader title="My exam timetable" sub="Your papers, halls and seat numbers. Be seated 15 minutes before the start." />
      {!data?.length && <div className="card"><Empty title="No timetable published yet">You will get a notification when the exam timetable is out.</Empty></div>}
      {data?.map((tt) => {
        const next = tt.exams.find((e) => e.date >= today);
        return (
          <div className="stack mb" key={tt.id}>
            <h2>{tt.title}</h2>
            {next && (
              <div className="card card-pad seat-card celebrate" style={{ borderColor: "var(--primary)" }}>
                <Icon n="backpack" style={{ width: 38, height: 38, color: "var(--primary)" }} />
                <div style={{ flex: 1 }}>
                  <div className="small muted">Next exam{next.date === today ? " · TODAY" : ""}</div>
                  <div className="bold" style={{ fontSize: 16 }}>{next.subject_name}</div>
                  <div className="small">{day(next.date)} · {next.session === "FN" ? "Forenoon" : "Afternoon"} {next.start}–{next.end}</div>
                </div>
                {next.seat && <div className="center"><div className="small muted">{next.seat.hall}</div><div className="seat-big">{next.seat.seat}</div></div>}
              </div>
            )}
            <div className="card">
              {tt.exams.map((e) => (
                <div key={e.subject_id} className="exam-row" style={{ opacity: e.date < today ? 0.55 : 1 }}>
                  <div className="exam-date"><b>{new Date(`${e.date}T00:00:00`).getDate()}</b>
                    <span>{new Date(`${e.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", weekday: "short" })}</span></div>
                  <div style={{ minWidth: 0 }}>
                    <div className="bold">{e.subject_name}</div>
                    <div className="small muted">{e.subject_code} · {e.session === "FN" ? "Forenoon" : "Afternoon"} {e.start}–{e.end}</div>
                  </div>
                  <div className="exam-seat">{e.seat ? <><span className="small muted">{e.seat.hall}</span><b>{e.seat.seat}</b></> : <span className="small muted">No seat</span>}</div>
                </div>))}
            </div>
          </div>
        );
      })}
    </>
  );
}
