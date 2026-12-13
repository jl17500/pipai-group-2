import { useRef, useState } from "react";
import { Check, Flag } from "lucide-react";
import { useApp } from "./store";

export function Report({ p, children, expanded: controlled, onExpand }) {
  const { busy, update } = useApp();
  const [local, setLocal] = useState(false);
  const expanded = controlled ?? local;
  const setExpanded = onExpand ?? setLocal;
  const [received, setReceived] = useState(false);
  const form = useRef(null);

  async function submit(e) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    if (await update("report", { id: p.id, reason: fields.get("reason"), note: fields.get("note") })) {
      setExpanded(false);
      setReceived(true);
    }
  }

  return (
    <div className="product-report">
      <div className="report-line">
        {children}
        {received ? (
          <span role="status">
            <Check /> Report received
          </span>
        ) : (
          <button
            aria-expanded={expanded}
            onClick={() => {
              setExpanded(!expanded);
              if (!expanded) requestAnimationFrame(() => form.current?.scrollIntoView({ block: "nearest" }));
            }}
          >
            <Flag /> Report issue
          </button>
        )}
      </div>
      {expanded && (
        <form className="report-form" onSubmit={submit}>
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
            <button type="button" className="plain" disabled={busy} onClick={() => setExpanded(false)}>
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
