import { useEffect, useRef, useState } from "react";
import { Brand } from "../components/UI.jsx";
import { membershipApi } from "../services/membershipApi.js";

const TOKEN_STORAGE_KEY = "steerPendingInvitationToken";

function InvitationAcceptPage({
  user,
  loading,
  navigate,
  onAccepted,
  onLogout,
}) {
  const queryToken = new URLSearchParams(window.location.search).get("token");
  const token = queryToken || sessionStorage.getItem(TOKEN_STORAGE_KEY);
  const attempted = useRef(false);
  const [accepting, setAccepting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (queryToken) sessionStorage.setItem(TOKEN_STORAGE_KEY, queryToken);
  }, [queryToken]);

  useEffect(() => {
    if (loading || !user || !token || attempted.current) return;
    attempted.current = true;
    setAccepting(true);
    setError("");
    membershipApi.acceptInvitation(token).then(async (payload) => {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      await onAccepted(payload.business_id);
      navigate("/app/overview");
    }).catch((failure) => {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      setError(failure.message || "The invitation could not be accepted.");
    }).finally(() => setAccepting(false));
  }, [loading, user, token, onAccepted, navigate]);

  if (loading || accepting) {
    return <main className="auth-page auth-page--single"><div className="auth-main"><Brand /><p role="status">Accepting your workspace invitation…</p></div></main>;
  }
  if (!token) {
    return <main className="auth-page auth-page--single"><div className="auth-main"><Brand /><p role="alert">This invitation link is missing its secure token.</p><button className="primary-button" type="button" onClick={() => navigate("/login")}>Go to sign in</button></div></main>;
  }
  if (!user) {
    return <main className="auth-page auth-page--single"><div className="auth-main"><Brand /><h1>Accept your STEER invitation</h1><p>Sign in using the email address that received this invitation. If you do not have an account yet, create one and verify your email first; this tab will keep your invitation ready.</p><div className="auth-actions"><button className="primary-button" type="button" onClick={() => navigate("/login")}>Sign in</button><button className="quiet-button" type="button" onClick={() => navigate("/register")}>Create account</button></div></div></main>;
  }
  return <main className="auth-page auth-page--single"><div className="auth-main"><Brand /><h1>Invitation not accepted</h1><p className="form-feedback form-feedback--error" role="alert">{error || "This invitation could not be accepted."}</p><button className="quiet-button" type="button" onClick={onLogout}>Sign out and use the invited email address</button></div></main>;
}

export default InvitationAcceptPage;
