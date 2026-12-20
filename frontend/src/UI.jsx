import { useEffect, useRef } from "react";
import { ArrowLeft, ArrowRight, Search, X } from "lucide-react";
import { Art } from "./Art";
import { invalidBudget } from "./pricing";
import { useApp } from "./store";

export function ComparisonSetting({ compact = false }) {
  const { profile, update, busy } = useApp();
  if (profile.isTest || profile.pilotTag || profile.comparePredictions == null) return null;
  const setting = (
    <div className="comparison">
      <label className="toggle">
        <input
          type="checkbox"
          checked={profile.comparePredictions}
          disabled={busy}
          onChange={(e) => update("feedback-settings", { compare: e.target.checked },
            e.target.checked ? "Prediction comparison on" : "Comparison data deleted")}
        />
        Compare my new ratings
      </label>
      <p className="hint">
        Let the team compare predictions from your quiz and past ratings with your first score
        for each new scent, even after edits. We also save where you rated it in the app.
        Turn this off in Account to delete comparison data and keep your ratings.
      </p>
    </div>
  );
  return compact ? (
    <details className="comparison-option">
      <summary>Help test predictions (optional)</summary>
      {setting}
    </details>
  ) : setting;
}

export function Modal({ close, cancel, back, backLabel, title, children }) {
  const ref = useRef();
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches)
      dialog.querySelector("[data-focus]")?.focus();
    // On iOS the keyboard can shrink only the visual viewport.
    const viewport = window.visualViewport;
    function fitSheet() {
      if (!viewport || viewport.scale !== 1) return;
      const inset = Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop);
      dialog.style.setProperty("--keyboard", inset + "px");
      dialog.style.setProperty("--visible-height", viewport.height + "px");
    }
    fitSheet();
    viewport?.addEventListener("resize", fitSheet);
    viewport?.addEventListener("scroll", fitSheet);
    return () => {
      viewport?.removeEventListener("resize", fitSheet);
      viewport?.removeEventListener("scroll", fitSheet);
      dialog.close();
    };
  }, []);
  useEffect(() => {
    if (title !== "detail") return;
    const dialog = ref.current;
    const tools = dialog.querySelector(".modal-tools");
    function syncIndicator() {
      const { clientHeight, scrollHeight, scrollTop } = dialog;
      const range = scrollHeight - clientHeight;
      const track = Math.max(0, clientHeight - 44);
      const height = range > 0 ? Math.max(28, (track * clientHeight) / scrollHeight) : 0;
      const progress = range > 0 ? Math.max(0, Math.min(1, scrollTop / range)) : 0;
      tools.style.setProperty("--thumb-height", height + "px");
      tools.style.setProperty("--thumb-offset", progress * (track - height) + "px");
    }
    const observer = new ResizeObserver(syncIndicator);
    observer.observe(dialog);
    observer.observe(dialog.querySelector(".sheet"));
    dialog.addEventListener("scroll", syncIndicator, { passive: true });
    return () => {
      observer.disconnect();
      dialog.removeEventListener("scroll", syncIndicator);
    };
  }, [title]);
  return (
    <dialog
      ref={ref}
      aria-label={title === "log" ? "Log a scent" : title}
      className={"modal " + title.toLowerCase().replaceAll(" ", "-")}
      onCancel={(event) => {
        // Escape and the native dialog Back gesture should unwind one product.
        event.preventDefault();
        (cancel || back || close)();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="sheet">
        <div className="modal-tools">
          {back && (
            <button className="back circle" aria-label={backLabel} onClick={back}>
              <ArrowLeft />
            </button>
          )}
          <button className="close circle" aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function FormError({ message }) {
  const ref = useRef(null);
  useEffect(() => {
    if (message && ref.current) {
      const button = ref.current.nextElementSibling;
      (button || ref.current).scrollIntoView({ block: "nearest" });
      ref.current.scrollIntoView({ block: "nearest" });
    }
  }, [message]);
  return message ? (
    <p ref={ref} className="form-error" role="alert">
      {message}
    </p>
  ) : null;
}

export function SearchBox({ value, onChange, placeholder = "Search products, brands, notes…", focus }) {
  const input = useRef();
  return (
    <div className="search">
      <Search />
      <input
        ref={input}
        data-focus={focus || undefined}
        type="search"
        value={value}
        aria-label={placeholder}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
      />
      {value && (
        <button
          aria-label="Clear search"
          onClick={() => {
            onChange("");
            input.current.focus();
          }}
        >
          <X />
        </button>
      )}
    </div>
  );
}

export function Empty({ title, text, action, click }) {
  const { products } = useApp();
  return (
    <div className="empty">
      <div className="empty-art" aria-hidden="true">
        {[4, 0, 3].map((i) => products[i] && <Art key={i} p={products[i]} />)}
        {products.length > 0 && (
          <span className="round-mark">
            <img src="/scentbook.svg" alt="" />
          </span>
        )}
      </div>
      <h2>{title}</h2>
      <p>{text}</p>
      {click && (
        <button className="primary" onClick={click}>
          {action}
          <ArrowRight />
        </button>
      )}
    </div>
  );
}

export function PriceRange({ value, onChange }) {
  return (
    <div className="budget">
      <div className="filter-pair">
        {["min", "max"].map((key) => (
          <label key={key}>
            {key === "min" ? "Min price" : "Max price"}
            <span>
              $
              <input
                type="number"
                inputMode="decimal"
                min="0"
                step="0.01"
                placeholder={key === "min" ? "0" : "Any"}
                value={value[key]}
                onChange={(e) =>
                  onChange({ ...value, [key]: e.target.valueAsNumber < 0 ? "" : e.target.value })
                }
              />
            </span>
          </label>
        ))}
      </div>
      {invalidBudget(value) && <p role="alert">Minimum price exceeds maximum.</p>}
    </div>
  );
}
