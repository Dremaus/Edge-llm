// Weryfikuje docs/SKILLS_LEDGER.md:
// 1) skill istnieje w katalogu Skill-Master (node bin/skills.mjs info <id>),
// 2) wskazany plik lub commit istnieje,
// 3) wiersz ma cytat dowodowy.
// Kończy się błędem, jeśli zweryfikowanych skilli jest mniej niż 20.
import { readFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "..");
const LEDGER = resolve(process.argv[2] || join(HERE, "SKILLS_LEDGER.md"));
const SKILL_MASTER = process.env.SKILL_MASTER || join(homedir(), "Skill-Master");

if (!existsSync(LEDGER)) {
  console.error("Brak pliku:", LEDGER);
  process.exit(1);
}
if (!existsSync(join(SKILL_MASTER, "bin", "skills.mjs"))) {
  console.error("Brak katalogu Skill-Master:", SKILL_MASTER);
  process.exit(1);
}

const lines = readFileSync(LEDGER, "utf8").split(/\r?\n/);
const rows = [];
for (const line of lines) {
  const t = line.trim();
  if (!t.startsWith("|")) continue;
  if (/^\|\s*-+/.test(t)) continue;
  if (/^\|\s*id skilla/i.test(t)) continue;
  const cols = t.split("|").slice(1, -1).map((c) => c.trim());
  if (cols.length < 5) continue;
  rows.push({ id: cols[0].replace(/`/g, "").trim(), hour: cols[1], why: cols[2], artifact: cols[3], evidence: cols[4] });
}

let ok = 0;
const failures = [];
const pathRe = /([A-Za-z0-9_][A-Za-z0-9_./-]*\.(?:mjs|json|html|css|js|md|py|ts|yml|yaml|png|txt|xml))(?![A-Za-z0-9])/g;

for (const [i, r] of rows.entries()) {
  const label = `#${i + 1} ${r.id}`;
  if (!r.id) {
    failures.push(`${label}: brak id`);
    continue;
  }
  let skillOk = false;
  try {
    const out = execFileSync(process.execPath, ["bin/skills.mjs", "info", r.id], {
      cwd: SKILL_MASTER,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    skillOk = out.includes(r.id) || out.includes(r.id.split("/").pop());
  } catch (e) {
    failures.push(`${label}: skill nie istnieje w katalogu`);
    continue;
  }
  if (!skillOk) {
    failures.push(`${label}: info nie potwierdza id`);
    continue;
  }

  const paths = [...r.artifact.matchAll(pathRe)].map((m) => m[1]);
  const commit = /commit:([0-9a-f]{7,40})/i.exec(r.artifact);
  let artifactOk = false;
  for (const p of paths) {
    if (existsSync(resolve(REPO, p.replace(/\\/g, "/")))) {
      artifactOk = true;
      break;
    }
  }
  if (!artifactOk && commit) {
    try {
      execFileSync("git", ["cat-file", "-e", commit[1]], { cwd: REPO, stdio: "ignore" });
      artifactOk = true;
    } catch {
      failures.push(`${label}: commit ${commit[1]} nie istnieje`);
    }
  }
  if (!artifactOk) {
    failures.push(`${label}: brak istniejącego pliku/commita (${r.artifact.slice(0, 90)})`);
    continue;
  }

  const hasQuote = /[""„”`]/.test(r.evidence) && r.evidence.length >= 60;
  if (!hasQuote) {
    failures.push(`${label}: brak cytatu dowodowego`);
    continue;
  }

  ok++;
  console.log(`PASS ${label} | ${r.artifact.slice(0, 70)}`);
}

console.log(`\nZweryfikowane skille: ${ok}/${rows.length} (wymagane: 20)`);
if (failures.length) {
  console.log("\nOdrzucone wiersze:");
  failures.forEach((f) => console.log(" -", f));
}
if (ok < 20 || failures.length) {
  console.error("\nWYNIK: FAIL");
  process.exit(1);
}
console.log("\nWYNIK: PASS");
