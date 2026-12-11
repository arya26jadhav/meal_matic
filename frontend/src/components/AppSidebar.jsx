import React from "react";
import SidebarNav from "./SidebarNav";
import "../styles/appSidebar.css";

/**
 * The one sidebar used by EVERY page of the School portal and the
 * Organization portal, so the design and colours are identical everywhere.
 *
 * Props
 *  - portal:   text shown under "MealMatic" (e.g. "School Portal", "Organization Portal")
 *  - children: optional custom nav items (the Organization portal passes its own
 *              links). When omitted, the shared school <SidebarNav /> is rendered,
 *              which keeps every school link + the profile-lock behaviour intact.
 *
 * Nav items must use the `edi-nav-item` class (and `active` for the current page).
 */
export default function AppSidebar({ portal = "School Portal", children }) {
  return (
    <aside className="edi-sidebar">
      {/* ---------- Brand ---------- */}
      <div className="edi-sidebar-brand">
        <div className="edi-sidebar-logo" aria-hidden="true">
          <svg viewBox="0 0 48 48" width="48" height="48">
            <circle cx="24" cy="24" r="24" fill="#d6ead9" />
            <path
              d="M24 37 C24 30 24 26 24 20"
              stroke="#6f9f74"
              strokeWidth="2"
              strokeLinecap="round"
              fill="none"
            />
            <path d="M24 10 C29 15 29 22 24 27 C19 22 19 15 24 10 Z" fill="#7fae82" />
            <path d="M23 30 C16 31 12 27 11 20 C18 19 23 23 23 30 Z" fill="#8dba8f" />
            <path d="M25 30 C32 31 36 27 37 20 C30 19 25 23 25 30 Z" fill="#6f9f74" />
          </svg>
        </div>

        <div className="edi-sidebar-brand-text">
          <div className="edi-sidebar-title">MealMatic</div>
          <div className="edi-sidebar-portal">{portal}</div>
        </div>
      </div>

      {/* ---------- Navigation ---------- */}
      <nav className="edi-sidebar-nav">
        {children ?? <SidebarNav itemClassName="edi-nav-item" iconSize={19} />}
      </nav>

      {/* ---------- Footer: tagline + leaves ---------- */}
      <div className="edi-sidebar-footer" aria-hidden="true">
        <svg
          className="edi-sidebar-leaves"
          viewBox="0 0 262 190"
          preserveAspectRatio="xMinYMax meet"
        >
          <defs>
            <path
              id="edi-leaf"
              d="M0 0 C9 -13 28 -14 42 0 C28 14 9 13 0 0 Z"
            />
          </defs>

          {/* stems */}
          <g stroke="#3f8a63" strokeWidth="2" strokeLinecap="round" fill="none" opacity=".9">
            <path d="M16 190 C30 156 6 128 20 96 C28 78 30 58 24 36" />
            <path d="M12 188 C48 172 92 170 138 176" />
            <path d="M20 128 C40 118 60 118 84 128" />
            <path d="M22 86 C34 78 44 78 58 82" />
          </g>

          {/* leaves on the upright stem */}
          <use href="#edi-leaf" transform="translate(24 38) rotate(-78) scale(.85)" fill="#4f9a6b" opacity=".95" />
          <use href="#edi-leaf" transform="translate(20 70) rotate(-158) scale(.7)" fill="#3f8a63" opacity=".95" />
          <use href="#edi-leaf" transform="translate(22 88) rotate(-12) scale(.95)" fill="#5aa574" opacity=".95" />
          <use href="#edi-leaf" transform="translate(14 118) rotate(-165) scale(.8)" fill="#3a7f5c" opacity=".95" />
          <use href="#edi-leaf" transform="translate(20 132) rotate(-32) scale(1)" fill="#4f9a6b" opacity=".95" />
          <use href="#edi-leaf" transform="translate(16 158) rotate(-168) scale(.8)" fill="#3a7f5c" opacity=".9" />

          {/* leaves on the side branches */}
          <use href="#edi-leaf" transform="translate(60 120) rotate(-30) scale(.85)" fill="#5aa574" opacity=".95" />
          <use href="#edi-leaf" transform="translate(82 128) rotate(24) scale(.75)" fill="#3f8a63" opacity=".95" />
          <use href="#edi-leaf" transform="translate(44 82) rotate(-25) scale(.65)" fill="#4f9a6b" opacity=".9" />

          {/* leaves along the bottom branch */}
          <use href="#edi-leaf" transform="translate(42 178) rotate(-160) scale(.8)" fill="#3a7f5c" opacity=".95" />
          <use href="#edi-leaf" transform="translate(66 174) rotate(-24) scale(.9)" fill="#5aa574" opacity=".95" />
          <use href="#edi-leaf" transform="translate(92 173) rotate(20) scale(.85)" fill="#4f9a6b" opacity=".95" />
          <use href="#edi-leaf" transform="translate(112 175) rotate(-14) scale(1)" fill="#3f8a63" opacity=".95" />
          <use href="#edi-leaf" transform="translate(84 176) rotate(150) scale(.7)" fill="#3a7f5c" opacity=".85" />
        </svg>

        <div className="edi-sidebar-tagline">
          <span>Better Meals</span>
          <span>
            Brighter Futures <i className="edi-sidebar-heart">♥</i>
          </span>
          <b className="edi-sidebar-underline" />
        </div>
      </div>
    </aside>
  );
}
