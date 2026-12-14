import { useEffect, useState } from "react";
import Icon from "./Icon";

/** Light / dark switch. Remembers the choice; before the first choice it follows the Mac / phone setting. */
export function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.getAttribute("data-theme") || "light");
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#0c1310" : "#16213b");
  }, [theme]);
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    const onChange = (e) => { if (!localStorage.getItem("aes_theme")) setTheme(e.matches ? "dark" : "light"); };
    mq?.addEventListener?.("change", onChange);
    return () => mq?.removeEventListener?.("change", onChange);
  }, []);
  const toggle = () => setTheme((t) => {
    const next = t === "dark" ? "light" : "dark";
    localStorage.setItem("aes_theme", next);
    return next;
  });
  return [theme, toggle];
}

export default function ThemeToggle({ className = "icon-round" }) {
  const [theme, toggle] = useTheme();
  return (
    <button className={className} onClick={toggle} aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      title={theme === "dark" ? "Light mode" : "Dark mode"}>
      <Icon n={theme === "dark" ? "sun" : "moon"} />
    </button>
  );
}
