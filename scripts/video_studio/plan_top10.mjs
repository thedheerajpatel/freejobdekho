import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const require = createRequire(path.join(REPO_ROOT, "reels/package.json"));
const { GoogleGenAI } = require("@google/genai");

function loadApiKey() {
  if (process.env.GEMINI_API_KEY) return process.env.GEMINI_API_KEY.trim();
  const envFile = path.join(REPO_ROOT, "scraper/.env");
  if (fs.existsSync(envFile)) {
    for (const line of fs.readFileSync(envFile, "utf8").split(/\r?\n/)) {
      const s = line.trim();
      if (s.startsWith("GEMINI_API_KEY=")) {
        return s.slice("GEMINI_API_KEY=".length).trim().replace(/^["']|["']$/g, "");
      }
    }
  }
  return "";
}

const [, , jobsJsonFile, dateHuman = "Today", totalActive = "2000"] = process.argv;
if (!jobsJsonFile || !fs.existsSync(jobsJsonFile)) {
  console.error("Usage: node plan_top10.mjs <top10_jobs.json> [dateHuman] [totalActive]");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  console.error("GEMINI_API_KEY not found");
  process.exit(3);
}

const jobsInput = JSON.parse(fs.readFileSync(jobsJsonFile, "utf8"));
if (!Array.isArray(jobsInput) || jobsInput.length !== 10) {
  console.error(`Expected 10 jobs in ${jobsJsonFile}, got ${jobsInput?.length}`);
  process.exit(4);
}

const jobsBlock = jobsInput
  .map(
    (j, i) =>
      `${i + 1}. rank=${j.rank} | bucket=${j.bucket} | org=${j.org} | title=${j.title} | vacancies=${j.vacancies} | qualification=${j.qualification} | state=${j.state} | lastDate=${j.lastDate} | ageLimit=${j.ageLimit || "Check Notice"}`
  )
  .join("\n");

const prompt = `You are a viral Indian Govt Jobs Shorts & Reels Director for FreeJobDekho.in.
Create a tight, high-retention 9:16 TOP 10 COUNTDOWN script (strictly under 82 seconds total when spoken!).

DATE: ${dateHuman}
TOTAL ACTIVE JOBS ON SITE: ${totalActive}

PRE-SELECTED 10 DEDUPLICATED JOBS (STRICTLY KEEP THIS EXACT ORDER: Rank 10 down to Rank 1, NEVER invent or change vacancy counts/last dates/qualifications):
${jobsBlock}

STRICT RULES:
1. ALL UI fields (badge, title, sub, teaser_num, org, post, vacancies, qualification, last_date, state, age_limit, headline, button_text, captions) MUST use ONLY ASCII English/Latin letters/digits/basic punctuation (NO emojis, NO ₹ symbol — write "Rs.", NO Devanagari inside UI cards).
2. For EVERY 'tts' field:
   - Write Hindi words in crisp Devanagari Hindi (e.g., आज, सरकारी नौकरी, लास्ट डेट, अभी, चैनल, लिंक) and English/brand/exam terms in English letters (e.g., Number 10, SSC CGL, Graduate, 12th Pass, FreeJobDekho dot in, Subscribe, Follow).
   - IMPORTANT: Write dates in spoken month-name form inside 'tts' (e.g., "24 December", "4 January", "20 December") instead of dashed numbers like "24-12-2026" so TTS speaks naturally. Use "dot in" ONLY in 'tts', NEVER in visual UI fields (write "FreeJobDekho.in" in UI fields).
   - Keep 'hook.tts' to 10-14 words (mention date '${dateHuman}', TOP 10 Govt Jobs, and tease Number 1 mega posts).
   - Keep EACH of the 10 'jobs[i].tts' to STRICTLY 10-14 words! Must speak: "Number <rank>: <short org/post>, <vacancies>, <qualification>, <state if relevant>, last date <Day Month>!"
   - Keep 'cta.tts' to 15-20 words: tell viewers to Subscribe YouTube, Follow Facebook & Instagram for daily 7:30 PM Top 10 updates, and visit FreeJobDekho dot in for direct links & more latest jobs!
   - IMPORTANT TTS PACING: Never include extra filler words. Keep total spoken words across ALL 12 segments combined around 145-165 words total so the entire video finishes cleanly under 78 seconds!
3. Keep 'jobs' array length EXACTLY 10 in the same order (rank 10, 9, 8, 7, 6, 5, 4, 3, 2, 1).
4. Keep UI strings compact so they never clip on 1080x1920 cards:
   - hook: badge <=26, title <=22, sub <=38, teaser_num must show Number 1's vacancy count like "17,727 POSTS ON #1" (<=22 chars)
   - each job: org <=24 (clean short board name), post <=42 (MUST strip repeated org/state prefixes so post names only the role/exam, e.g., "Civil Court Peon & Clerk"), vacancies <=16, qualification <=18, last_date <=18, state <=18, age_limit <=16
   - cta: badge <=26, headline <=24, sub <=40, button_text <=32
   - captions: array of 2 crisp Roman Hinglish lines per beat.

Return ONLY valid JSON matching the schema.`;

const jobItemSchema = {
  type: "OBJECT",
  properties: {
    rank: { type: "INTEGER" },
    bucket: { type: "STRING" },
    org: { type: "STRING" },
    post: { type: "STRING" },
    vacancies: { type: "STRING" },
    qualification: { type: "STRING" },
    last_date: { type: "STRING" },
    state: { type: "STRING" },
    age_limit: { type: "STRING" },
    tts: { type: "STRING" },
    captions: { type: "ARRAY", items: { type: "STRING" } },
  },
  required: [
    "rank", "bucket", "org", "post", "vacancies", "qualification",
    "last_date", "state", "age_limit", "tts", "captions",
  ],
};

const responseSchema = {
  type: "OBJECT",
  properties: {
    slug: { type: "STRING" },
    hook: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        title: { type: "STRING" },
        sub: { type: "STRING" },
        teaser_num: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "title", "sub", "teaser_num", "tts", "captions"],
    },
    jobs: { type: "ARRAY", items: jobItemSchema },
    cta: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        headline: { type: "STRING" },
        sub: { type: "STRING" },
        button_text: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "headline", "sub", "button_text", "tts", "captions"],
    },
  },
  required: ["slug", "hook", "jobs", "cta"],
};

const ai = new GoogleGenAI({ apiKey, httpOptions: { apiVersion: "v1beta" } });
const models = [
  "gemini-3.5-flash-lite",
  "gemini-3.7-flash",
  "gemini-flash-latest",
  "gemini-flash-lite-latest",
  "gemini-3.6-flash",
  "gemini-3.8-flash",
];

const errs = [];
for (let pass = 0; pass < 2; pass++) {
  if (pass > 0) await new Promise((r) => setTimeout(r, 4000));
  for (const model of models) {
    try {
      const res = await ai.models.generateContent({
        model,
        contents: prompt,
        config: {
          temperature: 0.35,
          responseMimeType: "application/json",
          responseSchema,
        },
      });
      if (res?.text) {
        const parsed = JSON.parse(res.text);
        if (Array.isArray(parsed?.jobs) && parsed.jobs.length === 10) {
          // Ground rank & factual metadata cleanly against input jobsInput
          const top1 = jobsInput[jobsInput.length - 1] || {};
          if (top1.vacancies && /\d/.test(String(top1.vacancies)) && parsed.hook) {
            parsed.hook.teaser_num = `${String(top1.vacancies).trim().toUpperCase()} ON #1`.slice(0, 22);
          }
          parsed.jobs = parsed.jobs.map((j, idx) => {
            const src = jobsInput[idx];
            return {
              ...j,
              rank: src.rank,
              bucket: src.bucket,
              vacancies: src.vacancies || j.vacancies,
              last_date: src.lastDate || j.last_date,
              qualification: src.qualification || j.qualification,
              state: src.state || j.state,
              age_limit: src.ageLimit || j.age_limit || "Check Notice",
            };
          });
          console.log(JSON.stringify(parsed));
          process.exit(0);
        }
        errs.push(`${model}[p${pass + 1}]: invalid jobs length ${parsed?.jobs?.length}`);
      } else {
        errs.push(`${model}[p${pass + 1}]: empty response`);
      }
    } catch (err) {
      errs.push(`${model}[p${pass + 1}]: ${(err?.message || String(err)).slice(0, 160)}`);
    }
  }
}

console.error(errs.join(" | ") || "Top 10 plan generation failed");
process.exit(1);
