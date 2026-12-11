export default function BrandLogo() {
  const row = {
    display: "flex",
    alignItems: "center",
    gap: 14,
    width: "max-content",
    height: "auto",
    margin: 0,
    padding: 0,
    background: "transparent",
    border: "none",
    borderRadius: 0,
    boxShadow: "none",
    whiteSpace: "nowrap",
  };

  const iconBox = {
    width: 52,
    height: 52,
    flex: "0 0 52px",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "transparent",
    border: "none",
    borderRadius: 0,
    padding: 0,
    margin: 0,
    boxShadow: "none",
  };

  const textBlock = {
    display: "flex",
    flexDirection: "column",
    gap: 5,
    margin: 0,
    padding: 0,
    background: "transparent",
    border: "none",
  };

  const name = {
    display: "block",
    margin: 0,
    padding: 0,
    background: "transparent",
    fontFamily: '"Playfair Display", Georgia, serif',
    fontSize: 30,
    fontWeight: 700,
    lineHeight: 1,
    color: "#0f5c48",
    whiteSpace: "nowrap",
    textTransform: "none",
    letterSpacing: "normal",
    textShadow: "none",
  };

  const sub = {
    display: "block",
    margin: 0,
    padding: 0,
    background: "transparent",
    fontFamily: '"DM Sans", Arial, sans-serif',
    fontSize: 13,
    fontWeight: 500,
    lineHeight: 1.2,
    color: "#3f7f68",
    whiteSpace: "nowrap",
    textTransform: "none",
    letterSpacing: "normal",
    textShadow: "none",
  };

  return (
    <div className="mm-brand-row" style={row}>
      <div className="mm-brand-mark" style={iconBox}>
        <svg viewBox="0 0 56 56" width="52" height="52" aria-hidden="true" style={{ display: "block" }}>
          <defs>
            <linearGradient id="mm-brand-bg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#1fa37a" />
              <stop offset="100%" stopColor="#0c6e52" />
            </linearGradient>
            <linearGradient id="mm-brand-leaf" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#d4f5e0" />
              <stop offset="100%" stopColor="#8fd3a8" />
            </linearGradient>
          </defs>

          {/* accent dot, top-right */}
          <circle cx="46" cy="9" r="6.5" fill="#1e9a6e" />

          {/* rounded green tile */}
          <rect x="3" y="8" width="48" height="48" rx="14" fill="url(#mm-brand-bg)" />

          {/* sprout */}
          <path d="M27 24 C25 19 21 17 17 18 C18 22 22 25 27 24 Z" fill="url(#mm-brand-leaf)" />
          <path d="M28 24 C30 19 34 16 38 17 C37 21 33 24 28 24 Z" fill="url(#mm-brand-leaf)" />
          <path d="M27.5 25 L27.5 30" stroke="#d4f5e0" strokeWidth="1.6" strokeLinecap="round" />

          {/* bowl */}
          <path d="M12 33 H44 Q44 45 28 45 Q12 45 12 33 Z" fill="#ffffff" />
          <rect x="10" y="31" width="36" height="3.5" rx="1.75" fill="#ffffff" />
        </svg>
      </div>

      <div className="mm-brand-text" style={textBlock}>
        <div className="mm-brand-name" style={name}>MealMatic</div>
        <div className="mm-brand-sub" style={sub}>Healthy Meals &nbsp;·&nbsp; Brighter Futures</div>
      </div>
    </div>
  );
}
