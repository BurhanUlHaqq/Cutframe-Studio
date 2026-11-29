"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { AudioLines, Headphones, Music2, Volume2, VolumeX } from "lucide-react";
import { api } from "./api";
import { formatSourceTimestamp } from "./source-range-options";
import TrackCover from "./music/track-cover";

export const musicDefaults = {
  music_mode: "original", music_track: "", music_volume: 24, source_volume: 100, music_duck: "gentle",
  music_repeat: "loop", music_offset: 0, music_delay: 0, music_fade_in: 0.5, music_fade_out: 1, music_duration: "",
  music_normalize: false, music_credit: false,
};

export const audioModes = [
  ["original", "Original", Volume2], ["mix", "Mix with original", AudioLines],
  ["replace", "Music only", Music2], ["mute", "Silence", VolumeX],
];

const presets = [
  ["Voice focus", { music_volume: 22, source_volume: 100, music_duck: "strong" }],
  ["Gameplay bed", { music_volume: 38, source_volume: 100, music_duck: "off" }],
  ["Balanced mix", { music_volume: 50, source_volume: 85, music_duck: "gentle" }],
];

function trackOption(item) {
  return <option key={item.id} value={item.id}>
    {item.title}{item.artist ? " · " + item.artist : ""} · {formatSourceTimestamp(Math.round(item.duration * 1000))}
  </option>;
}

function FieldError({ errors, field }) {
  return errors[field] && <p className="field-error" role="alert">{errors[field][0].message}</p>;
}

export default function MusicOptions({ value, onChange, errors }) {
  const id = useId();
  const [tracks, setTracks] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const { music_mode: mode, music_track: trackId } = value;
  const usesMusic = mode === "mix" || mode === "replace";
  const track = tracks?.find((item) => item.id === trackId);
  const favorites = tracks?.filter((item) => item.is_favorite) || [];

  useEffect(() => {
    if (!usesMusic) return;
    const controller = new AbortController();
    api("music/", { signal: controller.signal })
      .then((data) => { setTracks(data.tracks); setError(""); })
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message);
      });
    return () => controller.abort();
  }, [usesMusic, attempt]);

  function changeMode(next) {
    if (next === mode) return;
    onChange({ music_mode: next, ...(next === "replace" ? { music_volume: 100 } :
      next === "mix" && mode === "replace" ? { music_volume: musicDefaults.music_volume } : {}) });
  }

  return (
    <fieldset className="control-group music-options">
      <legend>Soundtrack</legend>
      <div className="sound-mode-grid" role="group" aria-label="Output audio">
        {audioModes.map(([key, label, Icon]) => (
          <button key={key} type="button" className="secondary-button sound-mode" aria-pressed={mode === key}
            onClick={() => changeMode(key)}>
            <Icon size={17} aria-hidden="true" /><span>{label}</span>
          </button>
        ))}
      </div>
      <FieldError errors={errors} field="music_mode" />
      {mode === "mute" && <small className="selection-hint">Exports are silent. Captions still follow the source audio.</small>}
      {usesMusic && <>
        <div className="sound-track-picker">
          <div className="sound-field">
            <label htmlFor={id + "-track"}>Music track</label>
            <select id={id + "-track"} value={trackId} disabled={!tracks?.length}
              aria-invalid={Boolean(errors.music_track)} onChange={(event) => onChange({ music_track: event.target.value, music_offset: 0 })}>
              <option value="">{tracks?.length ? "Choose a track" : error ? "Tracks unavailable" : tracks ? "No tracks in the library" : "Loading tracks…"}</option>
              {trackId && !track && <option value={trackId} disabled>Selected track is unavailable</option>}
              {favorites.length > 0 && <optgroup label="Favorites">{favorites.map(trackOption)}</optgroup>}
              {tracks?.filter((item) => !item.is_favorite).map(trackOption)}
            </select>
            <FieldError errors={errors} field="music_track" />
          </div>
          <Link href="/music" className="secondary-button"><Music2 size={16} aria-hidden="true" /> Music library</Link>
        </div>
        {error && <div className="sound-error">
          <p className="field-error" role="alert">{error}</p>
          <button className="secondary-button" type="button" onClick={() => { setError(""); setAttempt((count) => count + 1); }}>Retry</button>
        </div>}
        {track && <div className="sound-audition">
          <span className="music-glyph"><TrackCover track={track} fallback={Headphones} /></span>
          <audio key={track.id} src={track.audio_url} controls preload="none" aria-label={"Preview " + track.title} />
        </div>}
        {mode === "mix" && <div className="sound-presets">
          <span>Quick mixes</span>
          {presets.map(([label, mix]) => <button key={label} type="button" className="secondary-button"
            aria-pressed={Object.entries(mix).every(([key, setting]) => Number.isInteger(setting) ? Number(value[key]) === setting : value[key] === setting)}
            onClick={() => onChange(mix)}>{label}</button>)}
        </div>}
        <div className="options sound-grid">
          {(mode === "mix" ? [["source_volume", "Original level"], ["music_volume", "Music level"]] :
            [["music_volume", "Music level"]]).map(([key, label]) => <div className="sound-field" key={key}>
            <div className="sound-range-label">
              <label htmlFor={id + key}>{label}</label><output htmlFor={id + key}>{value[key]}%</output>
            </div>
            <input type="range" id={id + key} min={0} max={150} value={value[key]}
              aria-invalid={Boolean(errors[key])} onChange={(event) => onChange({ [key]: Number(event.target.value) })} />
            <FieldError errors={errors} field={key} />
          </div>)}
          {mode === "mix" && <div className="sound-field">
            <label htmlFor={id + "-duck"}>Lower music under original audio</label>
            <select id={id + "-duck"} value={value.music_duck} aria-invalid={Boolean(errors.music_duck)}
              onChange={(event) => onChange({ music_duck: event.target.value })}>
              <option value="off">Off</option><option value="gentle">Gentle ducking</option><option value="strong">Strong ducking</option>
            </select>
            <FieldError errors={errors} field="music_duck" />
          </div>}
          <div className="sound-field">
            <label htmlFor={id + "-repeat"}>When the track ends</label>
            <select id={id + "-repeat"} value={value.music_repeat} aria-invalid={Boolean(errors.music_repeat)}
              onChange={(event) => onChange({ music_repeat: event.target.value })}>
              <option value="loop">Loop to fill the video</option><option value="once">Play once</option>
            </select>
            <FieldError errors={errors} field="music_repeat" />
          </div>
        </div>
        <div className="options sound-timing">
          {[["music_offset", "Start within track", track ? Math.max(0, Math.floor(track.duration * 1000 - 1) / 1000) : 3600],
            ["music_delay", "Delay in video", 1800], ["music_duration", "Play for", 1800],
            ["music_fade_in", "Fade in", 30], ["music_fade_out", "Fade out", 30]]
            .map(([key, label, max]) => <div className="sound-field" key={key}>
              <label htmlFor={id + key}>{label} <small>(s)</small></label>
              <input id={id + key} type="number" min={key === "music_duration" ? 0.05 : 0} max={max} step="0.001" value={value[key]}
                placeholder={key === "music_duration" ? "Until the end" : undefined}
                aria-invalid={Boolean(errors[key])} onChange={(event) => onChange({ [key]: event.target.value })} />
              <FieldError errors={errors} field={key} />
            </div>)}
        </div>
        <div className="sound-checks">
          <label><input type="checkbox" checked={value.music_normalize}
            onChange={(event) => onChange({ music_normalize: event.target.checked })} /> Normalize soundtrack loudness</label>
          <label><input type="checkbox" checked={value.music_credit}
            onChange={(event) => onChange({ music_credit: event.target.checked })} /> Add music credit to the exported text</label>
        </div>
        <small className="selection-hint">These settings apply to each exported video. Captions still follow the source audio.</small>
      </>}
    </fieldset>
  );
}
