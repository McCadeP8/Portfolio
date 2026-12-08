import { useState } from "react";

const CONF_BASE = "https://a.espncdn.com/i/teamlogos/ncaa_conf";

/** Tries each URL in order (dark-background variant first), falling back on load errors. */
function FallbackImg({ srcs, size, className }: { srcs: (string | null | undefined)[]; size: number; className?: string }) {
  const list = srcs.filter((s): s is string => !!s);
  const [i, setI] = useState(0); // i > 0: dark-background variant missing, using the regular logo
  if (i >= list.length) return <span className={`logo-ph ${className ?? ""}`} style={{ width: size, height: size }} />;
  return (
    <img src={list[i]} alt="" loading="lazy" width={size} height={size}
      className={`${className ?? ""}${i > 0 && list.length > 1 ? " light-tile" : ""}`}
      style={{ width: size, height: size, objectFit: "contain" }}
      onError={() => setI(i + 1)} />
  );
}

export function TeamLogo({ team, size = 30 }: { team: { id?: string; logo: string | null; logoDark: string | null }; size?: number }) {
  if (team.id === "FCS") return <FcsLogo size={size} />;
  return <FallbackImg srcs={[team.logoDark, team.logo]} size={size} />;
}

export function ConfLogo({ confId, size = 32 }: { confId: string; size?: number }) {
  return <FallbackImg srcs={[`${CONF_BASE}/500-dark/${confId}.png`, `${CONF_BASE}/500/${confId}.png`]}
    size={size} className="conf-logo" />;
}

/** FCS bucket: a real logo if public/logos/fcs.png exists, otherwise a styled "FCS" badge. */
export function FcsLogo({ size = 26 }: { size?: number }) {
  const [ok, setOk] = useState(true);
  if (ok) {
    return <img src={`${import.meta.env.BASE_URL}logos/fcs.png`} alt="FCS" width={size} height={size}
      style={{ width: size, height: size, objectFit: "contain" }} onError={() => setOk(false)} />;
  }
  return <span className="fcs-badge" style={{ width: size, height: size, fontSize: size * 0.36 }}>FCS</span>;
}
