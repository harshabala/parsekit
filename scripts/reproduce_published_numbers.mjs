import { readFileSync } from "node:fs";

const readme = readFileSync(new URL("../README.md", import.meta.url), "utf8");
const ratios = JSON.parse(
  readFileSync(new URL("./benchmark-ratios.json", import.meta.url), "utf8"),
);
const results = readFileSync(
  new URL("../docs/benchmark-results.md", import.meta.url),
  "utf8",
);
const tokenStats = readFileSync(
  new URL("../src/lib/tokenStats.ts", import.meta.url),
  "utf8",
);
const jobOutcomes = readFileSync(
  new URL("../src/lib/jobOutcomes.ts", import.meta.url),
  "utf8",
);
const locales = {
  en: JSON.parse(
    readFileSync(new URL("../src/locales/en.json", import.meta.url), "utf8"),
  ),
  es: JSON.parse(
    readFileSync(new URL("../src/locales/es.json", import.meta.url), "utf8"),
  ),
  zh: JSON.parse(
    readFileSync(new URL("../src/locales/zh.json", import.meta.url), "utf8"),
  ),
};

const messageMatch = tokenStats.match(
  /LONG_CHATGPT_MESSAGE_TOKENS = (\d+)/,
);
if (!messageMatch) {
  console.error("missing LONG_CHATGPT_MESSAGE_TOKENS");
  process.exit(1);
}
const messageTokens = messageMatch[1];

const capMatch = jobOutcomes.match(/JOB_OUTCOMES_CAP = (\d+)/);
if (!capMatch) {
  console.error("missing JOB_OUTCOMES_CAP");
  process.exit(1);
}
const jobWindow = capMatch[1];

const fourCharClaims = [
  ["en", /4 character/],
  ["es", /4 caracteres/],
  ["zh", /4 字符/],
];
for (const [lang, pattern] of fourCharClaims) {
  const method = locales[lang].scoreboard?.method ?? "";
  if (pattern.test(method)) {
    console.error(`${lang} scoreboard still claims a four-character token estimate`);
    process.exit(1);
  }
}
if (!locales.en.scoreboard?.method?.includes("cl100k")) {
  console.error("English scoreboard method does not name cl100k");
  process.exit(1);
}
for (const [lang, locale] of Object.entries(locales)) {
  const hint = locale.scoreboard?.successRateHint ?? "";
  if (!hint.includes(jobWindow)) {
    console.error(`${lang} success-rate hint does not show job window ${jobWindow}`);
    process.exit(1);
  }
}

const lines = [
  "tokenizer cl100k_base",
  `long ChatGPT message ${messageTokens} tokens`,
  "scoreboard method cl100k",
  `job window ${jobWindow} jobs`,
];
for (const [type, entry] of Object.entries(ratios.by_file_type)) {
  lines.push(`${type} avg_reduction_ratio ${entry.avg_reduction_ratio}`);
}
const deltas = [...results.matchAll(/\| (\S+\.\w+) \|[^|]+\|[^|]+\|[^|]+\|[^|]+\| ([0-9.]+%) \|/g)];
if (deltas.length === 0) {
  console.error("benchmark table has no delta column");
  process.exit(1);
}
for (const match of deltas) {
  lines.push(`${match[1]} delta ${match[2]}`);
}

for (const line of lines) {
  console.log(line);
}

const required = ["cl100k_base", messageTokens, "0.0%", jobWindow];
const missing = required.filter((item) => !readme.includes(item));
if (missing.length > 0) {
  console.error(`README is missing: ${missing.join(", ")}`);
  process.exit(1);
}
if (readme.includes("4 chars/token")) {
  console.error("README still claims 4 chars/token");
  process.exit(1);
}
