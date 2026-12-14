import { useEffect, useState } from "react";
import api from "../../api/client";
import AIEngineCard from "../../components/AIEngineCard";
import { Btn, Field, Loading, PageHeader, useAction, useFetch } from "../../components/ui";

/** Admin-configurable thresholds and college details (nothing is hard-coded). */
export default function Settings() {
  const { data, loading } = useFetch("/settings");
  const [values, setValues] = useState({});
  const [busy, run] = useAction();
  useEffect(() => {
    if (data) setValues(Object.fromEntries(data.map((s) => [s.key, s.value])));
  }, [data]);

  if (loading || !data) return <Loading />;
  const groups = [
    ["College details (printed on papers)", ["college_name", "college_address", "department_name"]],
    ["CO–PO attainment", ["co_target_percent", "attainment_level_bands"]],
    ["Similarity checker", ["similarity_duplicate", "similarity_similar"]],
    ["Validation", ["mix_tolerance_percent", "repeat_lookback_papers"]],
    ["Student analytics", ["weak_topic_threshold", "support_threshold"]],
  ];
  const desc = Object.fromEntries(data.map((s) => [s.key, s.description]));

  return (
    <>
      <PageHeader title="Settings" sub="Thresholds used by validation, similarity, attainment and analytics">
        <Btn className="btn-primary" busy={busy === "save"} onClick={() => run("save", () => api.put("/settings", { values }), "Settings saved")}>
          Save settings</Btn>
      </PageHeader>
      <AIEngineCard />
      <div className="grid g2">
        {groups.map(([title, keys]) => (
          <div className="card" key={title}>
            <div className="card-head"><h3>{title}</h3></div>
            <div className="card-body stack">
              {keys.map((k) => (
                <Field key={k} label={k.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase())} hint={desc[k]}>
                  <input className="input" value={values[k] ?? ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />
                </Field>
              ))}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
