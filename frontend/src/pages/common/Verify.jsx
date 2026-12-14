import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import { fmtDate, Loading } from "../../components/ui";
import Icon from "../../components/Icon";

/** Module 19: public QR verification page (no login, never shows questions). */
export default function Verify() {
  const { token } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get(`/verify/${token}`).then((r) => setData(r.data)).catch((e) => setError(errMsg(e)));
  }, [token]);

  const ok = data?.valid && data?.intact;
  return (
    <div className="verify-wrap">
      <div className="card card-pad verify-card">
        <div className="center muted small" style={{ marginBottom: 14 }}>P.T. Lee Chengalvaraya Naicker Polytechnic College<br />
          Question Paper Authenticity Check</div>
        {!data && !error && <Loading text="Verifying..." />}
        {error && <div className="alert alert-danger">{error}</div>}
        {data && (
          <>
            <div className="verify-icon" style={{ background: ok ? "var(--success-soft)" : "var(--danger-soft)", color: ok ? "var(--success)" : "var(--danger)" }}>
              <Icon n={ok ? "seal" : "warning"} weight="fill" />
            </div>
            <h2 className="center">{data.valid ? (data.intact ? "Authentic paper" : "Modified after approval") : "Not verified"}</h2>
            <p className="center muted mt-s">{data.message}</p>
            {data.valid && (
              <dl className="kv mt">
                <dt>Subject</dt><dd>{data.subject}</dd>
                <dt>Examination</dt><dd>{data.exam}</dd>
                <dt>Set</dt><dd>{data.set}</dd>
                <dt>Version</dt><dd>{data.version}</dd>
                <dt>Approved by</dt><dd>{data.approved_by}</dd>
                <dt>Approved on</dt><dd>{fmtDate(data.approved_at)}</dd>
                <dt>Fingerprint</dt><dd><code>{data.fingerprint}</code></dd>
              </dl>
            )}
          </>
        )}
      </div>
    </div>
  );
}
