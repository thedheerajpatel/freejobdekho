import fs from "node:fs";
import path from "node:path";
import { GoogleGenAI } from "@google/genai";

/**
 * Gemini 3.8 Flash TTS helper for FreeJobDekho Reels & YouTube Shorts.
 * Creates (and caches) a natural Indian Hinglish creator Voice Design ID,
 * then synthesizes expressive human-sounding speech into WAV.
 */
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

const [, , outWav, textArg, styleArg] = process.argv;
if (!outWav || !textArg) {
  console.error("Usage: node tts.mjs <out.wav> <text> [style]");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  console.error("GEMINI_API_KEY not found in env or scraper/.env");
  process.exit(3);
}

const ai = new GoogleGenAI({
  apiKey,
  httpOptions: { apiVersion: "v1beta" },
});

const cachePath = path.resolve(path.dirname(new URL(import.meta.url).pathname), ".voice_id");
let voiceId = process.env.GEMINI_TTS_VOICE || "";

if (!voiceId && fs.existsSync(cachePath)) {
  voiceId = fs.readFileSync(cachePath, "utf8").trim();
}

if (!voiceId) {
  try {
    const createdVoice = await ai.voices.create({
      store: true,
      voice: {
        model: "gemini-3.8-flash-tts",
        type: "prompted",
        display_name: "FreeJobDekho Hinglish Creator",
        gender: "male",
        language_code: "hi-IN",
        prompted: {
          input:
            "A warm, energetic 24-year-old Indian male YouTube creator speaking crisp, natural Hinglish with relatable pacing, light breath pauses, and genuine excitement—sounds like a helpful friend, never robotic.",
        },
      },
    });
    if (createdVoice?.id) {
      voiceId = createdVoice.id;
      fs.writeFileSync(cachePath, voiceId, "utf8");
      console.error(`[Gemini 3.8 TTS] Designed custom creator voice: ${voiceId}`);
    }
  } catch (err) {
    console.error(`[Gemini 3.8 TTS Warn] Voice Design fallback to Puck: ${err.message}`);
  }
}

if (!voiceId) {
  voiceId = "Puck";
}

const style =
  styleArg ||
  "friendly, energetic 24-year-old Indian creator speaking natural conversational Hindi mixed smoothly with crisp English words, warm expressive Reels tone like talking to friends, with natural pauses";

const interaction = await ai.interactions.create({
  model: "gemini-3.8-flash-tts",
  input: [
    {
      type: "user_input",
      content: [
        {
          type: "text",
          text: textArg,
          annotations: [
            {
              type: "speech_metadata",
              style,
            },
          ],
        },
      ],
    },
  ],
  response_format: { type: "audio" },
  generation_config: {
    speech_config: [{ voice: voiceId }],
  },
});

if (!interaction?.output_audio?.data) {
  console.error("No audio returned from Gemini 3.8 TTS");
  process.exit(4);
}

fs.mkdirSync(path.dirname(path.resolve(outWav)), { recursive: true });
fs.writeFileSync(outWav, Buffer.from(interaction.output_audio.data, "base64"));
console.log(JSON.stringify({ ok: true, voice: voiceId, outWav }));
