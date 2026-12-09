import fs from "node:fs";
import path from "node:path";
import { GoogleGenAI } from "@google/genai";

/**
 * Gemini Omni 1.1 Flash (gemini-omni-1.1-flash) 9:16 Reel Background Video Generator
 * Based on AntiGem's gemini-omni-flash-api skill workflow, using @google/genai SDK.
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

const [, , outMp4, promptArg, durArg = "8", resArg = "720p"] = process.argv;
if (!outMp4 || !promptArg) {
  console.error("Usage: node omni_video.mjs <out.mp4> <prompt> [duration_3_to_10] [360p|720p|1080p]");
  process.exit(2);
}

const apiKey = loadApiKey();
if (!apiKey) {
  console.error("GEMINI_API_KEY not found");
  process.exit(3);
}

const durInt = Math.max(3, Math.min(10, parseInt(durArg, 10) || 8));
const duration = `${durInt}s`;
const ai = new GoogleGenAI({
  apiKey,
  httpOptions: { apiVersion: "v1beta", timeout: 300000 },
});

console.error(`[Omni 1.1 Flash] Generating ${duration} 9:16 (${resArg}) video...`);
const interaction = await ai.interactions.create({
  model: "gemini-omni-1.1-flash",
  input: [{ type: "text", text: promptArg }],
  response_format: {
    type: "video",
    delivery: "uri",
    aspect_ratio: "9:16",
    duration,
    resolution: resArg,
  },
});

const videoUri = interaction?.output_video?.uri;
if (!videoUri) {
  console.error("No output_video.uri returned from gemini-omni-1.1-flash");
  process.exit(4);
}

// Download video via Google Files endpoint / URI with API key header
const resp = await fetch(videoUri, {
  headers: { "x-goog-api-key": apiKey },
});
if (!resp.ok) {
  console.error(`Download failed: HTTP ${resp.status} ${resp.statusText}`);
  process.exit(5);
}

const buf = Buffer.from(await resp.arrayBuffer());
fs.mkdirSync(path.dirname(path.resolve(outMp4)), { recursive: true });
fs.writeFileSync(outMp4, buf);
console.log(JSON.stringify({ ok: true, outMp4, bytes: buf.length, duration, resolution: resArg }));
