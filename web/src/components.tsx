import DOMPurify from "dompurify";
import { marked } from "marked";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Check, Copy, Download, ExternalLink, Info, LayoutGrid, Loader2, MoreHorizontal, Pencil, Trash2, X } from "lucide-react";
import { api, fmtBytes, type AppId, type Integrations, type Job, type Model, type Permissions, type PermState } from "./api";
import { useT } from "./i18n";
import { modelNote } from "./modelNotes";
import { useStore } from "./store";

/** The logo of one app of the family (brain, OpenCue, OpenBlocks, AI WorkStudio), served from /apps/<id>.svg. */
export function AppLogo({ id, size = 18 }: { id: "brain" | "opencue" | "openblocks" | "workstudio"; size?: number }) {
  return <img className="app-logo" src={`/apps/${id}.svg`} width={size} height={size} alt="" aria-hidden="true" draggable={false} />;
}

/** The Lumina mark: an L, and a dot of light. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect x=".5" y=".5" width="31" height="31" rx="7.5" fill="#111" stroke="#fff" strokeOpacity=".16" />
      <g transform="translate(-1 0)">
        <path d="M11.5 8v14a2.5 2.5 0 0 0 2.5 2.5h7" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="21.2" cy="10.6" r="2.5" fill="#ffd21f" />
      </g>
    </svg>
  );
}

/** The macOS microphone and computer audio permissions, with the one button that asks for each. Shown in the
 * first-run walkthrough and in Settings; recording itself never shows a permission window. */
export function PermissionsPanel({ onChange }: { onChange?: (p: Permissions) => void }) {
  const t = useT();
  const [p, setP] = useState<Permissions | null>(null);
  const [asking, setAsking] = useState("");
  useEffect(() => {
    const load = () => api.permissions().then((x) => { setP(x); onChange?.(x); }).catch(() => {});
    load();
    // coming back from System Settings: read the permissions again
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (!p || !p.needed) return null;
  if (!p.helper) return <div className="callout warn"><Info size={18} /><span>{t("perm.noHelper")}</span></div>;
  const ask = async (kind: "microphone" | "system_audio") => {
    setAsking(kind);
    try {
      const x = await api.requestPermission(kind);
      setP(x);
      onChange?.(x);
    } finally {
      setAsking("");
    }
  };
  const row = (kind: "microphone" | "system_audio", label: string, hint: string, state: PermState = "unknown") => (
    <div className="perm-row" key={kind}>
      <div><b>{label}</b><small>{hint}</small></div>
      {state === "granted" ? <span className="chip ok"><Check size={13} /> {t("perm.allowed")}</span>
        : state === "denied" || state === "restricted" ? (
          <span className="perm-act">
            <span className="chip warn">{t("perm.off")}</span>
            <button className="btn sm" onClick={() => api.openPrivacy(kind === "microphone" ? "mic" : "screen")}>{t("perm.openSettings")}</button>
          </span>
        ) : (
          <button className="btn sm primary" disabled={!!asking} onClick={() => ask(kind)}>
            {asking === kind && <Loader2 size={14} className="spin" />}{t("perm.allow")}
          </button>
        )}
    </div>
  );
  return (
    <div className="perm-list">
      {row("microphone", t("perm.mic"), t("perm.micHint"), p.microphone)}
      {row("system_audio", t("perm.audio"), p.method === "screen" ? t("perm.audioHintScreen") : t("perm.audioHintTap"), p.system_audio)}
    </div>
  );
}

/** A thin progress bar. `value` is 0..1; without it the bar slides back and forth. */
export function ProgressBar({ value, label }: { value?: number; label: string }) {
  const known = value !== undefined;
  return (
    <div className={`pbar ${known ? "" : "wait"}`} role="progressbar" aria-label={label}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={known ? Math.round(value * 100) : undefined}>
      <i style={known ? { width: `${Math.max(2, Math.min(100, value * 100))}%` } : undefined} />
    </div>
  );
}

/** The indexing bar: what is being read or embedded, files done out of total and a rough time left. */
export function IndexStatus({ compact = false }: { compact?: boolean }) {
  const t = useT();
  const p = useStore((s) => s.status?.index);
  if (!p || !p.active) return null;
  const cur = p.current;
  const what = !cur ? t("sources.index.finishing")
    : cur.phase === "reading" || !cur.total ? t("sources.index.reading", { name: cur.title })
    : t("sources.index.embedding", { name: cur.title, done: cur.done, total: cur.total });
  const files = t("sources.index.files", { done: p.done, total: p.total });
  const eta = p.eta ? t("sources.index.eta", { time: fmtEta(p.eta) }) : "";
  if (compact) {
    return (
      <div className="index-mini" title={`${what}\n${files}`} aria-live="polite">
        <span>{files}</span>
        <ProgressBar value={p.fraction} label={files} />
      </div>
    );
  }
  return (
    <div className="index-card" aria-live="polite">
      <div className="index-top">
        <Loader2 size={15} className="spin" />
        <b>{what}</b>
        <span>{[files, eta].filter(Boolean).join(" · ")}</span>
      </div>
      <ProgressBar value={p.fraction} label={files} />
    </div>
  );
}

/** The "Update to x.y.z" button under the menu. It shows only when a newer version exists. */
export function UpdateRail() {
  const t = useT();
  const u = useStore((s) => s.status?.update);
  const refresh = useStore((s) => s.refresh);
  const toast = useStore((s) => s.toast);
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!u || !u.available || u.state === "running") return null;
  const run = async () => {
    setBusy(true);
    try {
      await api.applyUpdate();
      await refresh();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
      setAsk(false);
    }
  };
  return (
    <>
      <button className="rail-update" onClick={() => setAsk(true)} title={t("update.available", { v: u.latest })}>
        <Download size={16} />
        <span><b>{t("update.cta", { v: u.latest })}</b></span>
      </button>
      {ask && (
        <UpdateDialog latest={u.latest} busy={busy} onConfirm={run} onCancel={() => setAsk(false)} />
      )}
    </>
  );
}

/** While the update runs: what it is doing, and a reload when the new version answers. */
export function UpdateOverlay() {
  const t = useT();
  const running = useStore((s) => s.status?.update.state === "running");
  const [log, setLog] = useState("");
  useEffect(() => {
    if (!running) return;
    let on = true;
    const tick = async () => {
      try {
        const u = await api.update();
        if (!on) return;
        setLog(u.log);
        if (u.state !== "running") useStore.getState().refresh();
      } catch { /* the server is restarting */ }
    };
    tick();
    const id = setInterval(tick, 2000);
    return () => { on = false; clearInterval(id); };
  }, [running]);
  if (!running) return null;
  return (
    <div className="updating" role="alertdialog" aria-live="polite" aria-label={t("update.running")}>
      <div className="updating-card">
        <Loader2 size={22} className="spin" />
        <h2>{t("update.running")}</h2>
        <p>{t("update.runningHint")}</p>
        {log && <pre>{log}</pre>}
      </div>
    </div>
  );
}

/** "45 s", "3 min", "1 h 5 min". */
export function fmtEta(seconds: number): string {
  if (seconds < 60) return `${Math.max(5, Math.round(seconds / 5) * 5)} s`;
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

/** Keeps Tab inside an open dialog, so the page behind it is never reached by accident. */
export function trapTab(e: React.KeyboardEvent<HTMLElement>) {
  if (e.key !== "Tab") return;
  const all = [...e.currentTarget.querySelectorAll<HTMLElement>('a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]')];
  if (!all.length) return;
  const edge = e.shiftKey ? all[0] : all[all.length - 1];
  if (document.activeElement === edge || !e.currentTarget.contains(document.activeElement)) {
    e.preventDefault();
    (e.shiftKey ? all[all.length - 1] : all[0]).focus();
  }
}

/** A small confirmation window. Escape or a click outside cancels. */
export function ConfirmDialog({ title, body, confirm, cancel, busy, onConfirm, onCancel, tone = "danger", children }: {
  title: string; body: string; confirm: string; cancel: string; busy?: boolean; onConfirm: () => void; onCancel: () => void;
  /** danger: a red button with a trash can (deleting); primary: the app's main button (updating); plain: the
   * same button without an icon */
  tone?: "danger" | "primary" | "plain"; children?: ReactNode;
}) {
  const ok = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ok.current?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && !busy && onCancel();
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      prev?.focus?.();
    };
  }, [busy, onCancel]);
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div className={`dialog${children ? " wide" : ""}`} role="alertdialog" aria-modal="true" aria-labelledby="dlg-title" aria-describedby="dlg-body" onKeyDown={trapTab}>
        <h2 id="dlg-title">{title}</h2>
        <p id="dlg-body">{body}</p>
        {children}
        <div className="actions">
          <button className="btn" onClick={onCancel} disabled={busy}>{cancel}</button>
          <button ref={ok} className={`btn ${tone === "danger" ? "danger-solid" : "primary"}`} onClick={onConfirm} disabled={busy}>
            {busy ? <Loader2 size={15} className="spin" /> : tone === "danger" ? <Trash2 size={15} /> : tone === "primary" ? <Download size={15} /> : null} {confirm}
          </button>
        </div>
      </div>
    </div>
  );
}

/** "Update to Lumina X?": what the update does and, below, what is new in it (the changelog of every version after
 * this one, rendered as Markdown and sanitized, in a box that scrolls on its own). */
export function UpdateDialog({ latest, busy, onConfirm, onCancel }: {
  latest: string; busy?: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const t = useT();
  const [notes, setNotes] = useState<string | null>(null);
  useEffect(() => {
    // CHANGELOG.md wraps its lines at 120 characters; join those continuation lines, since the app's Markdown keeps
    // single line breaks (chat answers rely on that)
    api.update().then((u) => setNotes((u.notes || "").replace(/\n[ \t]+(?![-*+] |\d+\. )(?=\S)/g, " ")))
      .catch(() => setNotes(""));
  }, []);
  return (
    <ConfirmDialog tone="primary" title={t("update.confirmTitle", { v: latest })} body={t("update.confirmBody")}
      confirm={t("update.now")} cancel={t("common.cancel")} busy={busy} onConfirm={onConfirm} onCancel={onCancel}>
      {notes === null ? <p className="hint"><Loader2 size={13} className="spin" /> {t("common.loading")}</p>
        : notes ? (
          <section className="whats-new" aria-label={t("update.whatsNew")} tabIndex={0}>
            <h3>{t("update.whatsNew")}</h3>
            <Markdown text={notes} />
          </section>
        ) : null}
    </ConfirmDialog>
  );
}

marked.setOptions({ gfm: true, breaks: true });

export function Markdown({ text, className = "md", cites }: { text: string; className?: string; cites?: boolean }) {
  const html = useMemo(() => {
    let h = marked.parse(text || "", { async: false }) as string;
    if (cites) h = h.replace(/\[(\d{1,2})\]/g, '<span class="cite">$1</span>');
    return DOMPurify.sanitize(h, { ADD_ATTR: ["target"] });
  }, [text, cites]);
  return <div className={className} dangerouslySetInnerHTML={{ __html: html }} />;
}

export function Toasts() {
  const toasts = useStore((s) => s.toasts);
  const drop = useStore((s) => s.dropToast);
  const t = useT();
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((x) => (
        <div key={x.id} className={`toast ${x.kind}`}>
          <span>{x.text}</span>
          <button onClick={() => drop(x.id)} aria-label={t("common.close")}>
            <X size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}

/** Closes on outside click and Escape. */
export function Popover({ open, onClose, children, align = "right" }: {
  open: boolean; onClose: () => void; children: ReactNode; align?: "left" | "right";
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    setTimeout(() => document.addEventListener("mousedown", down), 0);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", down);
      document.removeEventListener("keydown", key);
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div ref={ref} className="menu" role="menu" style={{ top: "calc(100% + 6px)", [align]: 0 }}>
      {children}
    </div>
  );
}

/** The "…" button of a row: opens the right-click menu for people on touch or keyboard. */
export function RowMenuButton({ name, onOpen }: { name: string; onOpen: (at: { x: number; y: number }) => void }) {
  const t = useT();
  const label = t("common.moreFor", { name });
  return (
    <button type="button" className="btn sm ghost icon more" aria-haspopup="menu" aria-label={label} title={label}
      onKeyDown={(e) => e.stopPropagation()}
      onClick={(e) => {
        e.stopPropagation();
        const r = e.currentTarget.getBoundingClientRect();
        onOpen({ x: r.right - 190, y: r.bottom + 4 });
      }}>
      <MoreHorizontal size={16} />
    </button>
  );
}

/** The menu of a row: floats where the pointer is and closes on outside click, Escape or scroll. */
export function ContextMenu({ at, onRename, onDelete, onClose }: {
  at: { x: number; y: number }; onRename: () => void; onDelete: () => void; onClose: () => void;
}) {
  const t = useT();
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState(at);
  useLayoutEffect(() => {
    const r = ref.current?.getBoundingClientRect();
    if (r) setPos({ x: Math.max(8, Math.min(at.x, innerWidth - r.width - 8)), y: Math.max(8, Math.min(at.y, innerHeight - r.height - 8)) });
  }, [at]);
  // the keyboard goes into the menu, and back to where it was when the menu closes
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
    return () => { if (!document.activeElement || document.activeElement === document.body) prev?.focus?.({ preventScroll: true }); };
  }, []);
  const arrows = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const all = [...e.currentTarget.querySelectorAll<HTMLElement>("button")];
    const at = all.indexOf(document.activeElement as HTMLElement);
    all[(at + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
  };
  useEffect(() => {
    const down = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose(); };
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("mousedown", down);
    document.addEventListener("keydown", key);
    window.addEventListener("scroll", onClose, true);
    window.addEventListener("blur", onClose);
    return () => {
      document.removeEventListener("mousedown", down);
      document.removeEventListener("keydown", key);
      window.removeEventListener("scroll", onClose, true);
      window.removeEventListener("blur", onClose);
    };
  }, [onClose]);
  return (
    <div ref={ref} className="menu ctx-menu" role="menu" style={{ left: pos.x, top: pos.y }} onKeyDown={arrows} onContextMenu={(e) => e.preventDefault()}>
      <button role="menuitem" onClick={() => { onClose(); onRename(); }}><Pencil size={16} /> {t("common.rename")}</button>
      <button role="menuitem" className="is-danger" onClick={() => { onClose(); onDelete(); }}><Trash2 size={16} /> {t("common.delete")}</button>
    </div>
  );
}

/** A title that turns into a text box: Enter saves, Escape or leaving cancels. */
export function RenameInput({ value, onSave, onCancel, label }: {
  value: string; onSave: (v: string) => void; onCancel: () => void; label: string;
}) {
  const [v, setV] = useState(value);
  const done = useRef(false);
  const finish = (save: boolean) => {
    if (done.current) return;
    done.current = true;
    if (save && v.trim() && v.trim() !== value) onSave(v.trim()); else onCancel();
  };
  return (
    <input className="rename-input" autoFocus value={v} aria-label={label} maxLength={120}
      onFocus={(e) => e.currentTarget.select()} onChange={(e) => setV(e.target.value)}
      onClick={(e) => e.stopPropagation()} onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === "Enter" && !e.nativeEvent.isComposing) finish(true);
        else if (e.key === "Escape") finish(false);
      }}
      onBlur={() => finish(true)} />
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode }) {
  return (
    <label className="switch">
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  );
}

export function useSetting<T = any>(key: string): [T, (v: T) => Promise<void>] {
  const value = useStore((s) => s.status?.settings[key]) as T;
  const refresh = useStore((s) => s.refresh);
  const toast = useStore((s) => s.toast);
  const set = async (v: T) => {
    useStore.setState((s) => (s.status ? { status: { ...s.status, settings: { ...s.status.settings, [key]: v } } } : {}));
    try {
      await api.settings({ [key]: v });
      refresh();
    } catch (e) {
      toast(String((e as Error).message), "error");
    }
  };
  return [value, set];
}

export function ModelRow({ model, job, compact = false }: { model: Model; job?: Job | null; compact?: boolean }) {
  const t = useT();
  const installed = useStore((s) => s.status?.models[model.id]) ?? model.installed;
  const refresh = useStore((s) => s.refresh);
  const toast = useStore((s) => s.toast);
  const running = job && (job.state === "running" || job.state === "queued");
  const pct = job && job.total ? Math.min(100, (job.done / job.total) * 100) : 0;
  const start = async () => {
    try {
      await api.download(model.id);
      refresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <div className="model">
      <div className="model-name">
        {model.label}
        {installed && <span className="chip ok"><Check size={13} /> {t("common.downloaded")}</span>}
        {job?.state === "error" && <span className="chip err">{t("model.error")}</span>}
      </div>
      <div className="model-act">
        {running ? (
          <button className="btn sm ghost" onClick={() => api.cancelDownload(model.id)}>
            <Loader2 size={15} className="spin" /> {t("common.cancel")}
          </button>
        ) : installed ? (
          !compact && (
            <button className="btn sm ghost danger" onClick={async () => { await api.removeModel(model.id); refresh(); }}>
              <Trash2 size={15} /> {t("common.remove")}
            </button>
          )
        ) : (
          <button className="btn sm" onClick={start}>
            <Download size={15} /> {job?.state === "error" ? t("common.retry") : t("common.download")} · {fmtBytes(model.size)}
          </button>
        )}
      </div>
      <div className="model-meta">
        {running
          ? job!.done ? t("model.downloading", { done: fmtBytes(job!.done), total: fmtBytes(job!.total) }) : t("model.queued")
          : job?.state === "error" ? job.error
          : [modelNote(model.note, t.lang), model.ram_gb ? t("model.ram", { gb: model.ram_gb }) : "", model.license].filter(Boolean).join(" · ")}
      </div>
      {running && <div className="progress"><i style={{ transform: `scaleX(${pct / 100})` }} /></div>}
    </div>
  );
}

export function useModels() {
  const [models, setModels] = useState<Model[]>([]);
  const status = useStore((s) => s.status);
  useEffect(() => {
    api.models().then(setModels).catch(() => {});
  }, [status?.version]);
  return models;
}

export function Meter({ level, on }: { level: number; on: boolean }) {
  const bars = [0.15, 0.35, 0.55, 0.75];
  return (
    <span className={`meter ${on ? "on" : ""}`} aria-hidden="true">
      {bars.map((b, i) => (
        <i key={i} className={level > b ? "lit" : ""} style={{ height: 4 + i * 3 }} />
      ))}
    </span>
  );
}

export function CopyButton({ text, label }: { text: string; label?: string }) {
  const t = useT();
  const [done, setDone] = useState(false);
  return (
    <button className="btn sm" onClick={async () => {
      try {
        await navigator.clipboard.writeText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      } catch { /* clipboard blocked */ }
    }}>
      {done ? <Check size={14} /> : label ? <Copy size={14} /> : null} {done ? t("common.copied") : label || t("common.copy")}
    </button>
  );
}

/** Read text aloud: Kokoro through the backend when chosen and downloaded, otherwise the system voice. */
let currentAudio: HTMLAudioElement | null = null;
export async function speak(text: string, lang: string, useKokoro: boolean): Promise<void> {
  stopSpeaking();
  const plain = text.replace(/[#*_`>\[\]]/g, "").replace(/\s+/g, " ").trim();
  if (useKokoro) {
    const r = await fetch("/api/tts", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ text: plain, lang }) });
    if (r.ok) {
      const url = URL.createObjectURL(await r.blob());
      currentAudio = new Audio(url);
      await currentAudio.play();
      return;
    }
  }
  const u = new SpeechSynthesisUtterance(plain);
  u.lang = lang;
  speechSynthesis.speak(u);
}
export function stopSpeaking() {
  currentAudio?.pause();
  currentAudio = null;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

export function guessLang(text: string, fallback: string): string {
  const es = (text.match(/\b(el|la|los|las|que|de|para|con|una|por|es|se|del)\b/gi) || []).length;
  const en = (text.match(/\b(the|and|to|of|is|for|with|that|on|we|it)\b/gi) || []).length;
  if (es > en * 1.2) return "es";
  if (en > es * 1.2) return "en";
  return fallback;
}

/** The family of apps, in the order the switcher shows them, with the page each one installs from. */
export const FAMILY: { id: AppId; name: string; site: string }[] = [
  { id: "workstudio", name: "AI WorkStudio", site: "https://lautaro005.github.io/workstudio/" },
  { id: "brain", name: "brain", site: "https://lautaro005.github.io/brain/" },
  { id: "openblocks", name: "OpenBlocks", site: "https://lautaro005.github.io/openblocks/" },
  { id: "opencue", name: "OpenCue", site: "https://lautaro005.github.io/opencue/" },
];

/** The app switcher: a grid button in the rail that lists the other apps of the WorkStudio family, whether each is
 * open, installed or missing, and opens it (or its install page) in one click, the way a suite's app launcher does. */
export function AppSwitcher() {
  const t = useT();
  const go = useStore((s) => s.go);
  const toast = useStore((s) => s.toast);
  const [open, setOpen] = useState(false);
  const [apps, setApps] = useState<Integrations | null>(null);
  const [pos, setPos] = useState<{ left: number; bottom: number }>({ left: 8, bottom: 8 });
  const btn = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    api.integrations().then(setApps).catch(() => setApps(null));
    const r = btn.current?.getBoundingClientRect();
    if (r) setPos({ left: Math.max(8, Math.min(r.left, innerWidth - 296)), bottom: Math.max(8, innerHeight - r.top + 6) });
    const down = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && !btn.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); btn.current?.focus(); } };
    document.addEventListener("mousedown", down);
    document.addEventListener("keydown", key);
    setTimeout(() => menu.current?.querySelector<HTMLElement>("button, a")?.focus(), 0);
    return () => {
      document.removeEventListener("mousedown", down);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  const launch = async (id: AppId) => {
    setOpen(false);
    try {
      await api.openApp(id);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <>
      <button ref={btn} onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} title={t("switcher.title")}>
        <LayoutGrid size={19} />
        <span>{t("switcher.label")}</span>
      </button>
      {open && (
        <div ref={menu} className="menu app-switcher" role="menu" aria-label={t("switcher.title")}
          style={{ position: "fixed", left: pos.left, bottom: pos.bottom }}>
          <p className="switcher-head">{t("switcher.title")}</p>
          {FAMILY.map(({ id, name, site }) => {
            const a = apps?.[id];
            const state = !apps ? "" : a?.running ? t("apps.running") : a?.installed ? t("apps.installed") : t("apps.missing");
            return a?.installed || !apps ? (
              <button key={id} role="menuitem" onClick={() => launch(id)} disabled={!apps}>
                <AppLogo id={id} size={22} />
                <span className="switcher-name"><b>{name}</b><small>{state}</small></span>
                {a?.running && <i className="run-dot" aria-hidden="true" />}
              </button>
            ) : (
              <a key={id} role="menuitem" href={site} target="_blank" rel="noreferrer noopener" onClick={() => setOpen(false)}>
                <AppLogo id={id} size={22} />
                <span className="switcher-name"><b>{name}</b><small>{state} · {t("apps.install")}</small></span>
                <ExternalLink size={14} aria-hidden="true" />
              </a>
            );
          })}
          <hr />
          <button role="menuitem" onClick={() => { setOpen(false); go("/settings/apps"); }}>{t("switcher.manage")}</button>
        </div>
      )}
    </>
  );
}
