import { useState } from "react";
import api, { errMsg } from "../api/client";
import { Spinner, useFetch, useToast } from "./ui";
import Icon from "./Icon";

const ENGINES = [
  { mode: "ollama", ico: "laptop", title: "Ollama (on this Mac)", desc: "Free and private: runs on this computer, no internet or API key needed. Slower on CPU (about 30–90 s per request). If Ollama is closed, Gemini answers instead." },
  { mode: "gemini", ico: "cloud", title: "Google Gemini (online)", desc: "Fast and best quality, reads handwriting photos. Needs internet and a GEMINI_API_KEY. Free tier has a daily limit." },
  { mode: "mock", ico: "desktop", title: "Offline demo", desc: "No AI. Fixed sample answers, useful for demos and testing without a model." },
];

/** Admin: choose which AI engine the system uses. */
export default function AIEngineCard() {
  const toast = useToast();
  const { data, setData, loading, reload } = useFetch("/ai/status");
  const [busy, setBusy] = useState(null);

  async function choose(mode, extra = {}) {
    setBusy(mode);
    try {
      const r = await api.put("/ai/engine", { mode, ...extra });
      setData(r.data);
      toast.success(`AI engine: ${ENGINES.find((e) => e.mode === mode).title}`);
    } catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(null); }
  }

  const o = data?.ollama;
  return (
    <div className="card mb">
      <div className="card-head">
        <h3>AI engine</h3>
        <button className="btn btn-sm" onClick={reload}><Icon n="refresh" /> Check again</button>
      </div>
      <div className="card-body stack">
        {loading && !data ? <div className="loading-block"><Spinner /></div> : (
          <>
            <div className="ai-engine">
              {ENGINES.map((e) => {
                const disabled = (e.mode === "gemini" && !data.gemini.configured) || (e.mode === "ollama" && (data.hosted || !o.model_ready));
                return (
                  <button key={e.mode} className={`engine-opt ${data.mode === e.mode ? "on" : ""}`} disabled={disabled || !!busy}
                    onClick={() => data.mode !== e.mode && choose(e.mode)}>
                    <div className="row between"><span className="e-ico"><Icon n={e.ico} /></span>
                      {busy === e.mode ? <Spinner /> : data.mode === e.mode && <span className="badge b-green">In use</span>}</div>
                    <div className="bold mt-s">{e.title}</div>
                    <div className="small muted mt-s">{e.desc}</div>
                    {e.mode === "gemini" && <div className="small mt-s">{data.gemini.configured ? `✓ Key set · ${data.gemini.model}` : "✗ No API key in backend/.env"}</div>}
                    {e.mode === "ollama" && <div className="small mt-s">{data.hosted ? "Only when the app runs on your own computer"
                      : o.running ? (o.model_ready ? `✓ ${o.model} ready` : `✗ Model ${o.model} not downloaded`) : "✗ Ollama app is not running"}</div>}
                  </button>
                );
              })}
            </div>
            {!data.hosted && o.running && o.models?.length > 0 && (
              <div className="row small">
                <span className="muted">Local model:</span>
                <select className="input input-sm" style={{ width: 220 }} value={o.model} disabled={!!busy}
                  onChange={(e) => choose(data.mode === "mock" ? "mock" : data.mode, { ollama_model: e.target.value })}>
                  {o.models.filter((m) => !/embed/.test(m)).map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
                <label className="check"><input type="checkbox" checked={data.ollama_fallback} disabled={!!busy}
                  onChange={(e) => choose(data.mode, { ollama_fallback: e.target.checked })} />
                  Use Ollama automatically when Gemini is busy or out of quota</label>
              </div>
            )}
            {data.hosted ? (
              <div className="alert alert-info small"><Icon n="info" /><span>This is the online site, so it uses <b>Gemini</b>. The free local AI
                (<b>Ollama</b>) works when you run the app on your own computer (open <code>http://localhost:8010</code> with the Ollama app
                running). A change made here lasts until the server restarts; the permanent choice is the <code>AI_MODE</code> setting in Render.</span></div>
            ) : !o.running && <div className="alert alert-info small">To use the free local AI, open the <b>Ollama</b> app (Applications folder). The model <code>{o.model}</code> is used.</div>}
            <div className="small muted">Similarity search model: <code>{data.embedding_model}</code></div>
          </>
        )}
      </div>
    </div>
  );
}
