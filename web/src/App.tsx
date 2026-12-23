import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { BookOpen, FolderOpen, MessageSquareText, Plus, Settings as Cog, ShieldCheck } from "lucide-react";
import { api, connectLive, fmtClock } from "./api";
import { AppSwitcher, IndexStatus, Logo, Toasts, UpdateOverlay, UpdateRail } from "./components";
import { useT } from "./i18n";
import { useStore } from "./store";
import Chat from "./views/Chat";
import MeetingView from "./views/Meeting";
import Meetings from "./views/Meetings";
import Onboarding from "./views/Onboarding";
import Settings from "./views/Settings";
import Sources from "./views/Sources";

function useTheme(pref?: string) {
  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = pref === "dark" || ((!pref || pref === "system") && mq.matches);
      document.documentElement.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [pref]);
}

function Rail() {
  const t = useT();
  const route = useStore((s) => s.route);
  const go = useStore((s) => s.go);
  const live = useStore((s) => s.live);
  const toast = useStore((s) => s.toast);
  const section = route.split("/")[1];
  const items = [
    { id: "meetings", icon: BookOpen, label: t("nav.meetings"), short: t("nav.meetings") },
    { id: "sources", icon: FolderOpen, label: t("nav.sources"), short: t("nav.sources") },
    { id: "chat", icon: MessageSquareText, label: t("nav.chat"), short: t("nav.chatShort") },
  ];
  const newMeeting = async () => {
    try {
      const m = await api.createMeeting("");
      go(`/meeting/${m.id}`);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const recording = live.state === "recording" || live.state === "paused";
  return (
    <nav className="rail" aria-label="Lumina">
      <a className="brand" href="#/meetings">
        <Logo />
        <span className="brand-word">Lumina</span>
      </a>
      <button className="btn primary rail-new" onClick={newMeeting}>
        <Plus size={18} strokeWidth={2.5} />
        <span className="full">{t("nav.new")}</span><span className="short">{t("nav.newShort")}</span>
      </button>
      <div className="nav">
        {items.map(({ id, icon: Icon, label, short }) => (
          <button key={id} onClick={() => go(`/${id}`)}
            aria-current={section === id || (id === "meetings" && section === "meeting") ? "page" : undefined}>
            <Icon size={19} />
            <span className="full">{label}</span><span className="short">{short}</span>
          </button>
        ))}
      </div>
      {/* status cards (recording, indexing, update) sit at the bottom, right above the privacy line */}
      <div className="rail-status">
        {recording && live.meetingId && (
          <button className="rail-live" onClick={() => go(`/meeting/${live.meetingId}`)}>
            <i className={`dot ${live.state === "recording" ? "live" : ""}`} />
            <b>{live.state === "recording" ? t("nav.recording") : t("meeting.paused")}</b>
            <span>{fmtClock(live.elapsed)}</span>
          </button>
        )}
        <IndexStatus compact />
        <UpdateRail />
      </div>
      {/* the privacy line, a thin rule, then Settings at the very bottom */}
      <div className="rail-foot" title={t("nav.local")}>
        <ShieldCheck size={15} aria-hidden="true" />
        <span>{t("nav.local")}</span>
      </div>
      <div className="nav rail-settings">
        <AppSwitcher />
        <button onClick={() => go("/settings")} aria-current={section === "settings" ? "page" : undefined}>
          <Cog size={19} />
          <span>{t("nav.settings")}</span>
        </button>
      </div>
    </nav>
  );
}

let creating = false;
function NewMeeting() {
  const go = useStore((s) => s.go);
  useEffect(() => {
    if (creating) return;
    creating = true;
    api.createMeeting("").then((m) => go(`/meeting/${m.id}`)).finally(() => { creating = false; });
  }, [go]);
  return null;
}

/** Every page opens at its top; the lists (meetings, sources) come back to where you left them. */
function Main({ page, children }: { page: string; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  const places = useRef<Record<string, number>>({});
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const list = page === "meetings" || page === "sources";
    const target = list ? places.current[page] || 0 : 0;
    el.scrollTop = target;
    // the rows arrive a moment later: try again as the page grows, for a second at most
    let left = 20;
    const timer = target ? setInterval(() => {
      if (el.scrollTop < target && left-- > 0) el.scrollTop = target;
      else clearInterval(timer);
    }, 50) : undefined;
    const keep = () => { if (list && (!timer || el.scrollTop >= target || left <= 0)) places.current[page] = el.scrollTop; };
    el.addEventListener("scroll", keep, { passive: true });
    return () => { clearInterval(timer); el.removeEventListener("scroll", keep); };
  }, [page]);
  return <main className="main" id="main" ref={ref}>{children}</main>;
}

export default function App() {
  const status = useStore((s) => s.status);
  const route = useStore((s) => s.route);
  const refresh = useStore((s) => s.refresh);
  const onEvent = useStore((s) => s.onEvent);
  const setOnline = useStore((s) => s.setOnline);
  const t = useT();
  useTheme(status?.settings.theme);

  useEffect(() => {
    refresh();
    const stop = connectLive(onEvent, setOnline);
    const timer = setInterval(refresh, 15000);
    return () => {
      stop();
      clearInterval(timer);
    };
  }, [refresh, onEvent, setOnline]);

  useEffect(() => {
    document.documentElement.lang = t.lang;
  }, [t.lang]);

  // the server came back as another version (an update): load the new interface
  const booted = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!status?.version) return;
    if (!booted.current) booted.current = status.version;
    else if (booted.current !== status.version) location.reload();
  }, [status?.version]);

  if (!status) {
    return (
      <div className="setup">
        <div className="empty"><Logo size={40} /><p>{t("common.loading")}</p></div>
      </div>
    );
  }
  if (!status.settings.first_run_done) return (<><Onboarding /><Toasts /></>);

  const [, section, id] = route.split("/");
  let view;
  if (section === "new") view = <NewMeeting />;
  else if (section === "meeting" && id) view = <MeetingView key={id} id={id} />;
  else if (section === "sources") view = <Sources />;
  else if (section === "chat") view = <Chat chatId={id} />;
  else if (section === "settings") view = <Settings section={id} />;
  else view = <Meetings />;

  return (
    <div className="app">
      <Rail />
      <Main page={id || section === "new" ? route : section || "meetings"}>{view}</Main>
      <Toasts />
      <UpdateOverlay />
    </div>
  );
}
