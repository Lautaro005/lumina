import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Info, Loader2, RefreshCw } from "lucide-react";
import { api, type Remote, type RemoteMode, type RemoteTest } from "../api";
import { ConfirmDialog, CopyButton, Switch } from "../components";
import { useT, type Key } from "../i18n";
import { useStore } from "../store";

const MODES: RemoteMode[] = ["tailscale", "ngrok", "quick", "named"];
const INSTALL: Record<RemoteMode, string> = {
  tailscale: "https://tailscale.com/download",
  ngrok: "https://ngrok.com/download",
  quick: "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/",
  named: "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/",
};
const APPS: Record<string, string> = { brain: "brain", openblocks: "OpenBlocks", spaces: "Spaces", workstudio: "AI WorkStudio" };
/** Codes the server answers with that have their own explanation. */
const CODES = ["no_tailscale", "no_ngrok", "no_ngrok_token", "no_cloudflared", "named_incomplete", "bad_domain", "bad_token_value",
  "port_busy", "server_failed", "tunnel_failed", "no_checksum", "checksum", "download", "unsupported_os"];
const TESTS = ["dns", "connect", "timeout", "tunnel_down", "bad_token", "redirect", "tls", "http", "bad_body"];

/** Settings → Agents → By URL: publishes Lumina's MCP server through a tunnel, for AIs in the cloud. Only one app of the
 * family has the Tailscale URL at a time; taking it from another one is always a button the user presses. */
export function RemoteAccess() {
  const t = useT();
  const toast = useStore((s) => s.toast);
  const [r, setR] = useState<Remote | null>(null);
  const [picked, setPicked] = useState<RemoteMode | null>(null);
  const [ngrokToken, setNgrokToken] = useState("");
  const [ngrokDomain, setNgrokDomain] = useState<string | null>(null);
  const [cfToken, setCfToken] = useState("");
  const [cfHost, setCfHost] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [test, setTest] = useState<RemoteTest | null>(null);
  const [renew, setRenew] = useState(false);

  const load = () => api.remote().then(setR).catch(() => {});
  useEffect(() => {
    load();
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, []);
  if (!r) return null;

  const name = (id: string) => APPS[id] || id;
  const explain = (message: string) => {
    const [code, detail] = message.split(/:(.*)/s);
    if (code === "funnel_kept") return t("remote.kept", { app: name(detail) });
    return CODES.includes(code) ? t(`remote.err.${code}` as Key, { port: r.port }) : message;
  };
  const run = async (what: string, job: () => Promise<Remote | void>) => {
    setBusy(what);
    try {
      const next = await job();
      if (next) setR(next);
    } catch (e) {
      toast(explain((e as Error).message), "error");
      await load();
    } finally {
      setBusy("");
    }
  };

  const mode = picked ?? r.mode;
  const domain = ngrokDomain ?? r.ngrok_domain;
  const host = cfHost ?? r.hostname;
  const fields = {
    mode,
    ...(mode === "ngrok" ? { ngrok_domain: domain, ngrok_token: ngrokToken } : {}),
    ...(mode === "named" ? { hostname: host, tunnel_token: cfToken } : {}),
  };
  const changed = mode !== r.mode || (mode === "ngrok" && (!!ngrokToken || domain !== r.ngrok_domain))
    || (mode === "named" && (!!cfToken || host !== r.hostname));
  const apply = async (body: Record<string, unknown>) => {
    setTest(null);
    const next = await api.remoteSet(body);
    setNgrokToken(""); setCfToken(""); setNgrokDomain(null); setCfHost(null); setPicked(null);
    return next;
  };
  const retry = () => run("on", () => apply({ enabled: true }));
  const installed = (m: RemoteMode) => r.tools[m === "named" ? "quick" : m];

  const taken = r.fatal.startsWith("funnel_taken:") ? r.fatal.slice(13) : "";
  const failed = !!r.fatal && !taken;
  const phase = !r.enabled ? "off" : r.url ? "ready" : r.fatal || r.error ? "failed" : r.action_url ? "action" : "opening";
  const workstudio = () => api.openApp("workstudio").catch((e) => toast((e as Error).message, "error"));

  return (
    <div className="remote">
      <div>
        <div className="remote-head">
          <h3>{t("remote.title")}</h3>
          <span className={`chip ${phase === "ready" ? "ok" : phase === "failed" ? "err" : ""}`} role="status">
            {phase === "opening" && <Loader2 size={14} className="spin" />}{t(`remote.phase.${phase}` as Key)}
          </span>
        </div>
        <p className="hint">{t("remote.lead")}</p>
      </div>

      {r.workstudio && taken !== "workstudio" && !(r.displaced_by === "workstudio" && !r.enabled) && (
        <div className="callout">
          <Info size={18} /><span><b>{t("remote.wsTitle")}</b> {t("remote.wsBody")}</span>
          <button className="btn sm" onClick={workstudio}>{t("apps.open")}</button>
        </div>
      )}
      {!r.enabled && r.displaced_by && (
        <div className="callout warn" role="status"><Info size={18} /><span>{t("remote.displaced", { app: name(r.displaced_by) })}{r.displaced_by === "workstudio" && ` ${t("remote.viaWorkstudio")}`}</span></div>
      )}

      <Switch checked={busy === "on" ? true : busy === "off" ? false : r.enabled} label={t("remote.toggle")}
        onChange={(on) => { if (!busy) run(on ? "on" : "off", () => apply(on && changed ? { ...fields, enabled: true } : { enabled: on })); }} />

      {r.enabled && r.url && (
        <div className="field">
          <span className="label">{t("remote.url")}</span>
          <div className="code">{r.url}<CopyButton text={r.url} /></div>
          <p className="hint">{t("remote.howto")}</p>
          <div className="actions">
            <button className="btn sm" disabled={!!busy} onClick={() => run("test", async () => { setTest(null); setTest(await api.remoteTest()); })}>
              {busy === "test" ? <Loader2 size={14} className="spin" /> : <CheckCircle2 size={14} />} {t("remote.test")}
            </button>
            <button className="btn sm" disabled={!!busy} onClick={() => setRenew(true)}><RefreshCw size={14} /> {t("remote.renew")}</button>
          </div>
          {test && (test.ok
            ? <p className="chip ok" role="status">{t("remote.testOk", { n: test.tools })}</p>
            : <p className="remote-bad" role="status">{TESTS.includes(test.code) ? t(`remote.test.${test.code}` as Key) : test.detail}</p>)}
        </div>
      )}

      {r.enabled && !r.url && r.action_url && (
        <div className="callout warn"><Info size={18} /><span>{t("remote.action")}</span>
          <a className="btn sm" href={r.action_url} target="_blank" rel="noopener"><ExternalLink size={14} /> {t("remote.actionGo")}</a></div>
      )}
      {r.enabled && taken && (
        <div className="callout warn">
          <Info size={18} /><span>{taken === "other" ? t("remote.takenOther") : taken === "workstudio" ? t("remote.takenWs") : t("remote.taken", { app: name(taken) })}</span>
          {taken === "other"
            ? <button className="btn sm" disabled={!!busy} onClick={retry}><RefreshCw size={14} /> {t("remote.retry")}</button>
            : <button className="btn sm" disabled={!!busy} onClick={() => run("take", () => apply({ enabled: true, takeover: true }))}>
                {busy === "take" && <Loader2 size={14} className="spin" />} {busy === "take" ? t("remote.taking", { app: name(taken) }) : t("remote.take", { app: name(taken) })}
              </button>}
        </div>
      )}
      {r.enabled && failed && (
        <div className="callout warn"><Info size={18} /><span>{t("remote.fatal")}<br /><small className="remote-log">{r.fatal}</small></span>
          <button className="btn sm" disabled={!!busy} onClick={retry}><RefreshCw size={14} /> {t("remote.retry")}</button></div>
      )}
      {r.error && !r.missing && !taken && <p className="remote-bad" role="status">{explain(r.error)}</p>}

      <div className="stack">
        <div>
          <Switch checked={r.read_only} label={t("remote.readOnly")} onChange={(v) => run("ro", () => api.remoteSet({ read_only: v }))} />
          <p className="hint switch-hint">{r.read_only ? t("remote.readOnlyOn") : t("remote.readOnlyOff")}</p>
        </div>
        <div>
          <Switch checked={r.keep_awake} label={t("remote.awake")} onChange={(v) => run("awake", () => api.remoteSet({ keep_awake: v }))} />
          <p className="hint switch-hint">{t("remote.awakeHint")}</p>
        </div>
      </div>

      <fieldset className="remote-modes">
        <legend className="label">{t("remote.how")}</legend>
        {MODES.map((m) => (
          <label key={m} className={`choice${mode === m ? " on" : ""}`}>
            <input type="radio" className="sr" name="remote-mode" checked={mode === m} onChange={() => setPicked(m)} />
            <span className="radio" />
            <span><b>{t(`remote.mode.${m}` as Key)}</b><small>{t(`remote.mode.${m}.sub` as Key)}</small></span>
            <span className={`chip${installed(m) ? " ok" : ""}`}>{t(installed(m) ? "remote.installed" : "remote.notInstalled")}</span>
          </label>
        ))}
      </fieldset>

      {!installed(mode) && (
        <div className="callout"><Info size={18} /><span>{t(`remote.err.${mode === "tailscale" ? "no_tailscale" : mode === "ngrok" ? "no_ngrok" : "no_cloudflared"}`)}</span>
          {(mode === "quick" || mode === "named") && (
            <button className="btn sm" disabled={r.installing} onClick={() => run("install", () => api.remoteInstall())}>
              {r.installing && <Loader2 size={14} className="spin" />} {r.installing ? t("remote.installing") : t("remote.install")}
            </button>
          )}
          <a className="btn sm" href={INSTALL[mode]} target="_blank" rel="noopener"><ExternalLink size={14} /> {t("remote.installSite")}</a>
        </div>
      )}
      {mode === "tailscale" && <p className="hint">{t("remote.tailscaleHint")}</p>}
      {mode === "ngrok" && (
        <div className="grid2">
          <div className="field"><label htmlFor="ngrok-token">Authtoken</label>
            <input id="ngrok-token" className="input" type="password" autoComplete="off" value={ngrokToken} onChange={(e) => setNgrokToken(e.target.value)} placeholder={r.has_ngrok_token ? t("remote.saved") : ""} />
            <p className="hint">{t("remote.ngrokToken")}</p></div>
          <div className="field"><label htmlFor="ngrok-domain">{t("remote.ngrokDomain")}</label>
            <input id="ngrok-domain" className="input" value={domain} onChange={(e) => setNgrokDomain(e.target.value)} placeholder="example.ngrok-free.app" />
            <p className="hint">{t("remote.ngrokDomainHint")}</p></div>
        </div>
      )}
      {mode === "named" && (
        <div className="grid2">
          <div className="field"><label htmlFor="cf-token">{t("remote.cfToken")}</label>
            <input id="cf-token" className="input" type="password" autoComplete="off" value={cfToken} onChange={(e) => setCfToken(e.target.value)} placeholder={r.has_tunnel_token ? t("remote.saved") : ""} />
            <p className="hint">{t("remote.cfTokenHint")}</p></div>
          <div className="field"><label htmlFor="cf-host">{t("remote.cfHost")}</label>
            <input id="cf-host" className="input" value={host} onChange={(e) => setCfHost(e.target.value)} placeholder="lumina.example.com" />
            <p className="hint">{t("remote.cfHostHint", { port: r.port })}</p></div>
        </div>
      )}
      {changed && <div><button className="btn primary" disabled={!!busy} onClick={() => run("save", () => apply(fields))}>{t("remote.use")}</button></div>}

      {r.logs.length > 0 && <details className="remote-details"><summary>{t("remote.logs")}</summary><pre className="remote-log" tabIndex={0}>{r.logs.join("\n")}</pre></details>}

      {renew && <ConfirmDialog title={t("remote.renewQ")} body={t("remote.renewBody")} confirm={t("remote.renew")} cancel={t("common.cancel")} tone="plain"
        onCancel={() => setRenew(false)} onConfirm={() => { setRenew(false); setTest(null); run("renew", () => api.remoteToken()); }} />}
    </div>
  );
}
