import React from "react";
import logoNavy from "@/assets/logo-navy.png";
import logoGold from "@/assets/logo-gold.png";

// The Daawatey wordmark (دعوتي + lotus + DAAWATEY, the 2026-12 logo). It
// already spells the name, so screens show it alone, not next to a
// "دعوتي" text. Navy on the light theme, gold on dark backgrounds:
// tone="auto" follows the app's dark mode (AuthContext's useDarkModeSync
// toggles the "dark" class), tone="gold" is for always-dark sections such as
// the home page's hero and footer. Size it by height (h-*).
export default function BrandLogo({ tone = "auto", className = "h-8", alt = "دعوتي" }) {
  if (tone === "gold") return <img src={logoGold} alt={alt} className={`w-auto ${className}`} />;
  if (tone === "navy") return <img src={logoNavy} alt={alt} className={`w-auto ${className}`} />;
  return (
    <>
      <img src={logoNavy} alt={alt} className={`w-auto dark:hidden ${className}`} />
      <img src={logoGold} alt={alt} className={`w-auto hidden dark:block ${className}`} />
    </>
  );
}
