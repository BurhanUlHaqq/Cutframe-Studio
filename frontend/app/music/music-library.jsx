"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AudioLines, Download, FileAudio, ImageUp, Music2, Pencil, Play, Plus, Search, Star, Trash2, Upload, X, Youtube } from "lucide-react";
import { api, submit, uploadMedia } from "../api";
import { formatSourceTimestamp } from "../source-range-options";
import YouTubeImports from "./youtube-imports";
import TrackCover from "./track-cover";

const blank = { title: "", artist: "", credit: "" };

function CoverEditor({ track, maxBytes, onSaved, onBusy }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function updateCover(payload) {
    setBusy(true);
    onBusy(true);
    setError("");
    setMessage("");
    try {
      const update = await submit("music/" + track.id + "/cover/", payload);
      onSaved(update);
      setMessage(update.thumbnail_url ? "Cover saved." : "Cover removed.");
    } catch (failure) {
      setError(failure.fields?.cover?.[0]?.message || failure.message);
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }

  function select(event) {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > maxBytes) {
      setMessage("");
      setError("Choose a cover image up to 5 MB.");
      return;
    }
    const body = new FormData();
    body.set("cover", file);
    updateCover(body);
  }

  return <section className="music-cover-editor" aria-label="Track cover">
    <h3>Cover art</h3>
    <div className="music-cover-editor-body">
      <span className="music-glyph music-cover-editor-preview"><TrackCover track={track} fallback={Music2} size={64} /></span>
      <div className="music-cover-editor-actions">
        <label className="secondary-button music-cover-file" data-busy={busy}>
          <ImageUp size={15} aria-hidden="true" /> Upload image
          <input className="sr-only" type="file" accept="image/jpeg,image/png,image/webp" aria-label="Upload cover image"
            disabled={busy} onChange={select} />
        </label>
        {track.source_url && <button className="secondary-button" type="button" disabled={busy}
          onClick={() => updateCover({ action: "youtube" })}>Use YouTube thumbnail</button>}
        {track.thumbnail_url && <button className="secondary-button" type="button" disabled={busy}
          onClick={() => updateCover({ action: "remove" })}>Remove cover</button>}
      </div>
    </div>
    {error ? <small className="field-error" role="alert">{error}</small> :
      <small className="selection-hint" role="status">{busy ? "Saving cover…" : message || "JPG, PNG or WebP up to 5 MB."}</small>}
  </section>;
}

function TrackFields({ values, onChange, errors }) {
  return (
    <>
      <div className="options">
        {[["title", "Track title", 120], ["artist", "Artist", 100]].map(([key, label, max]) => <label key={key} className="sound-field">
          <span>{label}</span>
          <input type="text" maxLength={max} value={values[key]} onChange={(event) => onChange({ ...values, [key]: event.target.value })} />
          {errors[key] && <small className="field-error" role="alert">{errors[key][0].message}</small>}
        </label>)}
      </div>
      <label className="sound-field">
        <span>Credit or license note</span>
        <textarea value={values.credit} maxLength={500} rows={2} placeholder="Optional attribution or license reference"
          onChange={(event) => onChange({ ...values, credit: event.target.value })} />
        {errors.credit && <small className="field-error" role="alert">{errors.credit[0].message}</small>}
      </label>
    </>
  );
}

export default function MusicLibrary() {
  const [library, setLibrary] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [method, setMethod] = useState("file");
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [favoriting, setFavoriting] = useState([]);
  const [favoriteError, setFavoriteError] = useState("");
  const refreshTracks = useCallback(() => setAttempt((value) => value + 1), []);
  const [pending, setPending] = useState(false);
  const [file, setFile] = useState(null);
  const [draft, setDraft] = useState(blank);
  const [fields, setFields] = useState({});
  const [progress, setProgress] = useState(null);
  const [previewId, setPreviewId] = useState("");
  const [action, setAction] = useState(null);
  const [actionDraft, setActionDraft] = useState(blank);
  const [actionError, setActionError] = useState("");
  const [actionFields, setActionFields] = useState({});
  const [actionPending, setActionPending] = useState(false);
  const [coverPending, setCoverPending] = useState(false);
  const [notice, setNotice] = useState("");
  const fileInput = useRef(null);
  const dialog = useRef(null);
  const preview = library?.tracks.find((track) => track.id === previewId);
  const favoriteCount = library?.tracks.filter((track) => track.is_favorite).length || 0;
  const tracks = library?.tracks.filter((track) => (!favoritesOnly || track.is_favorite) &&
    [track.title, track.artist, track.credit].some((value) => value.toLowerCase().includes(query.trim().toLowerCase()))) || [];

  useEffect(() => {
    const abort = new AbortController();
    api("music/", { signal: abort.signal }).then(setLibrary).catch((failure) => {
      if (!abort.signal.aborted) setError(failure.message);
    });
    return () => abort.abort();
  }, [attempt]);

  useEffect(() => {
    const element = dialog.current;
    if (action && element && !element.open) element.showModal();
  }, [action]);

  function chooseFile(next) {
    setError("");
    setFields({});
    if (next && library && next.size > library.upload.max_bytes) {
      setError("Choose an audio file up to 100 MB.");
      fileInput.current.value = "";
      setFile(null);
    } else {
      setFile(next);
    }
  }

  async function upload(event) {
    event.preventDefault();
    if (!file || pending) return;
    setError("");
    setNotice("");
    setFields({});
    setPending(true);
    setProgress(0);
    try {
      const track = await uploadMedia("music/upload/", "audio", file, draft, setProgress);
      setLibrary((current) => ({ ...current, tracks: [track, ...current.tracks] }));
      setQuery("");
      setNotice(track.title + " added to the library.");
      setFile(null);
      fileInput.current.value = "";
      setDraft(blank);
    } catch (failure) {
      if (Object.keys(failure.fields || {}).length) setFields(failure.fields);
      else setError(failure.message);
    } finally {
      setPending(false);
      setProgress(null);
    }
  }

  function updateTrack(update) {
    setLibrary((current) => ({ ...current, tracks: current.tracks.map((item) =>
      item.id === update.id ? { ...item, ...update } : item) }));
  }

  async function changeFavorite(track) {
    setFavoriteError("");
    setFavoriting((current) => [...current, track.id]);
    try {
      updateTrack(await submit("music/" + track.id + "/favorite/", { favorite: !track.is_favorite }));
    } catch (failure) {
      setFavoriteError(failure.message);
    } finally {
      setFavoriting((current) => current.filter((id) => id !== track.id));
    }
  }

  function openAction(track, type) {
    setActionError("");
    setActionFields({});
    setActionDraft({ title: track.title, artist: track.artist, credit: track.credit });
    setAction({ track, type });
  }

  function closeAction() {
    dialog.current?.close();
    setAction(null);
  }

  async function saveAction(event) {
    event.preventDefault();
    if (!action || actionPending || coverPending) return;
    setActionPending(true);
    setActionError("");
    setActionFields({});
    const { track, type } = action;
    try {
      if (type === "delete") {
        await submit("music/" + track.id + "/delete/", {});
        if (previewId === track.id) setPreviewId("");
        setLibrary((current) => ({ ...current, tracks: current.tracks.filter((item) => item.id !== track.id) }));
        setNotice(track.title + " removed.");
      } else {
        const updated = await submit("music/" + track.id + "/edit/", actionDraft);
        setLibrary((current) => ({ ...current, tracks: current.tracks.map((item) => item.id === track.id ? updated : item) }));
        setNotice("Track details saved.");
      }
      closeAction();
    } catch (failure) {
      if (Object.keys(failure.fields || {}).length) setActionFields(failure.fields);
      else setActionError(failure.message);
    } finally {
      setActionPending(false);
    }
  }

  return (
    <section className="music-library" aria-labelledby="music-title">
      <header className="page-heading">
        <div><h1 id="music-title">Music library</h1><p>Manage tracks for Short Clips and Highlights.</p></div>
        <Link href="/" className="secondary-button"><Plus size={17} aria-hidden="true" /> New render</Link>
      </header>
      {notice && <p className="library-notice" role="status">{notice}</p>}
      <div className="music-library-layout">
        <div className="panel music-tracks">
          <div className="music-tracks-header">
            <h2>Tracks <small>{library ? library.tracks.length : ""}</small></h2>
            <div className="input-wrap">
              <Search size={16} aria-hidden="true" />
              <input type="search" aria-label="Search music library" placeholder="Search tracks" value={query}
                onChange={(event) => setQuery(event.target.value)} />
            </div>
          </div>
          {library && <div className="music-track-filters" role="group" aria-label="Filter tracks">
            <button type="button" className="secondary-button" aria-pressed={!favoritesOnly}
              onClick={() => setFavoritesOnly(false)}>All tracks</button>
            <button type="button" className="secondary-button" aria-pressed={favoritesOnly}
              onClick={() => setFavoritesOnly(true)}><Star size={14} aria-hidden="true" /> Favorites {favoriteCount}</button>
          </div>}
          {favoriteError && <p className="field-error" role="alert">{favoriteError}</p>}
          {preview && <div className="music-player">
            <span className="music-glyph"><TrackCover track={preview} fallback={AudioLines} /></span>
            <div><strong>{preview.title}</strong>{preview.artist && <small>{preview.artist}</small>}</div>
            <button className="icon-button" type="button" aria-label="Close track preview" onClick={() => setPreviewId("")}><X size={17} /></button>
            <audio key={preview.id} src={preview.audio_url} controls autoPlay preload="metadata" aria-label={"Preview " + preview.title} />
          </div>}
          {!library ? <div className="music-empty">
            <p role={error ? "alert" : "status"}>{error || "Loading music library…"}</p>
            {error && <button type="button" className="secondary-button" onClick={() => {
              setError(""); setAttempt((count) => count + 1);
            }}>Try again</button>}
          </div> : tracks.length ? <ul className="music-track-list">{tracks.map((track) => (
            <li key={track.id} data-current={previewId === track.id}>
              <button type="button" className="music-glyph music-play" aria-pressed={previewId === track.id}
                aria-label={(previewId === track.id ? "Close preview of " : "Play ") + track.title}
                onClick={() => setPreviewId(previewId === track.id ? "" : track.id)}>
                <TrackCover track={track} fallback={previewId === track.id ? AudioLines : Play} size={44} />
                {track.thumbnail_url && <span className="music-cover-play-icon" aria-hidden="true">
                  {previewId === track.id ? <AudioLines size={11} /> : <Play size={11} />}
                </span>}
              </button>
              <div className="music-track-name"><strong>{track.title}</strong>
                {(track.artist || track.source_url) && <small>{track.artist}
                  {track.source_url && <>{track.artist && " · "}<a href={track.source_url} target="_blank" rel="noreferrer"
                    aria-label={"Open YouTube source for " + track.title}>YouTube</a></>}
                </small>}{track.credit && <small>{track.credit}</small>}</div>
              <span className="music-duration">{formatSourceTimestamp(Math.round(track.duration * 1000)).split(".")[0]}</span>
              <div className="music-row-actions">
                <button className="icon-button favorite-track" type="button" aria-pressed={Boolean(track.is_favorite)}
                  disabled={favoriting.includes(track.id)} aria-label={"Favorite " + track.title}
                  title={track.is_favorite ? "Remove from favorites" : "Add to favorites"} onClick={() => changeFavorite(track)}>
                  <Star size={16} aria-hidden="true" />
                </button>
                <a className="icon-button" href={track.audio_url + "?download=1"} download
                  aria-label={"Save " + track.title + " as M4A"} title="Save audio"><Download size={16} aria-hidden="true" /></a>
                <button className="icon-button" type="button" aria-label={"Edit " + track.title} onClick={() => openAction(track, "edit")}><Pencil size={16} /></button>
                <button className="icon-button" type="button" aria-label={"Delete " + track.title} onClick={() => openAction(track, "delete")}><Trash2 size={16} /></button>
              </div>
            </li>
          ))}</ul> : <div className="music-empty"><Music2 size={27} aria-hidden="true" />
            <h3>{query.trim() ? favoritesOnly ? "No matching favorites" : "No matching tracks" :
              favoritesOnly ? "No favorites yet" : "No tracks yet"}</h3>
            {query.trim() ? <button type="button" className="secondary-button" onClick={() => setQuery("")}>Clear search</button> :
              favoritesOnly && <button type="button" className="secondary-button" onClick={() => setFavoritesOnly(false)}>Show all tracks</button>}
          </div>}
        </div>

        <section className="panel music-upload" aria-labelledby="music-add-tracks">
          <h2 id="music-add-tracks">Add tracks</h2>
          <div className="music-intake-tabs" role="group" aria-label="Track source">
            <button type="button" className="secondary-button" aria-pressed={method === "file"} disabled={pending}
              onClick={() => setMethod("file")}><Upload size={16} aria-hidden="true" /> From device</button>
            <button type="button" className="secondary-button" aria-pressed={method === "youtube"} disabled={pending}
              onClick={() => setMethod("youtube")}><Youtube size={17} aria-hidden="true" /> YouTube</button>
          </div>
          <form className="music-local-form" hidden={method !== "file"} onSubmit={upload}>
          <fieldset disabled={pending || !library} className="music-upload-fields">
            <legend className="sr-only">Upload details</legend>
            <label className="music-drop" onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => { event.preventDefault(); if (!pending && library) chooseFile(event.dataTransfer.files[0] || null); }}>
              <FileAudio size={24} aria-hidden="true" />
              <span><strong>{file ? file.name : "Choose an audio file"}</strong>
                <small>{file ? (file.size / 1024 ** 2).toFixed(1) + " MB" : "MP3, WAV, FLAC, M4A, AAC, Ogg, Opus, AIFF · up to 100 MB"}</small></span>
              <input ref={fileInput} type="file" accept={library?.upload.extensions.join(",")}
                aria-label="Choose an audio file" onChange={(event) => chooseFile(event.target.files[0] || null)} />
            </label>
            {fields.audio && <p className="field-error" role="alert">{fields.audio[0].message}</p>}
            <TrackFields values={draft} onChange={setDraft} errors={fields} />
          </fieldset>
          {library && error && <p className="field-error" role="alert">{error}</p>}
          {progress != null && <div className="music-upload-progress" role="status">
            <progress max={100} value={progress} aria-label="Track upload progress" />
            <small>{progress < 100 ? "Uploading audio " + progress + "%" : "Preparing track for playback…"}</small>
          </div>}
          <button type="submit" className="primary-button" disabled={!file || pending}><Upload size={16} aria-hidden="true" /> Add to library</button>
          </form>
          <YouTubeImports showForm={method === "youtube"} onAdded={refreshTracks} />
        </section>
      </div>
      {action && <dialog className="library-dialog music-dialog" ref={dialog} aria-labelledby="music-action-title"
        onCancel={(event) => { event.preventDefault(); if (!actionPending && !coverPending) closeAction(); }}>
        <h2 id="music-action-title">{action.type === "delete" ? "Remove track?" : "Edit track details"}</h2>
        <form onSubmit={saveAction}>
          {action.type === "delete" ? <p>Remove <strong>{action.track.title}</strong> from the music library? Existing renders keep their soundtrack.</p> :
            <>
              <CoverEditor track={library.tracks.find((track) => track.id === action.track.id) || action.track}
                maxBytes={library.cover.max_bytes} onSaved={updateTrack} onBusy={setCoverPending} />
              <TrackFields values={actionDraft} onChange={setActionDraft} errors={actionFields} />
            </>}
          {actionError && <p className="field-error" role="alert">{actionError}</p>}
          <div className="library-dialog-actions">
            <button className="secondary-button" type="button" disabled={actionPending || coverPending} onClick={closeAction}>Cancel</button>
            <button className={action.type === "delete" ? "danger-button" : "primary-button"} type="submit" disabled={actionPending || coverPending}>
              {action.type === "delete" ? "Remove track" : "Save details"}
            </button>
          </div>
        </form>
      </dialog>}
    </section>
  );
}
