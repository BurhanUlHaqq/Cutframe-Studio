"use client";

import { useId } from "react";
import { ChevronDown } from "lucide-react";
import { DraftPicker } from "./metadata-drafts";

export const youtubeCategories = [["22", "People & Blogs"], ["20", "Gaming"]];

export const gameTitles = [
  "Among Us", "Apex Legends", "Arc Raiders", "Battlefield 6", "Brawl Stars", "Call of Duty: Black Ops 6",
  "Call of Duty: Mobile", "Call of Duty: Warzone", "Clash of Clans", "Clash Royale",
  "Counter-Strike 2", "Counter-Strike: Global Offensive", "Cyberpunk 2077", "Dead by Daylight",
  "Dota 2", "EA Sports FC 26", "Elden Ring", "Escape from Tarkov", "Fall Guys", "Fortnite",
  "Forza Horizon 5", "Free Fire", "Genshin Impact", "Grand Theft Auto Online", "Grand Theft Auto V",
  "Hogwarts Legacy", "League of Legends", "Marvel Rivals", "Microsoft Flight Simulator 2024", "Minecraft",
  "Mobile Legends: Bang Bang", "NBA 2K26", "Overwatch 2", "Palworld", "PUBG Mobile",
  "PUBG: Battlegrounds", "Rainbow Six Siege", "Red Dead Redemption 2", "Roblox", "Rocket League",
  "Rust", "Sea of Thieves", "The Finals", "The Legend of Zelda: Tears of the Kingdom", "Valorant",
  "War Thunder", "World of Warcraft",
];

const empty = { category_id: "22", game_title: "", tags: "", pinned_comment: "" };

export function youtubeDraft(clip) {
  if (!clip?.youtube) return undefined;
  return { ...empty, ...clip.youtube };
}

export function videoTagsText(tags) {
  return Array.isArray(tags) ? tags.join("\n") : tags;
}

export default function YouTubeDetails({ value, onChange, disabled = false, bulk = false, drafts }) {
  const id = useId();
  const draft = value || (bulk ? { ...empty, category_id: "" } : empty);
  const gaming = draft.category_id === "20";

  function change(fields) {
    onChange({ ...draft, ...fields });
  }

  return (
    <details className="advanced youtube-details">
      <summary>YouTube details <ChevronDown size={16} aria-hidden="true" /></summary>
      <fieldset className="control-group youtube-fields" disabled={disabled}>
        <legend className="sr-only">YouTube video details</legend>
        <div>
          <label htmlFor={id + "-category"}>Category</label>
          <DraftPicker field="category_id" drafts={drafts} onChoose={(category_id) => change({ category_id })} />
          <select id={id + "-category"} value={draft.category_id} onChange={(event) =>
            change({ category_id: event.target.value })}>
            {bulk && <option value="">Keep current category</option>}
            {youtubeCategories.map(([category, label]) => <option key={category} value={category}>{label}</option>)}
          </select>
        </div>
        {gaming && <div>
          <label htmlFor={id + "-game"}>Game title</label>
          <DraftPicker field="game_title" drafts={drafts} onChoose={(game_title) => change({ game_title })} />
          <input id={id + "-game"} list={id + "-games"} maxLength={100} value={draft.game_title}
            placeholder="Search games or enter a title" aria-describedby={id + "-game-help"}
            onChange={(event) => change({ game_title: event.target.value })} />
          <datalist id={id + "-games"}>{gameTitles.map((game) => <option key={game} value={game} />)}</datalist>
          <small id={id + "-game-help"}>Adds the game as a video tag. Set YouTube’s Game title field in YouTube Studio after upload.</small>
        </div>}
        <div>
          <label htmlFor={id + "-tags"}>{bulk ? "Video tags to add" : "Video tags"}</label>
          <DraftPicker field="tags" drafts={drafts} onChoose={(tags) => change({ tags })} />
          <textarea id={id + "-tags"} rows={2} value={videoTagsText(draft.tags)} maxLength={2000} aria-describedby={id + "-tags-help"}
            onChange={(event) => change({ tags: event.target.value })} />
          <small id={id + "-tags-help"}>Separate tags with commas or new lines. YouTube counts the game title toward its 500-character limit.</small>
        </div>
        <div>
          <label htmlFor={id + "-comment"}>Pinned comment draft</label>
          <DraftPicker field="pinned_comment" drafts={drafts} onChoose={(pinned_comment) => change({ pinned_comment })} />
          <textarea id={id + "-comment"} rows={3} value={draft.pinned_comment} maxLength={2000}
            aria-describedby={id + "-comment-help"} onChange={(event) => change({ pinned_comment: event.target.value })} />
          <small id={id + "-comment-help"}>{bulk ? "Enter a draft to replace it on every selected clip." :
            "After upload, copy the draft from Queue, then post and pin it on YouTube."}</small>
        </div>
      </fieldset>
    </details>
  );
}
