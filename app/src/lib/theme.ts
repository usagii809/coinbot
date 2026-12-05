export type ThemePref = "light" | "dark";

export function getTheme(): ThemePref {
  try {
    const p = localStorage.getItem("themePref");
    if (p === "light" || p === "dark") return p;
  } catch { /* 사생활 보호 모드 */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function setTheme(p: ThemePref) {
  try { localStorage.setItem("themePref", p); } catch { /* 무시 */ }
  document.documentElement.classList.toggle("dark", p === "dark");
}
