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

const [, , topicArg, brandArg = "custom", langArg = "hinglish"] = process.argv;
if (!topicArg) {
  console.error("Usage: node plan_writer.mjs '<topic>' [brand] [lang]");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  console.error("GEMINI_API_KEY not found");
  process.exit(3);
}

const brand = brandArg.toLowerCase();
const lang = brand === "alltoolbox" ? "english" : langArg.toLowerCase();

const brandRules = {
  freejobdekho:
    "Brand: FreeJobDekho.in (Telegram: @freejobdekhoin). India Govt Jobs, Admit Cards & Results portal updated every 30 min with 1,829+ live jobs.",
  lootbazaar:
    "Brand: Loot Bazaar India (Telegram: @LootBazaarOfficialIn). Instant verified loot deals, price drops & cashback alerts on Amazon/Flipkart.",
  alltoolbox:
    "Brand: AllToolBox.in (155+ 100% client-side free online tools for PDF, Photo, Image, Finance & Dev). STRICT RULE: Pure Global English ONLY — ZERO Hindi or Hinglish words anywhere!",
  custom: "Brand: Clean modern SaaS/Creator brand.",
}[brand] || "Brand: Clean modern SaaS/Creator brand.";

const voiceRule =
  lang === "english"
    ? "Language is PURE GLOBAL ENGLISH. Both 'tts' and 'captions' and all UI fields must be crisp, conversational, high-energy Global English (zero Hindi/Hinglish)."
    : "Language is HINGLISH. For 'tts': write Hindi words in Devanagari Hindi (e.g., यार, सिर्फ, देखो, जल्दी) and English/brand words in English letters (e.g., FreeJobDekho dot in, 1-Click, Official Link, Telegram) so Indian creator TTS sounds 100% natural. For 'captions': write crisp Roman Hinglish (Latin ASCII only).";

const prompt = `You are a viral short-form 2.5D SaaS Motion Graphics Reel Director.
Convert this topic into a high-retention 6-beat 9:16 video JSON plan (~48-55 seconds total).

TOPIC / INPUT:
${topicArg}

BRAND CONTEXT:
${brandRules}

LANGUAGE & VOICE RULE:
${voiceRule}

STRICT VISUAL & CHARACTER RULES:
1. ALL UI fields (badges, headlines, card titles, subtitles, URLs, buttons, stats) MUST be strictly ASCII English/Latin letters/digits/basic punctuation (NO emojis, NO rupee symbol ₹ — write "Rs.", NO Devanagari inside UI cards).
2. Keep every UI string SHORT so it fits cleanly inside 1080x1920 cards without wrapping/clipping:
   - Beat 1: badge (<=24 chars), hero_stat (<=12 chars e.g. "70% MISS!"), headline (<=26 chars), ring_pct (integer 10..95), ring_label (<=18 chars), ring_sub (<=38 chars), tag_1 (<=28 chars), tag_2 (<=30 chars).
   - Beat 2 (3D Problem Browser): badge (<=22 chars), title (<=20 chars), sub (<=36 chars), url (<=26 chars), 3 cards (badge <=10, head <=28, sub <=34), float_top (<=18), float_bottom (<=18).
   - Beat 3 (Polarity Flip Solution Browser): badge (<=22 chars), title (<=22 chars), counter_target (integer >0), counter_suffix (<=38 chars e.g. "+ Live Updates Every 30 Min"), url (<=26 chars), 3 cards (badge <=11, head <=28, sub <=34).
   - Beat 4 (3-Step System): badge (<=22 chars), title (<=20 chars), 3 steps (title <=24, sub <=40).
   - Beat 5 (1-Click CTA): badge (<=20 chars), title (<=18 chars), sub (<=42 chars), button_text (<=28 chars), confirm_title (<=32 chars), confirm_sub (<=36 chars).
   - Beat 6 (Final CTA): badge (<=26 chars), line1 (<=16 chars), line2 (<=16 chars), 3 stats (val <=8, lbl <=11), cta_button (<=26 chars), handle (<=34 chars), footer_pill (<=42 chars).
3. Each beat needs 'tts' (14-24 natural spoken words) and 'captions' (array of 2 or 3 crisp caption lines splitting the beat cleanly).

Return ONLY valid JSON matching the schema.`;

const cardItem = {
  type: "OBJECT",
  properties: {
    badge: { type: "STRING" },
    head: { type: "STRING" },
    sub: { type: "STRING" },
  },
  required: ["badge", "head", "sub"],
};

const responseSchema = {
  type: "OBJECT",
  properties: {
    slug: { type: "STRING" },
    beat_01: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        hero_stat: { type: "STRING" },
        headline: { type: "STRING" },
        ring_pct: { type: "INTEGER" },
        ring_label: { type: "STRING" },
        ring_sub: { type: "STRING" },
        tag_1: { type: "STRING" },
        tag_2: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "hero_stat", "headline", "ring_pct", "ring_label", "ring_sub", "tag_1", "tag_2", "tts", "captions"],
    },
    beat_02: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        title: { type: "STRING" },
        sub: { type: "STRING" },
        url: { type: "STRING" },
        cards: { type: "ARRAY", items: cardItem },
        float_top: { type: "STRING" },
        float_bottom: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "title", "sub", "url", "cards", "float_top", "float_bottom", "tts", "captions"],
    },
    beat_03: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        title: { type: "STRING" },
        counter_target: { type: "INTEGER" },
        counter_suffix: { type: "STRING" },
        url: { type: "STRING" },
        cards: { type: "ARRAY", items: cardItem },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "title", "counter_target", "counter_suffix", "url", "cards", "tts", "captions"],
    },
    beat_04: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        title: { type: "STRING" },
        steps: {
          type: "ARRAY",
          items: {
            type: "OBJECT",
            properties: {
              title: { type: "STRING" },
              sub: { type: "STRING" },
            },
            required: ["title", "sub"],
          },
        },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "title", "steps", "tts", "captions"],
    },
    beat_05: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        title: { type: "STRING" },
        sub: { type: "STRING" },
        button_text: { type: "STRING" },
        confirm_title: { type: "STRING" },
        confirm_sub: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "title", "sub", "button_text", "confirm_title", "confirm_sub", "tts", "captions"],
    },
    beat_06: {
      type: "OBJECT",
      properties: {
        badge: { type: "STRING" },
        line1: { type: "STRING" },
        line2: { type: "STRING" },
        stats: {
          type: "ARRAY",
          items: {
            type: "OBJECT",
            properties: {
              val: { type: "STRING" },
              lbl: { type: "STRING" },
            },
            required: ["val", "lbl"],
          },
        },
        cta_button: { type: "STRING" },
        handle: { type: "STRING" },
        footer_pill: { type: "STRING" },
        tts: { type: "STRING" },
        captions: { type: "ARRAY", items: { type: "STRING" } },
      },
      required: ["badge", "line1", "line2", "stats", "cta_button", "handle", "footer_pill", "tts", "captions"],
    },
  },
  required: ["slug", "beat_01", "beat_02", "beat_03", "beat_04", "beat_05", "beat_06"],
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
  if (pass > 0) {
    await new Promise((r) => setTimeout(r, 4000));
  }
  for (const model of models) {
    try {
      const res = await ai.models.generateContent({
        model,
        contents: prompt,
        config: {
          temperature: 0.45,
          responseMimeType: "application/json",
          responseSchema,
        },
      });
      if (res?.text) {
        console.log(res.text);
        process.exit(0);
      }
      errs.push(`${model}[p${pass + 1}]: empty response`);
    } catch (err) {
      errs.push(`${model}[p${pass + 1}]: ${(err?.message || String(err)).slice(0, 180)}`);
    }
  }
}
console.error(errs.join(" | ") || "Plan generation failed");
process.exit(1);
