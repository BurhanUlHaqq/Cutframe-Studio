"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ArrowRight, Check, ExternalLink } from "lucide-react";
import { submit } from "../../api";
import { DraftPicker, draftSettingsUrl, useMetadataDrafts } from "../../metadata-drafts";
import YouTubeDetails from "../../youtube-details";

const fields = [["title", "Title"], ["description", "Description"]];
const actions = [["", "No change"], ["replace", "Replace all text"], ["prepend", "Add to beginning"],
  ["append", "Add to end"], ["find", "Find and replace"]];
const blank = { action: "", text: "", find: "" };

function ChangeFields({ id, field, label, value, onChange, drafts }) {
  const find = value.action === "find";
  const inputLabel = find ? "Replace with" : value.action === "replace" ? "New text" : "Text to add";
  return (
    <div className="bulk-text-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value.action} onChange={(event) => onChange({ ...value, action: event.target.value })}>
        {actions.map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select>
      {find && <>
        <label htmlFor={id + "-find"}>Find text</label>
        <textarea id={id + "-find"} rows={2} required maxLength={1200} value={value.find}
          onChange={(event) => onChange({ ...value, find: event.target.value })} />
        <small className="muted">Matches are case-sensitive.</small>
      </>}
      {value.action && <>
        <label htmlFor={id + "-text"}>{inputLabel}</label>
        <DraftPicker field={field} drafts={drafts} onChoose={(text) => onChange({ ...value, text })} />
        <textarea id={id + "-text"} rows={3} maxLength={1200} value={value.text}
          placeholder={find ? "Leave blank to remove matching text" : undefined} required={!find}
          onChange={(event) => onChange({ ...value, text: event.target.value })} />
      </>}
    </div>
  );
}

function describeYouTube(details) {
  return [
    details.category_id && (details.category_id === "20" ? "Gaming" : "People & Blogs"),
    details.game_title,
    details.tags?.length > 0 && details.tags.join(", "),
    details.pinned_comment,
  ].filter(Boolean).join("\n");
}

function Preview({ changes, selected }) {
  if (!changes.length) return <p className="muted" role="status">No selected clips would change.</p>;
  return <div className="bulk-text-preview">
    <p role="status"><strong>{changes.length} of {selected} clips will change.</strong></p>
    <ul className="bulk-text-diffs">
      {changes.map(({ index, title, before, after }) => <li key={index}>
        <h3>Clip {index + 1} · {title}</h3>
        {[...fields, ["youtube", "YouTube details"]].filter(([field]) => field in after).map(([field, label]) => {
          const previous = field === "youtube" ? describeYouTube(before[field]) : before[field];
          const updated = field === "youtube" ? describeYouTube(after[field]) : after[field];
          return <div className="bulk-text-diff" key={field}>
            <h4>{label}</h4>
            <div><span>Current</span><p>{previous || "Empty"}</p></div>
            <div><span>Updated</span><p>{updated}</p></div>
          </div>;
        })}
      </li>)}
    </ul>
  </div>;
}

export default function BulkClipEditor({ jobId, indices, onSave, onClose }) {
  const id = useId();
  const { drafts, error: draftError, reload } = useMetadataDrafts();
  const dialog = useRef(null);
  const [edits, setEdits] = useState({ title: blank, description: blank });
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const youtube = edits.youtube;
  const changeYouTube = youtube && (youtube.category_id || youtube.tags.trim() || youtube.pinned_comment.trim());
  const hasChanges = fields.some(([field]) => edits[field].action) || Boolean(changeYouTube);

  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);

  function change(field, edit) {
    setEdits((current) => ({ ...current, [field]: edit }));
    setPreview(null);
    setError("");
  }

  async function save(event) {
    event.preventDefault();
    if (busy || !hasChanges || (preview && !preview.changes.length)) return;
    setBusy(true);
    setError("");
    const payload = { indices };
    for (const [field] of fields) {
      if (edits[field].action) payload[field] = edits[field];
    }
    if (changeYouTube) payload.youtube = youtube;
    if (preview) payload.revision = preview.revision;
    try {
      const result = await submit("jobs/" + jobId + "/clips/bulk-text/", payload);
      if (preview) onSave(result.job, result.updated);
      else setPreview(result);
    } catch (failure) {
      if (failure.status === 409) setPreview(null);
      setError(Object.values(failure.fields || {})[0]?.[0]?.message || failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} className="library-dialog bulk-text-dialog" aria-labelledby={id + "-title"}
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose(); }}>
      <h2 id={id + "-title"}>Bulk edit clip text</h2>
      <div className="metadata-draft-toolbar bulk-metadata-toolbar">
        <p className="muted">{indices.length} {indices.length === 1 ? "clip" : "clips"} selected</p>
        <a className="metadata-drafts-link" href={draftSettingsUrl} target="_blank" rel="noreferrer">
          Manage drafts <ExternalLink size={14} aria-hidden="true" />
        </a>
      </div>
      {draftError && <p className="bulk-draft-error" role="status">Saved drafts couldn’t load.{" "}
        <button type="button" className="metadata-drafts-link" onClick={reload}>Try again</button>
      </p>}
      <form onSubmit={save}>
        <fieldset disabled={busy} className="bulk-text-fields">
          <legend className="sr-only">Text changes</legend>
          {fields.map(([field, label]) => <ChangeFields id={id + "-" + field} key={field} field={field} label={label}
            value={edits[field]} drafts={drafts} onChange={(edit) => change(field, edit)} />)}
        </fieldset>
        <YouTubeDetails bulk disabled={busy} value={youtube} drafts={drafts} onChange={(details) => change("youtube", details)} />
        {preview && <Preview changes={preview.changes} selected={indices.length} />}
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="library-dialog-actions">
          <button className="secondary-button" type="button" disabled={busy} onClick={onClose}>Cancel</button>
          <button className="primary-button" type="submit"
            disabled={busy || !hasChanges || Boolean(preview && !preview.changes.length)}>
            {preview ? <Check size={16} aria-hidden="true" /> : <ArrowRight size={16} aria-hidden="true" />}
            {busy ? preview ? "Saving…" : "Preparing preview…" : preview ? "Save changes" : "Preview changes"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
