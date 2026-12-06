// @vitest-environment node
// Project rules checked over frontend/src and the build entry (plan §3 and §7).
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const root = fileURLToPath(new URL("../..", import.meta.url));
const src = join(root, "src");

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}

const rel = (path: string) => relative(root, path).split(sep).join("/");
const codeFiles = walk(src).filter((path) => /\.(ts|tsx)$/.test(path));
const styleFiles = walk(src).filter((path) => path.endsWith(".css"));
const read = (path: string) => readFileSync(path, "utf8");

/** Files allowed to break the no-domain-data rule. Empty: the old workspace is gone. */
const KNOWN_LEGACY = new Set<string>();

describe("no domain data in src", () => {
  const checks: [string, RegExp][] = [
    // Standard names such as SHA-256 or UTF-8 look like keys and are allowed.
    ["Jira key", /\b(?!(?:SHA|UTF|ISO)-)[A-Z][A-Z0-9]{1,9}-\d+\b/],
    ["40-hex SHA", /\b[0-9a-f]{40}\b/i],
    ["e-mail address", /[\w.+-]+@[\w-]+\.[a-z]{2,}/i],
    ["rule id", /["'`][^"'`]*\bC[1-9]\b[^"'`]*["'`]/],
    ["verdict or outcome literal", /["'`](PASS|FAIL|REVIEW|UNKNOWN|SATISFIED|VIOLATED|INSUFFICIENT_EVIDENCE|NOT_APPLICABLE)["'`]/],
    ["job status literal", /["'`](queued|running|succeeded)["'`]/],
  ];
  for (const file of codeFiles) {
    const path = rel(file);
    it(`${path} has no hard-coded domain data`, () => {
      if (KNOWN_LEGACY.has(path)) return;
      const text = read(file);
      for (const [name, pattern] of checks) expect(text, `${name} in ${path}`).not.toMatch(pattern);
    });
  }

  it("the known legacy list only names files that exist", () => {
    for (const path of KNOWN_LEGACY) expect(existsSync(join(root, path)), path).toBe(true);
  });
});

describe("API access", () => {
  it("only src/api calls fetch", () => {
    const offenders = codeFiles.filter((file) => /\bfetch\s*\(/.test(read(file)) && !rel(file).startsWith("src/api/")).map(rel);
    expect(offenders).toEqual([]);
  });

  it("only the shared CasesProvider loads the case list", () => {
    const offenders = codeFiles.filter((file) => /\blistCases\b/.test(read(file)) && !["src/api/endpoints.ts", "src/app/cases.tsx"].includes(rel(file))).map(rel);
    expect(offenders).toEqual([]);
  });

  it("src never touches browser storage or the console", () => {
    const offenders = codeFiles.filter((file) => /\b(localStorage|sessionStorage|console)\s*\./.test(read(file))).map(rel);
    expect(offenders).toEqual([]);
  });
});

describe("fonts", () => {
  it("are self-hosted: no Google Fonts anywhere in the entry or src", () => {
    for (const file of [join(root, "index.html"), ...codeFiles, ...styleFiles]) {
      expect(read(file), rel(file)).not.toMatch(/fonts\.(googleapis|gstatic)\.com/);
    }
  });

  it("every font file referenced by fonts.css exists under src/ui/fonts, with its licence", () => {
    const css = read(join(src, "ui", "fonts.css"));
    const urls = [...css.matchAll(/url\(\.\/(fonts\/[^)]+)\)/g)].map((match) => match[1]);
    expect(urls).toHaveLength(4);
    for (const url of urls) expect(existsSync(join(src, "ui", url)), url).toBe(true);
    expect(existsSync(join(src, "ui", "fonts", "OFL-PlusJakartaSans.txt"))).toBe(true);
    expect(existsSync(join(src, "ui", "fonts", "OFL-JetBrainsMono.txt"))).toBe(true);
    expect(css).toMatch(/font-family: 'Plus Jakarta Sans'/);
    expect(css).toMatch(/font-family: 'JetBrains Mono'/);
  });
});

describe("tokens", () => {
  // The exact :root variables of ui-reference/codeatlas-ui-mockup-sky-sage.html.
  const expected: Record<string, string> = {
    "--primary": "#3B7EA1", "--primary-d": "#2E6684", "--primary-t": "#E3EEF4",
    "--page": "#F4F8F9", "--sidebar": "#EAF3F4", "--sage": "#86BFA3", "--sage-t": "#E4F1EA",
    "--ink": "#16323F", "--body": "#2F4A57", "--muted": "#5B7380", "--hair": "#DCE7EA", "--white": "#FFFFFF",
    "--pass": "#23855A", "--pass-t": "#E3F2EA",
    "--fail": "#C23A52", "--fail-t": "#F8E4E8",
    "--review": "#A35E0C", "--review-t": "#F8EDDF",
    "--unknown": "#6E6478", "--unknown-t": "#ECE8EF",
    "--ui": "'Plus Jakarta Sans',system-ui,-apple-system,'Segoe UI',sans-serif",
    "--mono": "'JetBrains Mono',ui-monospace,Consolas,monospace",
    "--r-shell": "28px", "--r-card": "18px", "--r-sm": "12px",
    "--sh-card": "0 4px 16px rgba(22,50,63,.07)", "--sh-shell": "0 20px 60px rgba(22,50,63,.10)",
  };

  it("tokens.css declares exactly the mock-up variables", () => {
    const css = read(join(src, "ui", "tokens.css"));
    const found = Object.fromEntries([...css.matchAll(/(--[\w-]+):([^;]+);/g)].map((match) => [match[1], match[2].trim()]));
    expect(found).toEqual(expected);
  });

  it("uses no purple: every saturated colour in src is outside the violet hues", () => {
    const allowed = new Set(["#6E6478", "#ECE8EF"]); // UNKNOWN text and background, as specified
    const offenders: string[] = [];
    for (const file of [...styleFiles, ...codeFiles, join(root, "index.html")]) {
      for (const match of read(file).matchAll(/#([0-9a-f]{6})\b/gi)) {
        const hex = `#${match[1].toUpperCase()}`;
        if (allowed.has(hex)) continue;
        const [r, g, b] = [0, 2, 4].map((i) => parseInt(match[1].slice(i, i + 2), 16) / 255);
        const max = Math.max(r, g, b); const min = Math.min(r, g, b); const delta = max - min;
        const light = (max + min) / 2;
        const sat = delta === 0 ? 0 : delta / (1 - Math.abs(2 * light - 1));
        if (delta === 0) continue;
        let hue = max === r ? ((g - b) / delta) % 6 : max === g ? (b - r) / delta + 2 : (r - g) / delta + 4;
        hue = (hue * 60 + 360) % 360;
        if (hue >= 250 && hue <= 330 && sat > 0.15) offenders.push(`${hex} in ${rel(file)}`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("status colours match the specification", () => {
    const css = read(join(src, "ui", "tokens.css"));
    expect(css).toMatch(/--pass:#23855A/);
    expect(css).toMatch(/--fail:#C23A52/);
    expect(css).toMatch(/--review:#A35E0C/);
    expect(css).toMatch(/--unknown:#6E6478; --unknown-t:#ECE8EF/);
  });
});
