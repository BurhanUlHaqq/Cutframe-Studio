"use client";

import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { api } from "./api";

export const draftSettingsUrl = "/settings#metadata-drafts-title";

export const draftFields = [
  ["title", "Title"], ["description", "Description"], ["tags", "Video tags"],
  ["pinned_comment", "Pinned comment"], ["category_id", "YouTube category"], ["game_title", "Game title"],
];

export function useMetadataDrafts(enabled = true) {
  const [drafts, setDrafts] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    let current;
    function refresh() {
      current?.abort();
      const controller = new AbortController();
      current = controller;
      setError("");
      api("metadata-drafts/", { signal: controller.signal }).then((result) => {
        if (!controller.signal.aborted) setDrafts(result.drafts);
      }).catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message);
      });
    }
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      current?.abort();
    };
  }, [enabled, attempt]);

  return { drafts, error, reload: () => setAttempt((value) => value + 1) };
}

export function DraftPicker({ field, drafts, onChoose, disabled }) {
  const options = drafts?.filter((draft) => draft.field === field);
  if (!options?.length) return null;
  const label = draftFields.find(([key]) => key === field)[1];
  return (
    <div className="select-wrap metadata-draft-picker">
      <select aria-label={"Saved drafts for " + label.toLowerCase()} value="" disabled={disabled}
        onChange={(event) => {
          const chosen = options.find((draft) => draft.id === event.target.value);
          if (chosen) onChoose(chosen.value);
        }}>
        <option value="">Use a saved draft…</option>
        {options.map((draft) => <option key={draft.id} value={draft.id}>{draft.name}</option>)}
      </select>
      <ChevronDown size={14} aria-hidden="true" />
    </div>
  );
}
