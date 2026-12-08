import test from "node:test";
import assert from "node:assert/strict";
import { githubAllowed, setGithubButtonVisible } from "../../app/web/github-access.js";

test("tylko allowed=true pokazuje repozytoria", () => {
  assert.equal(githubAllowed({ allowed: true }), true);
  assert.equal(githubAllowed({ allowed: false }), false);
  assert.equal(githubAllowed({ user: "owner" }), false);
  assert.equal(githubAllowed(null), false);
});

test("przycisk jest ukrywany bez zakresu i pokazywany właścicielowi", () => {
  const button = { hidden: false };
  assert.equal(setGithubButtonVisible(button, { allowed: true }), true);
  assert.equal(button.hidden, false);
  assert.equal(setGithubButtonVisible(button, { error: "repos_forbidden" }), false);
  assert.equal(button.hidden, true);
  assert.equal(setGithubButtonVisible(button, null), false);
  assert.equal(button.hidden, true);
});
