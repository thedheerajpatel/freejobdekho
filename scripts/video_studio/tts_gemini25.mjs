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

function pcmToWav(pcmBuf, sampleRate = 24000, channels = 1, bitsPerSample = 16) {
  const byteRate = (sampleRate * channels * bitsPerSample) / 8;
  const blockAlign = (channels * bitsPerSample) / 8;
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + pcmBuf.length, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(channels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(byteRate, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(bitsPerSample, 34);
  header.write("data", 36);
  header.writeUInt32LE(pcmBuf.length, 40);
  return Buffer.concat([header, pcmBuf]);
}

const [, , outWav, textArg, voiceName = "Puck"] = process.argv;
if (!outWav || !textArg) {
  console.error("Usage: node tts_gemini25.mjs <out.wav> <text> [voiceName]");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  console.error("GEMINI_API_KEY missing");
  process.exit(3);
}

const ai = new GoogleGenAI({ apiKey, httpOptions: { apiVersion: "v1beta" } });

const res = await ai.models.generateContent({
  model: "gemini-2.5-flash-preview-tts",
  contents: [{ parts: [{ text: textArg }] }],
  config: {
    responseModalities: ["AUDIO"],
    speechConfig: {
      voiceConfig: {
        prebuiltVoiceConfig: { voiceName },
      },
    },
  },
});

const inline = res?.candidates?.[0]?.content?.parts?.[0]?.inlineData;
if (!inline?.data) {
  console.error("No audio returned from gemini-2.5-flash-preview-tts");
  process.exit(4);
}

const rawBuf = Buffer.from(inline.data, "base64");
const wavBuf = inline.mimeType?.includes("wav") ? rawBuf : pcmToWav(rawBuf, 24000, 1, 16);
fs.mkdirSync(path.dirname(path.resolve(outWav)), { recursive: true });
fs.writeFileSync(outWav, wavBuf);
console.log(JSON.stringify({ ok: true, model: "gemini-2.5-flash-preview-tts", voice: voiceName, bytes: wavBuf.length, outWav }));
