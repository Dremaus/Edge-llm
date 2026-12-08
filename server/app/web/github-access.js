/** Widoczność wejścia do repozytoriów. Czysta funkcja, testowalna bez DOM. */
export function githubAllowed(status) {
  return Boolean(status && status.allowed === true);
}

export function setGithubButtonVisible(button, status) {
  const allowed = githubAllowed(status);
  if (button) button.hidden = !allowed;
  return allowed;
}
