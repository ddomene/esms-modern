import React, { useEffect, useState } from "react";

interface Props {
  abbr: string;
  name?: string;
  crestUrl?: string | null;
  size?: number;
}

const SHIELD_PALETTES: Array<[string, string]> = [
  ["#10b981", "#064e3b"],
  ["#38bdf8", "#0c4a6e"],
  ["#f59e0b", "#78350f"],
  ["#ef4444", "#7f1d1d"],
  ["#a855f7", "#4c1d95"],
  ["#ec4899", "#831843"],
  ["#14b8a6", "#134e4a"],
  ["#6366f1", "#312e81"],
];

function pickPalette(abbr: string): [string, string] {
  let hash = 0;
  for (let i = 0; i < abbr.length; i++) {
    hash = (hash * 31 + abbr.charCodeAt(i)) >>> 0;
  }
  return SHIELD_PALETTES[hash % SHIELD_PALETTES.length];
}

export function TeamCrest({ abbr, name, crestUrl, size = 24 }: Props) {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [crestUrl]);

  const isSafeUrl = Boolean(crestUrl && /^https?:\/\//i.test(crestUrl.trim()));

  if (isSafeUrl && crestUrl && !imgFailed) {
    return (
      <img
        src={crestUrl}
        alt={`Escudo ${name || abbr}`}
        title={name || abbr}
        width={size}
        height={size}
        referrerPolicy="no-referrer"
        loading={size >= 36 ? "eager" : "lazy"}
        onError={() => setImgFailed(true)}
        style={{
          width: size,
          height: size,
          objectFit: "contain",
          verticalAlign: "middle",
          flexShrink: 0,
          filter: "drop-shadow(0 2px 6px rgba(0, 0, 0, 0.55))",
        }}
      />
    );
  }

  const [primary, secondary] = pickPalette(abbr || "CLB");
  const label = (abbr || "FC").slice(0, 3).toUpperCase();

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role="img"
      aria-label={`Escudo ${name || abbr}`}
      style={{
        width: size,
        height: size,
        verticalAlign: "middle",
        flexShrink: 0,
      }}
    >
      <path
        d="M16 2 L28 6 V15 C28 22.5 22.8 27.6 16 30 C9.2 27.6 4 22.5 4 15 V6 Z"
        fill={secondary}
        stroke={primary}
        strokeWidth="2"
      />
      <path
        d="M16 4 L26 7.3 V15 C26 21.3 21.6 25.8 16 28 V4 Z"
        fill={primary}
        fillOpacity="0.28"
      />
      <text
        x="16"
        y="18.5"
        textAnchor="middle"
        fill="#f8fafc"
        fontSize="8.5"
        fontWeight="800"
        fontFamily="system-ui, sans-serif"
      >
        {label}
      </text>
    </svg>
  );
}
