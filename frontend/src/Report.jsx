import { useEffect, useRef, useState } from "react";
import { Check, Flag, Ellipsis, Link } from "lucide-react";
import { useApp } from "./store";

export function Report({ p, children, expanded: controlled, onExpand }) {
  const { busy, update } = useApp();
  const [local, setLocal] = useState(false);
  const expanded = controlled ?? local;
  const setExpanded = onExpand ?? setLocal;
  const [received, setReceived] = useState(false);
  const form = useRef(null);

  function closeReport() {
    const trigger =
      more.current?.querySelector(".more-trigger") ??
      form.current?.parentElement.querySelector(".report-line button");
    setExpanded(false);
    trigger?.focus({ preventScroll: true });
  }

  async function submit(e) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    if (await update("report", { id: p.id, reason: fields.get("reason"), note: fields.get("note") })) {
      closeReport();
      setReceived(true);
    }
  }

  const [show, setShow] = useState(false);
  const [copied, setCopied] = useState(null);
  const more = useRef(null);
  useEffect(() => {
    if (!show) return;
    const outside = (e) => {
      if (!more.current?.contains(e.target)) setShow(false);
    };
    function escape(e) {
      if (e.key !== "Escape") return;
      e.preventDefault();
      setShow(false);
      more.current?.querySelector("button")?.focus();
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [show]);
  const link = new URL("/", location.origin);
  link.searchParams.set("product", p.id);
  const reportAction = received ? (
    <span role="status">
      <Check /> Report received
    </span>
  ) : (
    <button
      aria-expanded={expanded}
      onClick={() => {
        setShow(false);
        setExpanded(!expanded);
        if (!expanded)
          requestAnimationFrame(() => {
            form.current?.querySelector("select")?.focus({ preventScroll: true });
            form.current?.scrollIntoView({ block: "nearest" });
          });
      }}
    >
      <Flag /> Report issue
    </button>
  );
  return (
    <div className="product-report">
      <div className="report-line">
        {children}
        {children ? (
          <div className="more-options" ref={more}>
            <button
              className="more-trigger"
              aria-label="More product actions"
              aria-expanded={show}
              onClick={() => {
                setCopied(null);
                setShow(!show);
              }}
            >
              <Ellipsis />
            </button>
            {show && (
              <div className="product-options">
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(link.href);
                      setCopied(true);
                    } catch {
                      setCopied(false);
                    }
                  }}
                >
                  {copied ? <Check /> : <Link />} {copied ? "Link copied" : "Copy product link"}
                </button>
                {copied === false && (
                  <input
                    aria-label="Product link"
                    readOnly
                    onFocus={(e) => e.target.select()}
                    value={link.href}
                  />
                )}
                {reportAction}
              </div>
            )}
          </div>
        ) : (
          reportAction
        )}
      </div>
      {received && children && (
        <p role="status" className="hint">
          Report received
        </p>
      )}
      {expanded && (
        <form ref={form} className="report-form" onSubmit={submit}>
          <strong>What’s wrong with this listing?</strong>
          <p className="hint">{p.name}</p>
          <select aria-label="Issue" name="reason" required defaultValue="">
            <option value="" disabled>
              Choose an issue
            </option>
            <option value="photo">Wrong or missing photo</option>
            <option value="details">Incorrect details or variant</option>
            <option value="duplicate">Duplicate product</option>
            <option value="link">Broken or incorrect shop link</option>
          </select>
          <textarea
            aria-label="Additional details"
            name="note"
            maxLength={240}
            rows={2}
            placeholder="Add details for the team (optional)"
          />
          <div className="actions">
            <button type="button" className="plain" disabled={busy} onClick={closeReport}>
              Cancel
            </button>
            <button className="primary" disabled={busy}>
              Send report
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
