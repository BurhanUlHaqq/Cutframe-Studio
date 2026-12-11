"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Check, Pencil, Plus, Save, Trash2 } from "lucide-react";
import { submit } from "../api";
import { draftFields, useMetadataDrafts } from "../metadata-drafts";
import { SelectField } from "../render-options";
import { gameTitles, youtubeCategories } from "../youtube-details";
import { modelHashes, settingsSections } from "./sections";

const valueLimits = { title: 100, description: 1200, tags: 2000, pinned_comment: 2000, game_title: 100 };
const section = settingsSections.drafts;

export default function MetadataDraftSettings() {
  const id = useId();
  const nameInput = useRef(null);
  const addButton = useRef(null);
  const { drafts, error: loadError, reload } = useMetadataDrafts();
  const [field, setField] = useState("title");
  const [editing, setEditing] = useState(null);
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState({});

  const visible = drafts?.filter((draft) => draft.field === field) || [];
  const fieldLabel = draftFields.find(([key]) => key === field)[1];

  useEffect(() => {
    if (editing) nameInput.current?.focus();
  }, [editing?.id]);

  function changeField(value) {
    setField(value);
    setEditing(null);
    setRemoving(null);
    setNotice({});
  }

  function begin(draft) {
    setNotice({});
    setRemoving(null);
    setEditing(draft);
  }

  function end() {
    setEditing(null);
    requestAnimationFrame(() => addButton.current?.focus());
  }

  async function save(event) {
    event.preventDefault();
    if (busy || !editing) return;
    setBusy(true);
    setNotice({});
    const path = editing.id ? "metadata-drafts/" + editing.id + "/edit/" : "metadata-drafts/";
    try {
      const { name, value } = editing;
      await submit(path, { field, name, value });
      end();
      reload();
      setNotice({ message: "Draft saved." });
    } catch (failure) {
      setNotice({ error: Object.values(failure.fields || {})[0]?.[0]?.message || failure.message });
    } finally {
      setBusy(false);
    }
  }

  async function remove(draft) {
    if (busy) return;
    setBusy(true);
    setNotice({});
    try {
      await submit("metadata-drafts/" + draft.id + "/delete/", {});
      if (editing?.id === draft.id) end();
      setRemoving(null);
      reload();
      setNotice({ message: "Draft deleted." });
      addButton.current?.focus();
    } catch (failure) {
      setNotice({ error: failure.message });
    } finally {
      setBusy(false);
    }
  }

  function change(values) {
    setEditing((current) => ({ ...current, ...values }));
    setNotice({});
  }

  function draftValue() {
    if (field === "category_id") return (
      <SelectField label={fieldLabel} choices={youtubeCategories} value={editing.value} onChange={(value) => change({ value })} />
    );
    const valueId = id + "-value";
    const props = { id: valueId, required: true, maxLength: valueLimits[field], value: editing.value,
                    onChange: (event) => change({ value: event.target.value }) };
    return (
      <div>
        <label htmlFor={valueId}>{fieldLabel}</label>
        {field === "title" || field === "game_title" ? (
          <div className="input-wrap"><input {...props} list={field === "game_title" ? id + "-games" : undefined} /></div>
        ) : <textarea {...props} rows={field === "tags" ? 3 : 5} />}
        {field === "game_title" && <datalist id={id + "-games"}>{gameTitles.map((game) => <option key={game} value={game} />)}</datalist>}
        {field === "tags" && <small>Separate tags with commas or new lines.</small>}
      </div>
    );
  }

  return (
    <section className="panel settings-panel" aria-labelledby={section.id}>
      <div className="panel-heading">
        <span className="heading-icon"><section.Icon size={21} aria-hidden="true" /></span>
        <div>
          <h2 id={section.id} tabIndex={-1}>{section.label}</h2>
          <p>Save text and YouTube details to reuse in clip editors and Publish Studio.</p>
          <a className="metadata-drafts-link" href={"#" + modelHashes.descriptions}>Configure AI metadata</a>
        </div>
      </div>
      <fieldset className="control-group metadata-draft-toolbar" disabled={busy}>
        <legend className="sr-only">Manage drafts by field</legend>
        <SelectField label="Field" choices={draftFields} value={field} onChange={changeField} />
        <button type="button" className="primary-button" ref={addButton}
          onClick={() => begin({ id: "", name: "", value: field === "category_id" ? youtubeCategories[0][0] : "" })}>
          <Plus size={17} aria-hidden="true" /> New draft
        </button>
      </fieldset>
      {editing && <form className="metadata-draft-editor" onSubmit={save} aria-labelledby={id + "-editor"}>
        <h3 id={id + "-editor"}>{editing.id ? "Edit draft" : "New draft"}</h3>
        <fieldset className="control-group" disabled={busy}>
          <legend className="sr-only">Draft details</legend>
          <label htmlFor={id + "-name"}>Draft name</label>
          <div className="input-wrap">
            <input id={id + "-name"} required maxLength={80} value={editing.name} ref={nameInput}
              onChange={(event) => change({ name: event.target.value })} />
          </div>
          {draftValue()}
        </fieldset>
        <div className="settings-buttons">
          <button className="secondary-button" type="button" disabled={busy} onClick={end}>Cancel</button>
          <button className="primary-button" type="submit" disabled={busy || !editing.name.trim() || !editing.value.trim()}>
            <Save size={16} aria-hidden="true" /> {busy ? "Saving…" : "Save draft"}
          </button>
        </div>
      </form>}
      {notice.error && <p className="field-error" role="alert">{notice.error}</p>}
      {notice.message && <p className="settings-saved" role="status"><Check size={16} aria-hidden="true" /> {notice.message}</p>}
      {loadError && <div>
        <p className="field-error" role="alert">{loadError}</p>
        <button type="button" className="secondary-button" onClick={reload}>Reload drafts</button>
      </div>}
      {!drafts && !loadError && <p className="muted" role="status">Loading drafts…</p>}
      {drafts && !visible.length && <p className="muted metadata-draft-empty">No saved drafts for this field yet.</p>}
      {visible.length > 0 && <ul className="metadata-draft-list" aria-label={"Saved drafts for " + fieldLabel.toLowerCase()}>
        {visible.map((draft) => <li key={draft.id}>
          <div className="metadata-draft-preview">
            <strong>{draft.name}</strong>
            <p>{field === "category_id" ? youtubeCategories.find(([key]) => key === draft.value)?.[1] : draft.value}</p>
          </div>
          {removing === draft.id ? <div className="metadata-draft-row-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => setRemoving(null)}>Keep draft</button>
            <button type="button" className="danger-button" disabled={busy} onClick={() => remove(draft)}>Delete draft</button>
          </div> : <div className="metadata-draft-row-actions">
            <button type="button" className="secondary-button" aria-label={"Edit " + draft.name}
              disabled={busy} onClick={() => begin(draft)}><Pencil size={16} aria-hidden="true" /> Edit</button>
            <button type="button" className="secondary-button" aria-label={"Delete " + draft.name}
              disabled={busy} onClick={() => { setRemoving(draft.id); setNotice({}); }}><Trash2 size={16} aria-hidden="true" /></button>
          </div>}
        </li>)}
      </ul>}
    </section>
  );
}
