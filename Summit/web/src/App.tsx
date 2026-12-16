import { useEffect, useState } from "react";
import CfbApp from "./cfb/CfbApp";
import CbbApp from "./cbb/CbbApp";

type Sport = "cbb" | "cfb";
const CFB_TABS = ["rankings", "conferences", "bracket", "projected", "climb", "custom", "playoff", "sheets", "lab"];

const sportFromHash = (): Sport => {
  const h = window.location.hash.slice(1);
  if (h.startsWith("cfb") || CFB_TABS.includes(h)) return "cfb";
  return "cbb";
};

export default function App() {
  const [sport, setSport] = useState<Sport>(sportFromHash);
  useEffect(() => {
    const on = () => setSport(sportFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    document.title = sport === "cbb" ? "Summit · Bracketology" : "Summit · Playoff Committee";
  }, [sport]);

  return (
    <div className="page">
      <div className="sport-switch">
        <span className="brand">▲ Summit</span>
        <a href="#cbb/bracketology" className={sport === "cbb" ? "on" : ""}>🏀 Men's Basketball</a>
        <a href="#cfb/playoff" className={sport === "cfb" ? "on" : ""}>🏈 Football</a>
      </div>
      {sport === "cbb" ? <CbbApp /> : <CfbApp />}
    </div>
  );
}
