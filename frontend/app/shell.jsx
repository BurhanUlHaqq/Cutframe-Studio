"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { ChevronDown, ChevronRight, Clapperboard, Download, LibraryBig, Music2, Plus, Scissors, Send, Settings } from "lucide-react";
import { settingsSections, useSettingsSection } from "./settings/sections";

export default function Shell({ children }) {
  const pathname = usePathname();
  const onStudio = pathname === "/";
  const onSettings = pathname === "/settings";
  const onRender = pathname.startsWith("/jobs/");
  const alternate = onRender && pathname.endsWith("/alternate");
  const onLibrary = pathname === "/library";
  const onDownloads = pathname === "/downloads";
  const onPublish = pathname === "/publish";
  const section = useSettingsSection();
  const [settingsOpen, setSettingsOpen] = useState(null);
  const showSettings = settingsOpen ?? onSettings;
  const SettingsLink = onSettings ? "a" : Link;
  return (
    <div className="shell" data-settings-open={showSettings}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="sidebar">
        <Link href="/" className="brand" aria-label="Cutframe Studio home">
          <span className="brand-mark"><Scissors size={21} strokeWidth={2.3} aria-hidden="true" /></span>
          <span>Cutframe<span className="brand-dot">.</span></span>
        </Link>
        <nav className="navigation" aria-label="Workspace">
          <Link href="/" className={onStudio ? "nav-item current" : "nav-item"} aria-current={onStudio ? "page" : undefined}>
            <Plus size={19} aria-hidden="true" /><span>New render</span>
          </Link>
          <Link href="/library" className={onLibrary || onRender ? "nav-item current" : "nav-item"}
            aria-current={onLibrary ? "page" : undefined}>
            <LibraryBig size={18} aria-hidden="true" /><span>Library</span>
          </Link>
          <Link href="/music" className={pathname === "/music" ? "nav-item current" : "nav-item"}
            aria-current={pathname === "/music" ? "page" : undefined}>
            <Music2 size={18} aria-hidden="true" /><span>Music</span>
          </Link>
          <Link href="/downloads" className={onDownloads ? "nav-item current" : "nav-item"}
            aria-current={onDownloads ? "page" : undefined}>
            <Download size={18} aria-hidden="true" /><span>Downloader</span>
          </Link>
          <Link href="/publish" className={onPublish ? "nav-item current" : "nav-item"}
            aria-current={onPublish ? "page" : undefined}>
            <Send size={18} aria-hidden="true" /><span>Publish</span>
          </Link>
          <div className={onSettings ? "nav-settings current" : "nav-settings"}>
            <SettingsLink href={onSettings ? `#${settingsSections.render.id}` : "/settings"}
              className="nav-item" aria-current={onSettings ? "page" : undefined} onClick={() => setSettingsOpen(true)}>
              <Settings size={18} aria-hidden="true" /><span>Settings</span>
            </SettingsLink>
            <button type="button" className="nav-disclosure" aria-expanded={showSettings} aria-controls="settings-submenu"
              aria-label={showSettings ? "Collapse settings menu" : "Expand settings menu"}
              onClick={() => setSettingsOpen(!showSettings)}>
              <ChevronDown size={16} aria-hidden="true" />
            </button>
          </div>
          <ul className="nav-submenu" id="settings-submenu" hidden={!showSettings}>
            {Object.values(settingsSections).map(({ id, label, Icon }) => (
              <li key={id}>
                <SettingsLink href={onSettings ? `#${id}` : `/settings#${id}`}
                  aria-current={onSettings && section.id === id ? "location" : undefined}>
                  <Icon size={15} aria-hidden="true" /><span>{label}</span>
                </SettingsLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="sidebar-footer"><Clapperboard size={17} aria-hidden="true" /> Local workspace</div>
      </aside>
      <div className="workspace">
        <main id="main-content" className="content" tabIndex={-1}>
          {onRender && <nav className="workspace-breadcrumb" aria-label="Breadcrumb">
            <Link href="/library"><LibraryBig size={16} aria-hidden="true" /> Library</Link>
            <ChevronRight size={15} aria-hidden="true" />
            {alternate ? <>
              <Link href={pathname.slice(0, -"/alternate".length)}>Render details</Link>
              <ChevronRight size={15} aria-hidden="true" /><span aria-current="page">Reuse source</span>
            </> : <span aria-current="page">Render details</span>}
          </nav>}
          {children}
        </main>
      </div>
    </div>
  );
}
