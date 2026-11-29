"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, Download, FileArchive, ListMusic, RotateCcw, Square, Trash2, Youtube } from "lucide-react";
import { api, submit } from "../api";

const base = "music/imports/";
const labels = { queued: "Queued", running: "Importing", cancelling: "Stopping", cancelled: "Stopped",
  complete: "Ready", partial: "Partially ready", failed: "Failed" };
const active = ["queued", "running", "cancelling"];

function TrackResults({ job }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const { items_url, ready, failed, total } = job.playlist;

  useEffect(() => {
    const controller = new AbortController();
    api(items_url, { signal: controller.signal }).then((result) => {
      setData(result.items);
      setError("");
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [items_url, ready, failed, total, job.status, job.activity]);

  if (error) return <p className="field-error" role="alert">{error}</p>;
  if (!data) return <p className="muted" role="status">Loading tracks…</p>;
  return <ol className="music-import-items">
    {data.map((item) => <li key={item.id}>
      <span className="music-import-position">{item.position}</span>
      <div><strong>{item.title}</strong><small>{item.activity}</small></div>
      <span className="download-status" data-status={item.status}>{labels[item.status]}</span>
    </li>)}
  </ol>;
}

function ImportRow({ job, pending, onAction }) {
  const [expanded, setExpanded] = useState(false);
  const { playlist, status } = job;
  const running = status === "running" || status === "cancelling";
  const done = playlist ? playlist.ready + playlist.failed : 0;
  return <li className="music-import-row">
    <div className="music-import-summary">
      <span className="music-glyph"><Youtube size={18} aria-hidden="true" /></span>
      <div><strong>{job.title || (job.is_playlist ? "YouTube playlist" : "YouTube audio")}</strong>
        <p>{job.activity}</p></div>
      <span className="download-status" data-status={status}>{labels[status]}</span>
    </div>
    {running && <progress className="music-import-progress"
      max={playlist?.total || job.bytes_expected || 100}
      value={playlist?.total ? done : job.bytes_expected ? Math.min(job.bytes_received, job.bytes_expected * 0.99) : undefined}
      aria-label={playlist ? "Playlist tracks processed" : "Audio import progress"} />}
    {playlist?.limited && <p className="selection-hint">More entries available. Start another import at item {playlist.start + playlist.total}.</p>}
    <div className="music-import-row-actions">
      {playlist?.total > 0 && <button type="button" className="secondary-button" aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}><ListMusic size={15} aria-hidden="true" />{expanded ? "Hide tracks" : "View tracks"}</button>}
      {playlist?.zip_url && <a href={playlist.zip_url} download className="secondary-button">
        <FileArchive size={15} aria-hidden="true" />Save ZIP</a>}
      {["queued", "running"].includes(status) && <button type="button" className="secondary-button" disabled={pending}
        onClick={() => onAction(job, "stop")}><Square size={13} aria-hidden="true" />Stop</button>}
      {["failed", "partial", "cancelled"].includes(status) && <button type="button" className="secondary-button" disabled={pending}
        onClick={() => onAction(job, "retry")}><RotateCcw size={14} aria-hidden="true" />{playlist ? "Retry unfinished" : "Retry"}</button>}
      {!active.includes(status) && <button type="button" className="icon-button" disabled={pending}
        aria-label={"Clear import history for " + (job.title || "YouTube audio")} title="Clear import history"
        onClick={() => onAction(job, "delete")}><Trash2 size={15} aria-hidden="true" /></button>}
    </div>
    {playlist?.total > 0 && expanded && <TrackResults job={job} />}
  </li>;
}

export default function YouTubeImports({ showForm, onAdded }) {
  const id = useId();
  const [url, setUrl] = useState("");
  const [linked, setLinked] = useState(false);
  const [start, setStart] = useState("1");
  const [end, setEnd] = useState("");
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [queued, setQueued] = useState(false);
  const [pending, setPending] = useState("");
  const completed = useRef(new Map());
  let directPlaylist = false;
  let embeddedPlaylist = false;
  try {
    const link = new URL(url.trim());
    directPlaylist = link.pathname.replace(/\/$/, "") === "/playlist";
    embeddedPlaylist = !directPlaylist && link.searchParams.has("list");
  } catch {}

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function read() {
      let delay = 6500;
      try {
        const result = await api(base + "?page=" + page, { signal: controller.signal });
        if (controller.signal.aborted) return;
        let added = false;
        for (const job of result.downloads) {
          const ready = job.playlist?.ready ?? Number(job.status === "complete");
          if (ready > (completed.current.get(job.id) || 0)) {
            completed.current.set(job.id, ready);
            added = true;
          }
        }
        if (added) onAdded();
        setData(result);
        setLoadError("");
        if (result.page !== page) setPage(result.page);
        if (result.active) delay = 1400;
      } catch (failure) {
        if (!controller.signal.aborted) setLoadError(failure.message);
      }
      if (!controller.signal.aborted) timer = setTimeout(read, delay);
    }
    read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [page, refresh, onAdded]);

  async function queue(event) {
    event.preventDefault();
    if (!url.trim() || queued) return;
    setQueued(true);
    setError("");
    try {
      const playlist = directPlaylist || (embeddedPlaylist && linked);
      await submit(base, {
        urls: [url.trim()], linked_playlist: embeddedPlaylist && linked,
        ...(playlist && { playlist_start: Number(start || 1), playlist_end: end ? Number(end) : null }),
      });
      setUrl("");
      setLinked(false);
      setStart("1");
      setEnd("");
      setPage(1);
      setRefresh((value) => value + 1);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setQueued(false);
    }
  }

  async function change(job, action) {
    setError("");
    setPending(job.id);
    try {
      await submit(base + job.id + "/" + action + "/", {});
      setRefresh((value) => value + 1);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending("");
    }
  }

  return <>
    {showForm && <form className="music-youtube-form" onSubmit={queue}>
      <div className="sound-field">
        <label htmlFor={id + "-source"}>YouTube video or playlist link</label>
        <input id={id + "-source"} type="url" maxLength={600} required placeholder="https://www.youtube.com/…"
          value={url} onChange={(event) => { setUrl(event.target.value); setError(""); }} />
      </div>
      {embeddedPlaylist && <label className="music-linked-playlist">
        <input type="checkbox" checked={linked} onChange={(event) => setLinked(event.target.checked)} /> Import the linked playlist
      </label>}
      {(directPlaylist || (embeddedPlaylist && linked)) && <details className="advanced music-playlist-options">
        <summary>Playlist range <ChevronDown size={15} aria-hidden="true" /></summary>
        <div className="options">
          <div className="sound-field"><label htmlFor={id + "-start"}>First item</label>
            <input id={id + "-start"} type="number" min={1} max={1000000} value={start}
              onChange={(event) => setStart(event.target.value)} /></div>
          <div className="sound-field"><label htmlFor={id + "-end"}>Last item</label>
            <input id={id + "-end"} type="number" min={Number(start) || 1} max={(Number(start) || 1) + 99}
              value={end} placeholder="Optional" onChange={(event) => setEnd(event.target.value)} /></div>
        </div>
        <small className="selection-hint">Up to 100 tracks per import. Leave the end blank for the next 100.</small>
      </details>}
      <button type="submit" className="primary-button" disabled={!url.trim() || queued}>
        <Download size={16} aria-hidden="true" /> {queued ? "Queuing…" : "Import audio"}
      </button>
    </form>}
    {error && <p className="field-error" role="alert">{error}</p>}
    {(data?.downloads.length || showForm) ? <section className="music-import-history" aria-labelledby={id + "-imports"}>
      <h3 id={id + "-imports"}>YouTube imports {data?.active > 0 && <small>{data.active} active</small>}</h3>
      {loadError ? <div className="sound-error"><p className="field-error" role="alert">{loadError}</p>
        <button type="button" className="secondary-button" onClick={() => setRefresh((value) => value + 1)}>Retry</button></div> :
        !data ? <p className="muted" role="status">Loading import history…</p> : data.downloads.length ? <ul className="music-import-list">
          {data.downloads.map((job) => <ImportRow key={job.id} job={job} pending={pending === job.id} onAction={change} />)}
        </ul> : <p className="muted">No imports yet.</p>}
      {data?.pages > 1 && <nav className="music-import-pages" aria-label="Import history pages">
        <button className="secondary-button" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
          <ChevronLeft size={15} aria-hidden="true" /> Previous</button>
        <span>{data.page} / {data.pages}</span>
        <button className="secondary-button" type="button" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
          Next <ChevronRight size={15} aria-hidden="true" /></button>
      </nav>}
    </section> : null}
  </>;
}
