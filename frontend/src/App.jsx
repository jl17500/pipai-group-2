import { invite, track, usePilot } from "./pilot";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  Bookmark,
  Check,
  ChevronDown,
  Compass,
  Plus,
  Sparkles,
  UserRound,
  UsersRound,
  X,
} from "lucide-react";
import { notePhoto } from "./scents";
import { catalog } from "./catalog";
import { Store } from "./store";
import { Empty, Modal } from "./UI";
import { Detail, Log } from "./Product";
import { Discover, Matches, LoadingGrid } from "./Discover";
import { Lists, Friends, Account, TestProfiles } from "./Library";
import Quiz from "./Quiz";

const nav = [
  ["discover", Compass, "Discover"],
  ["matches", Sparkles, "For you"],
  ["lists", Bookmark, "My lists"],
  ["friends", UsersRound, "Friends"],
];
const empty = { saved: [], ratings: [] };
const isQuizLink = (url) =>
  url.pathname === "/quiz" || url.pathname === "/quiz/" || url.searchParams.get("quiz") === "1";
const currentPage = () =>
  location.hash.startsWith("#brand/")
    ? location.hash.slice(1)
    : nav.find(([key]) => location.hash === "#" + key)?.[0] || "discover";

const previewKey = "scentbook.testProfile";
const invitation = invite();
if (invitation) sessionStorage.removeItem(previewKey);
let activeTest = sessionStorage.getItem(previewKey);

async function api(path, body, testName = activeTest) {
  const headers = {};
  if (testName && !path.startsWith("catalog")) headers["X-Test-Profile"] = testName;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/" + path, {
    headers,
    method: body === undefined ? "GET" : "POST",
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Please try again.");
  return result;
}

// Start once as soon as the entry script arrives. This lets the catalog
// download while React renders without delaying the script itself.
const initialCatalog = api("catalog?offers=4").then(catalog).catch(() => null);

// Share the initial request between StrictMode renders to avoid creating duplicate guest sessions.
let initialProfile;
export default function App() {
  const [profile, setProfile] = useState(empty);
  usePilot(profile.pilotTag, profile.comparePredictions && !profile.isTest ? profile.username : null);
  const header = useRef(null);
  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => entry.target.classList.toggle("scrolled", entry.intersectionRatio < 0.95),
      { threshold: 0.95 },
    );
    observer.observe(header.current);
    return () => observer.disconnect();
  }, []);
  const testUser = profile.isTest && profile.testProfiles.find((p) => p.name === profile.username);
  const [products, setProducts] = useState([]);
  const [page, setPage] = useState(currentPage);
  const [modal, setModal] = useState(() => (isQuizLink(new URL(location.href)) ? { type: "quiz" } : null));
  // Browser entries contain only a key. Keep the live product stack (including
  // its underlying log sheet) in this tab, never in the URL or local storage.
  const sheets = useRef(new Map());
  const nextSheet = useRef(0);
  const afterClose = useRef(undefined);
  // Only the step and a navigation key go into history. Answers stay in memory
  // across dismissals, and are discarded on completion or profile changes.
  const quiz = useRef({ step: 1 });
  const finishingQuiz = useRef(false);
  const focusMatches = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const [failed, setFailed] = useState(false);
  const [list, setList] = useState("saved");
  const byId = useMemo(() => Object.fromEntries(products.map((p) => [p.id, p])), [products]);
  const rated = useMemo(() => Object.fromEntries(profile.ratings.map((r) => [r.id, r])), [profile]);

  function showStep(step) {
    const draft = quiz.current;
    draft.step = step;
    history.pushState({ quizKey: draft.key, step }, "");
    setModal({ type: "quiz", step });
  }
  useLayoutEffect(() => {
    if (modal?.type !== "quiz" || modal.step) return;
    const draft = quiz.current;
    if (draft.key && history.state?.quizKey === draft.key) return;
    draft.key = crypto.getRandomValues(new Uint32Array(2)).join("-");
    const entry = new URL(location.href);
    // A direct link also needs an in-app destination below step one.
    if (isQuizLink(entry) && !history.state?.quizKey) {
      const base = new URL(entry);
      base.pathname = "/";
      base.searchParams.delete("quiz");
      if (invitation) base.hash = "";
      history.replaceState(null, "", base);
    }
    if (history.state?.quizKey) {
      // A reload keeps the direct link, but has no in-memory answers.
      history.replaceState({ quizKey: draft.key, step: 1 }, "");
    } else {
      history.pushState({ quizKey: draft.key, step: 1 }, "", entry);
    }
    for (let step = 2; step <= draft.step; step++) {
      history.pushState({ quizKey: draft.key, step }, "");
    }
    setModal({ type: "quiz", step: draft.step });
  }, [modal]);

  useEffect(() => {
    initialProfile ??= invitation
      ? api("pilot/join", { code: invitation })
          .then((result) => {
            const url = new URL(location.href);
            url.hash = "";
            history.replaceState(history.state, "", url);
            return result;
          })
          .catch((err) => {
            setError(err.message);
            return api("profile");
          })
      : api("profile").catch((error) => {
          if (!activeTest) throw error;
          activeTest = null;
          sessionStorage.removeItem(previewKey);
          return api("profile");
        });
    initialProfile.then((next) => {
      setProfile(next);
      if (next.needsQuiz || next.needsEmail) {
        setModal((current) => current ?? { type: next.needsQuiz ? "quiz" : "account" });
      }
    }).catch(() => setUnavailable(true));
    initialCatalog.then((rows) => rows ? setProducts(rows) : setFailed(true));
    function restore(event) {
      if (finishingQuiz.current) {
        const locked = finishingQuiz.current === "account";
        finishingQuiz.current = false;
        quiz.current = { step: 1 };
        focusMatches.current = !locked;
        setModal(locked ? { type: "account" } : null);
        setPage("matches");
        history.replaceState(null, "", "#matches");
        window.scrollTo(0, 0);
        return;
      }
      if (event.state?.quizKey && event.state.quizKey === quiz.current.key) {
        quiz.current.step = event.state.step;
        setModal({ type: "quiz", step: event.state.step });
        setError("");
        return;
      }
      const saved = sheets.current.get(event.state?.productSheet);
      const forced = afterClose.current;
      afterClose.current = undefined;
      setModal((current) => {
        if (forced !== undefined) return forced;
        if (saved) return saved;
        if (current?.type !== "detail") return null;
        while (current?.type === "detail") current = current.back;
        return current;
      });
      setError("");
      setToast("");
    }
    function navigate() {
      setPage(currentPage());
      if (sheets.current.has(history.state?.productSheet) || history.state?.quizKey) return;
      setModal(null);
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", navigate);
    window.addEventListener("popstate", restore);
    return () => {
      window.removeEventListener("hashchange", navigate);
      window.removeEventListener("popstate", restore);
    };
  }, []);
  useEffect(() => {
    const url = new URL(location.href);
    if (isQuizLink(url) || !profile.testProfiles || !url.searchParams.has("profiles")) return;
    url.searchParams.delete("profiles");
    history.replaceState(history.state, "", url);
    open("profiles");
  }, [profile]);
  useEffect(() => {
    const url = new URL(location.href);
    if (isQuizLink(url)) return;
    const product = url.searchParams.get("product");
    if (!product || !byId[product]) return;
    const section = url.searchParams.get("view");
    url.searchParams.delete("product");
    url.searchParams.delete("view");
    history.replaceState(null, "", url);
    showProduct({
      type: "detail",
      id: product,
      section: ["shop", "rate"].includes(section) ? section : null,
      back: null,
    });
  }, [byId]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 2100);
    return () => clearTimeout(timer);
  }, [toast]);

  function showProduct(sheet) {
    const key = ++nextSheet.current;
    const depth = sheet.back?.type === "detail" ? sheet.back.depth + 1 : 1;
    const current = { ...sheet, depth };
    sheets.current.set(key, current);
    history.pushState({ productSheet: key }, "");
    setModal(current);
  }
  function leaveProducts(next = null) {
    if (modal?.type === "detail" && sheets.current.has(history.state?.productSheet)) {
      afterClose.current = next;
      history.go(-modal.depth);
    } else setModal(next);
  }
  function open(type, id, section, size, comparison) {
    if (!type && modal?.type === "quiz") {
      history.go(-quiz.current.step);
      return;
    }
    setError("");
    setToast("");
    if (type === "detail") {
      track("open", id);
      showProduct({ type, id, section, size, comparison, back: modal });
    } else if (type && modal?.type === "detail") {
      leaveProducts({ type, id, section, size, comparison });
    } else setModal(type ? { type, id, section, size, comparison } : null);
  }
  function go(key) {
    open(null);
    location.hash = key;
    window.scrollTo(0, 0);
  }
  async function update(action, data, message = "", onError = setError) {
    if (busy) return false;
    setBusy(true);
    setError("");
    try {
      const next = await api(action, data);
      // A paused retake should pick up the style just saved on the matches page.
      if (action === "matches" && data.perfumeStyle && quiz.current.prefs)
        quiz.current.prefs = { ...quiz.current.prefs, perfumeStyle: data.perfumeStyle };
      const signedOut = ["logout", "logout-all", "delete-account"].includes(action);
      if (action === "login" || signedOut) {
        sheets.current.clear();
        quiz.current = { step: 1 };
      }
      if (next.matches && ["register", "login", "email"].includes(action)) focusMatches.current = true;
      if (signedOut) setProfile(empty);
      setProfile(signedOut ? await api("profile") : next);
      setUnavailable(false);
      setToast(message);
      return next;
    } catch (e) {
      onError(
        e instanceof TypeError || e instanceof SyntaxError ? "Connection failed. Try again." : e.message,
      );
      return false;
    } finally {
      setBusy(false);
    }
  }
  async function selectProfile(name) {
    if (busy) return;
    setBusy(true);
    try {
      const next = await api("profile", undefined, name);
      if (name) sessionStorage.setItem(previewKey, name);
      else sessionStorage.removeItem(previewKey);
      activeTest = name;
      setProfile(next);
      sheets.current.clear();
      quiz.current = { step: 1 };
      setList("saved");
      go(name && next.matches ? "matches" : "lists");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function finish(answers, onError) {
    const draft = quiz.current;
    const next = await update("matches", { answers }, "", onError);
    if (!next) return;
    if (draft !== quiz.current) return;
    // Drop the draft only when the sheet unmounts. A final render of the
    // submitted quiz can otherwise write its answers into the next retake.
    if (history.state?.quizKey === draft.key) {
      finishingQuiz.current = next.resultsLocked ? "account" : "matches";
      history.go(-history.state.step);
    } else {
      quiz.current = { step: 1 };
    }
  }
  useEffect(() => {
    if (focusMatches.current && page === "matches" && products.length && !modal) {
      focusMatches.current = false;
      document.querySelector(".profile-banner h1")?.focus({ preventScroll: true });
    }
  }, [page, products, modal]);
  // A recommendation opens in the same sheet. Keep each earlier product's
  // controls and scroll position alive until the user backs out or closes it.
  const details = [];
  for (let entry = modal; entry?.type === "detail"; entry = entry.back) {
    details.push(entry);
  }
  details.reverse();
  // Product details opened from the log share its dialog and keep the draft mounted.
  const fromLog = modal?.type === "log" || details[0]?.back?.type === "log";

  const status = (
    <>
      {error && (
        <div className="error" role="alert">
          {error}
          <button aria-label="Dismiss" onClick={() => setError("")}>
            <X />
          </button>
        </div>
      )}
      {toast && (
        <div className="toast" role="status">
          <Check />
          {toast}
        </div>
      )}
    </>
  );
  const log = (
    <button onClick={() => open("log")} className="log" aria-label="Log a scent" title="Log a scent">
      <Plus aria-hidden="true" />
    </button>
  );
  return (
    <Store.Provider value={{ products, byId, profile, rated, open, go, update, busy, list, setList }}>
      <header className="top" ref={header}>
        <div className="wrap">
          <a href="#discover" className="logo">
            <img src="/scentbook.svg" alt="" />
            Scentbook
          </a>
          <nav aria-label="Main">
            {nav.map(([key, Icon, label]) => (
              <a
                href={"#" + key}
                key={key}
                aria-current={
                  page === key || (key === "discover" && page.startsWith("brand/")) ? "page" : undefined
                }
              >
                <Icon />
                {label}
              </a>
            ))}
            {log}
          </nav>
          <div className="tools">
            {log}
            <button
              className={profile.isTest ? "account test-account" : "account"}
              aria-label={
                profile.isTest
                  ? "Test profile " + profile.username
                  : profile.username || "Account and sign in"
              }
              onClick={() => open("account")}
            >
              {testUser ? (
                <>
                  <img alt="" src={notePhoto(testUser.notes.split(" & ")[0])} />
                  <span>
                    <strong className="capitalize">{profile.username}</strong>
                    Test profile
                  </span>
                  <ChevronDown />
                </>
              ) : (
                profile.username?.[0] || <UserRound />
              )}
            </button>
          </div>
        </div>
      </header>
      <main className="wrap" key={profile.isTest ? profile.username : "personal"}>
        {unavailable && (
          <p role="alert">
            Your library couldn’t load.{" "}
            <button className="link" onClick={() => location.reload()}>
              Retry
            </button>
          </p>
        )}
        {failed ? (
          <Empty title="Couldn’t load the catalog" action="Try again" click={() => location.reload()} />
        ) : (
          <>
            <div hidden={page !== "discover"}>
              <Discover />
            </div>
            {!products.length && page !== "discover" && <LoadingGrid />}
            {products.length > 0 && page.startsWith("brand/") && (
              <Discover key={page} brandPath={page.slice(6)} />
            )}
            {products.length > 0 && page === "matches" && <Matches />}
            {products.length > 0 && page === "lists" && <Lists />}
            {products.length > 0 && page === "friends" && <Friends />}
          </>
        )}
      </main>
      {!modal && status}
      {modal && (
        <Modal
          cancel={modal.type === "quiz" ? () => history.back() : undefined}
          close={() => (modal.type === "detail" ? leaveProducts() : open(null))}
          back={
            modal.back
              ? () => {
                  history.back();
                  setError("");
                  setToast("");
                }
              : null
          }
          title={modal.type}
          backLabel={modal.back?.type === "log" ? "Back to log" : "Previous product"}
          key={fromLog ? "log" : modal.type}
        >
          {modal.type === "quiz" && modal.step && (
            <Quiz
              draft={quiz.current}
              step={modal.step}
              next={() => showStep(modal.step + 1)}
              finish={finish}
              busy={busy}
            />
          )}
          {details.map((entry, depth) => (
            <Detail
              key={depth + ":" + entry.id}
              active={entry === modal}
              p={byId[entry.id]}
              section={entry.section}
              initialSize={entry.size}
              comparison={entry.comparison}
            />
          ))}
          {modal.type === "account" && <Account selectProfile={selectProfile} />}
          {modal.type === "profiles" && <TestProfiles selectProfile={selectProfile} />}
          {fromLog && (
            <Log
              active={modal.type === "log"}
              onRated={(stars) => {
                if (page === "lists" && stars) setList("tried");
                setModal(null);
              }}
              failed={failed}
            />
          )}
          {status}
        </Modal>
      )}
    </Store.Provider>
  );
}
