// Runs before the first paint so a saved theme does not flash. A file, not an inline
// script, so the Content-Security-Policy can forbid inline scripts.
try {
  const saved = localStorage.getItem("apg.theme");
  if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
} catch {
  // storage is blocked: follow the system theme
}
