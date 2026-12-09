import fs from "node:fs";
import path from "node:path";
import { GoogleGenAI } from "@google/genai";

function loadApiKey() {
  if (process.env.GEMINI_API_KEY) return process.env.GEMINI_API_KEY.trim();
  const envFile = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../scraper/.env");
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

const [, , jobJsonArg] = process.argv;
if (!jobJsonArg) {
  console.error("Usage: node script_writer.mjs '<job-json>'");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  process.exit(3);
}

const job = JSON.parse(jobJsonArg);
const ai = new GoogleGenAI({ apiKey, httpOptions: { apiVersion: "v1beta" } });

const prompt = `Write a high-retention 28-34 second Instagram Reel / YouTube Shorts spoken voiceover script in 4 crisp visual scenes for this Indian government job.

JOB DETAILS:
- Title: ${job.title}
- Organization: ${job.org}
- Vacancies: ${job.vacancies}
- Qualification: ${job.qualification}
- Age Limit: ${job.ageLimit}
- Fee: ${job.fee}
- Salary: ${job.salary}
- Last Date: ${job.lastDate}
- State: ${job.state}

CRITICAL VOICEOVER SCRIPT RULES:
1. Write Hindi words strictly in Devanagari Hindi (e.g., दोस्तों, अगर आप, निकली है, बिल्कुल miss मत करना, मिल जाएगा, जल्दी से, आख़िरी दिन, भर लो) and write English words strictly in English letters (e.g., Graduate, 12th Pass, B.Tech, UPSC, Railway, SSC, Online Form, Apply, Last Date, Notification PDF, Vacancies, Salary, Stipend, Age Limit, FreeJobDekho dot in).
2. Sound 100% like a friendly 24-year-old Indian creator talking casually on Reels—NEVER use stiff pure-Hindi words like आवेदन, अंतिम तिथि, स्नातक, अधिसूचना, पात्रता, रोजगार.
3. Include real numbers (vacancies, salary/stipend if given, fee waiver, exact last date). Keep each scene spoken line crisp (13-20 words). Total spoken words: ~60-85 words.
4. Use natural commas, "...", and at most 1 "<short pause>" tag for punch. Never output "/" or hyphens inside dates ("22-12-2026" -> "22 December 2026") or emojis inside "spoken".
5. VISUAL CARD FIELDS (ALL strictly Latin ASCII English/Hinglish letters—NO Devanagari, NO rupee symbol ₹, write "Rs."):
   - "badge": 2-4 uppercase words (e.g., "BREAKING JOB ALERT", "ELIGIBILITY & POSTS", "SALARY & DEADLINE", "HOW TO APPLY")
   - "hero": ultra-short bold hero metric (max 18 chars, e.g. "451 POSTS", "RS. 56,100/MO", "LAST DATE: 22 DEC", "FREEJOBDEKHO.IN")
   - "headline": punchy 4-7 word title (max 44 chars)
   - "facts": array of 2 objects {"k": "SHORT KEY (max 14 chars)", "v": "Complete Clean Value (max 34 chars)"} — NEVER cut words mid-sentence!
   - "caption": short Hinglish hook pill (max 44 chars, NO duplicate words)
Return ONLY raw JSON array of 4 scene objects.`;

const responseSchema = {
  type: "ARRAY",
  items: {
    type: "OBJECT",
    properties: {
      badge: { type: "STRING" },
      hero: { type: "STRING" },
      headline: { type: "STRING" },
      facts: {
        type: "ARRAY",
        items: {
          type: "OBJECT",
          properties: {
            k: { type: "STRING" },
            v: { type: "STRING" },
          },
          required: ["k", "v"],
        },
      },
      caption: { type: "STRING" },
      spoken: { type: "STRING" },
    },
    required: ["badge", "hero", "headline", "facts", "caption", "spoken"],
  },
};

const models = ["gemini-3.5-flash-lite", "gemini-3.7-flash", "gemini-3.8-flash"];
let lastErr = null;
for (const model of models) {
  try {
    const res = await ai.models.generateContent({
      model,
      contents: prompt,
      config: {
        temperature: 0.4,
        responseMimeType: "application/json",
        responseSchema,
      },
    });
    if (res?.text) {
      console.log(res.text);
      process.exit(0);
    }
  } catch (err) {
    lastErr = err;
  }
}
console.error(lastErr?.message || "All models failed");
process.exit(1);
