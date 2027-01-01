import { useEffect, useState } from "react";

import { api } from "../../lib/api";

export function GoogleAccount({ link = false }: { link?: boolean }) {
  const [status, setStatus] = useState<{ enabled: boolean; linked: boolean }>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(new URLSearchParams(location.hash.split("?")[1]).get("google") === "failed");
  useEffect(() => {
    api<{ enabled: boolean; linked: boolean }>("/auth/google").then(setStatus).catch(() => undefined);
  }, []);
  async function start() {
    setBusy(true);
    try {
      const body = new FormData();
      body.set("intent", link ? "link" : "login");
      const { url } = await api<{ url: string }>("/auth/google/start", { method: "POST", body });
      if (new URL(url).origin !== "https://accounts.google.com") throw new Error();
      location.assign(url);
    } catch {
      setBusy(false);
      setFailed(true);
    }
  }
  if (!status?.enabled && !failed) return null;
  return (
    <div className={link ? "panel" : "google-login"}>
      {link && <h2 className="panel-title">Google sign-in</h2>}
      {failed && <p role="alert" className="form-error">Google sign-in didn’t finish. Sign in with your password and link your matching Google account under Me → Account and privacy.</p>}
      {status?.linked ? <p>Google is linked. Use the same Google account on your other devices.</p> : status?.enabled && <>
        {link && <p>Choose the Google account with your CharityOS email. Your existing profile, files and history stay together.</p>}
        <button type="button" className="button secondary block" disabled={busy} onClick={start}>
          {busy ? "Opening Google…" : link ? "Link Google account" : "Sign in with Google"}
        </button>
      </>}
    </div>
  );
}
