import { useState } from "react";
import api, { errMsg } from "../../api/client";
import { Btn, ErrorBox, Field, Loading, PageHeader, useConfirm, useFetch, useToast } from "../../components/ui";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/** Admin: where is the data stored? Move everything to a free cloud database (Neon PostgreSQL) in one click. */
export default function Database() {
  const toast = useToast();
  const confirm = useConfirm();
  const { data, loading, error, reload } = useFetch("/admin/database");
  const [url, setUrl] = useState("");
  const [show, setShow] = useState(false);
  const [tested, setTested] = useState(null);
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(null);
  const [done, setDone] = useState(null);

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cur = data.current;

  async function waitForRestart(cloud) {
    setBusy("restart");
    for (let i = 0; i < 40; i++) {
      await wait(1500);
      try {
        const h = await api.get("/health", { timeout: 4000 });
        if (/Cloud/.test(h.data.database) === cloud) { setBusy(null); reload(); return true; }
      } catch { /* server is restarting */ }
    }
    setBusy(null);
    toast.error("The app did not come back. Close the window and open AI Exam System again.");
    return false;
  }

  async function test() {
    setBusy("test"); setTested(null);
    try { const r = await api.post("/admin/database/test", { url }); setTested(r.data); }
    catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(null); }
  }

  async function move() {
    if (!(await confirm({ title: "Move all data to the cloud", confirmText: "Move now",
      message: `All ${data.total_rows.toLocaleString()} records (users, questions, papers, tests, marks, photos and files) will be copied to ${tested.label}. The local copy on this computer is kept as a backup. Continue?` }))) return;
    setBusy("move");
    try {
      const r = await api.post("/admin/database/move-to-cloud", { url, overwrite }, { timeout: 600000 });
      setDone(r.data);
      setUrl(""); setTested(null);
      if (await waitForRestart(true)) toast.success("Your data is now stored in the cloud ☁️");
    } catch (e) { toast.error(errMsg(e)); setBusy(null); }
  }

  async function useLocal() {
    if (!(await confirm({ title: "Use the local copy", confirmText: "Switch",
      message: "The app will use the local database on this computer again. Changes made while using the cloud are NOT copied back. Continue?" }))) return;
    setBusy("local");
    try { await api.post("/admin/database/use-local"); if (await waitForRestart(false)) toast.success("Using the local database"); }
    catch (e) { toast.error(errMsg(e)); setBusy(null); }
  }

  return (
    <>
      <PageHeader title="Cloud database" sub="See where all the data of the system is stored, and move it to a secure cloud database." />

      <div className="grid g3 mb" style={{ alignItems: "start" }}>
        <div className={`card card-pad span2 db-status ${cur.cloud ? "is-cloud" : ""}`}>
          <div className="db-icon">{cur.cloud ? "☁️" : "💻"}</div>
          <div>
            <div className="small muted">Your data is stored in</div>
            <h2 style={{ margin: "2px 0" }}>{cur.label}</h2>
            {cur.host && <div className="small muted">{cur.host}{cur.database ? ` · ${cur.database}` : ""}</div>}
            <div className="small mt-s">{cur.cloud
              ? "✅ Safe in the cloud: the data survives even if this computer is lost, and the online version of the app can use the same data."
              : "⚠️ Only on this computer. If the computer is lost or damaged, the data is lost too."}</div>
          </div>
        </div>
        <div className="card card-pad">
          <b>What is stored</b>
          <table className="table small mt-s"><tbody>
            {data.summary.map((s) => <tr key={s.label}><td>{s.label}</td><td style={{ textAlign: "right" }}><b>{s.count.toLocaleString()}</b></td></tr>)}
            <tr><td><b>All records</b></td><td style={{ textAlign: "right" }}><b>{data.total_rows.toLocaleString()}</b></td></tr>
          </tbody></table>
        </div>
      </div>

      {done && (
        <div className="alert alert-success mb">☁️ Copied <b>{done.rows.toLocaleString()}</b> records from {done.tables} tables to {done.now.label} and checked every table. {busy === "restart" ? "Restarting the app…" : "The app now uses the cloud database."}</div>
      )}

      {busy === "restart" && <div className="card card-pad mb" style={{ textAlign: "center" }}><span className="spinner" /> Restarting the app with the new database… (a few seconds)</div>}

      {!cur.cloud && busy !== "restart" && (
        <div className="card card-pad">
          <h3 style={{ marginTop: 0 }}>Move all data to the cloud (free)</h3>
          <ol className="steps">
            <li>Open <a href="https://neon.com" target="_blank" rel="noreferrer"><b>neon.com</b></a> → <b>Sign up</b> (free, no card) → <b>Create project</b>: name <code>ai-exam</code>, region <b>AWS Asia Pacific (Singapore)</b>.</li>
            <li>On the project page click <b>Connect</b> → copy the <b>connection string</b> (it starts with <code>postgresql://</code>).</li>
            <li>Paste it below, press <b>Test connection</b>, then <b>Move all data to the cloud</b>.</li>
          </ol>
          <Field label="Cloud database link (connection string)" hint="Saved only on this computer (backend/.env). Never share it – it contains the database password.">
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <input className="input" type={show ? "text" : "password"} autoComplete="off" spellCheck={false} value={url}
                placeholder="postgresql://user:password@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
                onChange={(e) => { setUrl(e.target.value); setTested(null); }} />
              <button className="btn" onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
            </div>
          </Field>
          <div className="row">
            <Btn busy={busy === "test"} disabled={url.trim().length < 15} onClick={test}>🔌 Test connection</Btn>
            {tested && <span className="badge b-green">✓ Connected to {tested.label} · {tested.ms} ms</span>}
          </div>
          {tested?.has_data && (
            <label className="alert alert-warn mt-s" style={{ display: "flex", gap: 8 }}>
              <input type="checkbox" checked={overwrite} onChange={(e) => setOverwrite(e.target.checked)} />
              <span>This cloud database already has data ({tested.existing_users} users). Tick to <b>replace</b> it with the data from this computer.</span>
            </label>
          )}
          <div className="row mt">
            <Btn className="btn-primary" busy={busy === "move"} disabled={!tested || (tested.has_data && !overwrite)} onClick={move}>
              {busy === "move" ? "Copying all data to the cloud…" : "☁️ Move all data to the cloud"}
            </Btn>
            <span className="small muted">Takes about 10–60 seconds. Every table is checked after copying.</span>
          </div>
        </div>
      )}

      {cur.cloud && data.local_backup && busy !== "restart" && (
        <div className="card card-pad">
          <b>Local backup</b>
          <p className="small muted">The old database file on this computer is kept untouched as a backup.</p>
          <Btn busy={busy === "local"} onClick={useLocal}>💻 Use the local copy again</Btn>
        </div>
      )}
    </>
  );
}
