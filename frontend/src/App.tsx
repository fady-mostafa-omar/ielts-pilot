import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, onBackendFailure } from "./api";
import { I18nProvider, useI18n } from "./i18n";
import { BrandMark, Icon, type IconName } from "./icons";
import { AnswersScreen } from "./screens/Answers";
import { BootScreen, FailedScreen } from "./screens/Boot";
import { FocusRunner } from "./screens/Focus";
import { HomeScreen } from "./screens/Home";
import { LibraryScreen } from "./screens/Library";
import { PlacementTestView } from "./screens/Placement";
import {
  DetailedScreen,
  KnowExamScreen,
  PlacementResult,
  PlacementScreen,
  TestRunner,
} from "./screens/Phase";
import { PlanScreen } from "./screens/Plan";
import { ProgressScreen } from "./screens/Progress";
import { SettingsScreen, type SettingsTab } from "./screens/Settings";
import { SetupScreen } from "./screens/Setup";
import { StudyScreen, type StudyTarget } from "./screens/Study";
import type {
  AppSettings,
  Lang,
  Levels,
  Placement,
  PlacementTest,
  Profile,
  ResourceSkill,
  UpdateState,
} from "./types";

type Phase =
  | { kind: "booting" }
  | { kind: "failed"; message: string }
  | { kind: "setup" }
  | { kind: "ready"; profile: Profile; levels: Levels | null; settings: AppSettings };

type Page =
  | { kind: "home" }
  | { kind: "plan"; restart?: boolean }
  | { kind: "focus" }
  | { kind: "library"; skill?: ResourceSkill }
  | { kind: "progress" }
  | { kind: "answers" } // v0.0.17
  | { kind: "settings"; tab?: SettingsTab }
  | { kind: "study"; study: StudyTarget; back: Page }
  // v0.0.21: `chain` runs Dalilk's two quick tests one after the other (the placement page)
  | { kind: "test"; test: PlacementTest; back: Page; chain?: boolean }
  // v0.0.20 (D-051): «اعرف امتحانك» once, the quick tests, the result, the detailed test
  | { kind: "know_exam" }
  | { kind: "placement" }
  | { kind: "result" }
  | { kind: "detailed" };

const STATE_ATTR: Record<Phase["kind"], string> = {
  booting: "booting",
  failed: "error",
  setup: "setup",
  ready: "home",
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function waitForBackend(): Promise<void> {
  for (;;) {
    try {
      await api.health();
      return;
    } catch (e) {
      if (e instanceof ApiError && e.code === "backend_starting") {
        await sleep(300);
        continue;
      }
      throw e;
    }
  }
}

async function loadUser(): Promise<Phase> {
  try {
    const profile = await api.profile();
    const [levels, settings] = await Promise.all([api.levels(), api.settings()]);
    return { kind: "ready", profile, levels, settings };
  } catch (e) {
    if (e instanceof ApiError && e.code === "no_profile") return { kind: "setup" };
    throw e;
  }
}

export function App() {
  const [phase, setPhase] = useState<Phase>({ kind: "booting" });
  const [lang, setLang] = useState<Lang>("ar");
  const [page, setPage] = useState<Page>({ kind: "home" });
  const [placements, setPlacements] = useState<Placement[]>([]);
  const [update, setUpdate] = useState<UpdateState | null>(null);
  const started = useRef(false);

  useEffect(() => {
    const bridge = window.ipBridge;
    if (!bridge?.updates) return;
    void bridge.updates.state().then(setUpdate);
    return bridge.updates.onState(setUpdate);
  }, []);

  const boot = useCallback(async () => {
    setPhase({ kind: "booting" });
    try {
      await waitForBackend();
      const next = await loadUser();
      if (next.kind === "ready") {
        setLang(next.profile.interface_language);
        if (next.settings.know_exam_seen !== true) setPage({ kind: "know_exam" });
      }
      setPhase(next);
    } catch (e) {
      setPhase({ kind: "failed", message: e instanceof Error ? e.message : String(e) });
    }
  }, []);

  useEffect(() => {
    if (started.current) return; // StrictMode runs effects twice in development
    started.current = true;
    void boot();
    return onBackendFailure((message) => setPhase({ kind: "failed", message }));
  }, [boot]);

  const retry = async (restoreCompatible = false) => {
    if (window.ipBridge) await window.ipBridge.restartBackend({ restoreCompatible });
    await boot();
  };

  const reloadUser = async (afterSetup = false) => {
    const next = await loadUser();
    if (next.kind === "ready") setLang(next.profile.interface_language);
    // v0.0.21 (owner): setup now holds «اعرف امتحانك» and the tests; it ends on the result
    setPage(
      afterSetup
        ? { kind: "result" }
        : next.kind === "ready" && next.settings.know_exam_seen !== true
          ? { kind: "know_exam" }
          : { kind: "home" },
    );
    setPhase(next);
  };

  const refreshLevels = async () => {
    if (phase.kind !== "ready") return;
    const levels = await api.levels();
    setPhase((p) => (p.kind === "ready" ? { ...p, levels } : p));
  };

  const openTest = async (test: PlacementTest, back: Page, chain = false) => {
    setPlacements(await api.placements().catch(() => []));
    setPage({ kind: "test", test, back, chain });
  };

  return (
    <I18nProvider lang={lang}>
      <div data-testid="app-state" data-state={STATE_ATTR[phase.kind]} className="app">
        {phase.kind === "booting" && <BootScreen />}
        {phase.kind === "failed" && (
          <FailedScreen
            message={phase.message}
            onRetry={() => retry()}
            onRestoreCompatible={() => retry(true)}
          />
        )}
        {phase.kind === "setup" && (
          <SetupScreen lang={lang} onLangChange={setLang} onDone={() => void reloadUser(true)} />
        )}
        {phase.kind === "ready" && (
          <Shell page={page} onNavigate={setPage} update={update}>
            {page.kind === "home" && (
              <HomeScreen
                profile={phase.profile}
                levels={phase.levels}
                onStudy={(study) => setPage({ kind: "study", study, back: page })}
                onOpenLibrary={(skill) => setPage({ kind: "library", skill })}
                onOpenSettings={(tab) => setPage({ kind: "settings", tab })}
                onContinue={() => setPage({ kind: "focus" })}
                onOpenPlan={(restart) => setPage({ kind: "plan", restart })}
                onOpenPlacement={() => setPage({ kind: "placement" })}
                onDetailed={() => setPage({ kind: "detailed" })}
                onOpenProfile={() => setPage({ kind: "settings", tab: "profile" })}
              />
            )}
            {page.kind === "know_exam" && (
              <KnowExamScreen
                onNext={() => {
                  void api
                    .saveSettings({ know_exam_seen: true })
                    .then((settings) => setPhase((p) => (p.kind === "ready" ? { ...p, settings } : p)));
                  setPage({ kind: "placement" });
                }}
              />
            )}
            {page.kind === "placement" && (
              <PlacementScreen
                onOpenTest={(test) => void openTest(test, { kind: "placement" }, true)}
                onNext={() => {
                  void refreshLevels();
                  setPage({ kind: "result" });
                }}
                onDetailed={() => setPage({ kind: "detailed" })}
              />
            )}
            {page.kind === "result" && (
              <PlacementResult
                profile={phase.profile}
                onStarted={() => setPage({ kind: "home" })}
                onDetailed={() => setPage({ kind: "detailed" })}
                onOpenPlan={(restart) => setPage({ kind: "plan", restart })}
                onOpenProfile={() => setPage({ kind: "settings", tab: "profile" })}
              />
            )}
            {page.kind === "detailed" && (
              <DetailedScreen
                onStudy={(study) => setPage({ kind: "study", study, back: page })}
                onBack={() => setPage({ kind: "result" })}
              />
            )}
            {page.kind === "plan" && (
              <PlanScreen
                key={page.restart ? "restart" : "plan"}
                profile={phase.profile}
                restart={page.restart}
                onProfileSaved={(profile) => setPhase({ ...phase, profile })}
                onContinue={() => setPage({ kind: "focus" })}
                onOpenSettings={() => setPage({ kind: "settings", tab: "profile" })}
                onOpenLevels={() => setPage({ kind: "settings", tab: "levels" })}
                onOpenData={() => setPage({ kind: "settings", tab: "data" })}
              />
            )}
            {page.kind === "focus" && (
              <FocusRunner
                keepSignIn={phase.settings.web_keep_signin === true}
                settings={phase.settings}
                profile={phase.profile}
                onExit={() => setPage({ kind: "home" })}
                onOpenLibrary={() => setPage({ kind: "library" })}
                onDetailed={() => setPage({ kind: "detailed" })}
                onOpenPlan={(restart) => setPage({ kind: "plan", restart })}
                onOpenProfile={() => setPage({ kind: "settings", tab: "profile" })}
              />
            )}
            {page.kind === "progress" && (
              <ProgressScreen profile={phase.profile} onLevelsChanged={() => void refreshLevels()} />
            )}
            {page.kind === "answers" && <AnswersScreen />}
            {page.kind === "library" && (
              <LibraryScreen
                initialFilter={page.skill}
                levels={phase.levels}
                examFormat={phase.settings.exam_format}
                onStudy={(study) => setPage({ kind: "study", study, back: page })}
              />
            )}
            {page.kind === "study" && (
              <StudyScreen
                study={page.study}
                keepSignIn={phase.settings.web_keep_signin === true}
                onBack={() => setPage(page.back)}
              />
            )}
            {page.kind === "test" && page.chain && (
              <TestRunner
                test={page.test}
                chain
                keepSignIn={phase.settings.web_keep_signin === true}
                existing={placements}
                onSaved={(p) => {
                  setPlacements((list) => [p, ...list]);
                  void refreshLevels();
                }}
                onDone={() => setPage(page.back)}
              />
            )}
            {page.kind === "test" && !page.chain && (
              <PlacementTestView
                test={page.test}
                keepSignIn={phase.settings.web_keep_signin === true}
                existing={placements}
                onSaved={(p) => {
                  setPlacements((list) => [p, ...list]);
                  void refreshLevels();
                }}
                onBack={() => setPage(page.back)}
              />
            )}
            {page.kind === "settings" && (
              <SettingsScreen
                key={page.tab ?? "profile"}
                profile={phase.profile}
                levels={phase.levels}
                settings={phase.settings}
                initialTab={page.tab}
                onProfileSaved={(profile) => {
                  setLang(profile.interface_language);
                  setPhase({ ...phase, profile });
                }}
                onLevelsChanged={(levels) => setPhase({ ...phase, levels })}
                onSettingsChanged={(settings) => setPhase({ ...phase, settings })}
                onDataReplaced={() => reloadUser()}
                onOpenTest={(test) => void openTest(test, { kind: "settings", tab: "levels" })}
                onOpenSite={(study) =>
                  setPage({ kind: "study", study, back: { kind: "settings", tab: "accounts" } })
                }
              />
            )}
          </Shell>
        )}
      </div>
    </I18nProvider>
  );
}

const NAV: {
  kind: "home" | "plan" | "progress" | "answers" | "library" | "settings";
  icon: IconName;
}[] = [
  { kind: "home", icon: "home" },
  { kind: "plan", icon: "route" },
  { kind: "progress", icon: "trend" },
  { kind: "answers", icon: "file" },
  { kind: "library", icon: "library" },
  { kind: "settings", icon: "settings" },
];

function Shell(props: {
  page: Page;
  onNavigate: (p: Page) => void;
  update: UpdateState | null;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  const focus = props.page.kind === "focus";
  const fixed = focus || props.page.kind === "study" || props.page.kind === "test";
  const newVersion =
    props.update && ["available", "downloaded"].includes(props.update.status) && !props.update.downgrade;
  return (
    <div className="shell">
      {!focus && (
      <nav className="topbar">
        <span className="brand">
          <BrandMark size={32} />
          <span dir="ltr">{t("app_name")}</span>
        </span>
        {NAV.map((item) => {
          const kind = ["know_exam", "placement", "result", "detailed"].includes(props.page.kind)
            ? "home"
            : props.page.kind;
          const active = kind === item.kind;
          return (
            <button
              key={item.kind}
              className={active ? "active" : ""}
              aria-current={active ? "page" : undefined}
              onClick={() => props.onNavigate({ kind: item.kind })}
            >
              <Icon name={item.icon} size={16} />
              {t(`nav_${item.kind}`)}
            </button>
          );
        })}
        {props.page.kind === "study" && props.page.study.timer && (
          <span className="pill pill-live">
            <span className="live-dot" aria-hidden="true" />
            {t("nav_studying")}
          </span>
        )}
        {newVersion && (
          <button
            className="pill pill-update"
            onClick={() => props.onNavigate({ kind: "settings", tab: "update" })}
          >
            <Icon name="download" size={14} /> {t("nav_new_version", { v: props.update?.version ?? "" })}
          </button>
        )}
      </nav>
      )}
      <main className={fixed ? "main-fixed" : "main-scroll"}>{props.children}</main>
    </div>
  );
}
