import { useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { FormError, Modal } from "./UI";
import { useApp } from "./store";

const choices = {
  any: "All styles",
  unisex: "Unisex only",
  feminine: "Feminine",
  masculine: "Masculine",
};

export function PerfumeStyle({ value, onChange }) {
  const [style, only] = value.split("-");
  return (
    <fieldset className="style-field" aria-label="Perfume style">
      <div className="style-options">
        {Object.entries(choices).map(([key, label]) => (
          <label key={key}>
            <input
              type="radio"
              name="perfume-style"
              checked={style === key}
              onChange={() => onChange(key)}
            />
            {label}
          </label>
        ))}
      </div>
      {(style === "feminine" || style === "masculine") && (
        <label className="include-unisex">
          <input
            type="checkbox"
            checked={!only}
            onChange={(event) => onChange(event.target.checked ? style : style + "-only")}
          />
          Include unisex perfumes
        </label>
      )}
    </fieldset>
  );
}

export function EditPerfumeStyle({ value = "any" }) {
  const { update, busy } = useApp();
  const [draft, setDraft] = useState(null);
  const [error, setError] = useState("");
  const [style, only] = value.split("-");
  const label = style === "any" || style === "unisex"
    ? choices[style]
    : choices[style] + (only ? " only" : " + unisex");

  async function save() {
    if (await update("matches", { perfumeStyle: draft }, "", setError)) setDraft(null);
  }

  return (
    <>
      <button
        className="style-edit"
        aria-haspopup="dialog"
        onClick={() => {
          setError("");
          setDraft(value);
        }}
      >
        <SlidersHorizontal aria-hidden="true" /> Perfumes · {label}
      </button>
      {draft !== null && (
        <Modal title="Perfume style" close={() => setDraft(null)}>
          <h2>Perfume style</h2>
          <p>We’ll replace perfumes outside your selection and keep your other matches. To see a wider selection, choose All styles and tap Show 5 more.</p>
          <PerfumeStyle value={draft} onChange={setDraft} />
          <FormError message={error} />
          <div className="actions">
            <button className="plain" onClick={() => setDraft(null)}>Cancel</button>
            <button className="primary" disabled={busy || draft === value} onClick={save}>
              {busy ? "Saving…" : "Save style"}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
