export default function FoodIllustration() {
  return (
    <div className="food-illustration" aria-hidden="true">
      {/* ===== Carrot ===== */}
      <svg width="112" height="112" viewBox="0 0 120 120">
        <defs>
          <linearGradient id="fi-carrot" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#ffc27a" />
            <stop offset="55%" stopColor="#f58a35" />
            <stop offset="100%" stopColor="#d9601c" />
          </linearGradient>
          <linearGradient id="fi-leaf" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#a8e08a" />
            <stop offset="100%" stopColor="#4fa35a" />
          </linearGradient>
        </defs>

        <ellipse cx="60" cy="113" rx="28" ry="4" fill="#1d3b2a" opacity="0.12" />

        {/* leaves */}
        <path d="M62 36 C54 18 64 6 80 8 C80 24 74 34 62 36 Z" fill="url(#fi-leaf)" />
        <path d="M66 36 C66 16 80 6 96 14 C90 28 80 36 66 36 Z" fill="url(#fi-leaf)" />
        <path d="M56 38 C44 26 46 12 60 8 C62 22 62 32 56 38 Z" fill="#7cc46a" />
        <path d="M63 34 C64 22 72 14 82 12" stroke="#3f8a4a" strokeWidth="1.5" fill="none" opacity="0.5" />

        {/* body */}
        <path
          d="M46 38 L80 38 C88 38 90 46 86 54 L66 104 C63 111 55 111 53 104 L36 62 C33 52 37 38 46 38 Z"
          fill="url(#fi-carrot)"
        />

        {/* ridges */}
        <path d="M46 56 Q55 58 62 55" stroke="#c4541a" strokeWidth="2.2" fill="none" strokeLinecap="round" opacity="0.45" />
        <path d="M51 72 Q60 74 68 71" stroke="#c4541a" strokeWidth="2.2" fill="none" strokeLinecap="round" opacity="0.45" />
        <path d="M56 88 Q62 90 68 88" stroke="#c4541a" strokeWidth="2.2" fill="none" strokeLinecap="round" opacity="0.45" />

        {/* highlight */}
        <path d="M48 46 Q50 62 44 74" stroke="#ffffff" strokeWidth="4" fill="none" strokeLinecap="round" opacity="0.35" />
      </svg>

      {/* ===== Broccoli ===== */}
      <svg width="112" height="112" viewBox="0 0 120 120">
        <defs>
          <radialGradient id="fi-floret" cx="0.35" cy="0.3" r="0.8">
            <stop offset="0%" stopColor="#7fdca0" />
            <stop offset="60%" stopColor="#2f9d69" />
            <stop offset="100%" stopColor="#1c7350" />
          </radialGradient>
          <linearGradient id="fi-stem" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#c6e89a" />
            <stop offset="100%" stopColor="#7fb35a" />
          </linearGradient>
        </defs>

        <ellipse cx="60" cy="113" rx="28" ry="4" fill="#1d3b2a" opacity="0.12" />

        {/* stem */}
        <path d="M50 70 Q53 90 48 108 L72 108 Q67 90 70 70 Z" fill="url(#fi-stem)" />

        {/* florets, back to front */}
        <circle cx="38" cy="50" r="18" fill="url(#fi-floret)" />
        <circle cx="82" cy="50" r="18" fill="url(#fi-floret)" />
        <circle cx="60" cy="30" r="21" fill="url(#fi-floret)" />
        <circle cx="48" cy="66" r="16" fill="url(#fi-floret)" />
        <circle cx="72" cy="66" r="16" fill="url(#fi-floret)" />
        <circle cx="60" cy="50" r="17" fill="url(#fi-floret)" />

        {/* texture highlights */}
        <circle cx="54" cy="22" r="5" fill="#d6f7e2" opacity="0.5" />
        <circle cx="34" cy="42" r="4" fill="#d6f7e2" opacity="0.45" />
        <circle cx="80" cy="42" r="4" fill="#d6f7e2" opacity="0.45" />
        <circle cx="66" cy="60" r="3" fill="#d6f7e2" opacity="0.4" />
      </svg>

      {/* ===== Egg ===== */}
      <svg width="112" height="112" viewBox="0 0 120 120">
        <defs>
          <radialGradient id="fi-egg" cx="0.38" cy="0.32" r="0.8">
            <stop offset="0%" stopColor="#f9e4c2" />
            <stop offset="70%" stopColor="#dca070" />
            <stop offset="100%" stopColor="#b8703e" />
          </radialGradient>
        </defs>

        <ellipse cx="60" cy="113" rx="26" ry="4" fill="#1d3b2a" opacity="0.12" />

        {/* egg shape: narrower at the top */}
        <path
          d="M60 14 C82 14 96 52 96 76 C96 98 80 108 60 108 C40 108 24 98 24 76 C24 52 38 14 60 14 Z"
          fill="url(#fi-egg)"
        />

        {/* highlight */}
        <ellipse cx="46" cy="46" rx="9" ry="15" fill="#ffffff" opacity="0.4" transform="rotate(-18 46 46)" />

        {/* shell speckles */}
        <circle cx="70" cy="68" r="1.8" fill="#8f5230" opacity="0.4" />
        <circle cx="54" cy="84" r="1.5" fill="#8f5230" opacity="0.4" />
        <circle cx="78" cy="88" r="1.4" fill="#8f5230" opacity="0.4" />
      </svg>
    </div>
  );
}
