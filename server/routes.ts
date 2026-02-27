import type { Express } from "express";
import type { Server } from "http";
import { storage } from "./storage";
import { api } from "@shared/routes";
import { updateScriptSchema } from "@shared/schema";
import { z } from "zod";
import OpenAI from "openai";
import { textToSpeech } from "./replit_integrations/audio/client";

const openai = new OpenAI({
  apiKey: process.env.AI_INTEGRATIONS_OPENAI_API_KEY,
  baseURL: process.env.AI_INTEGRATIONS_OPENAI_BASE_URL,
});

export async function registerRoutes(
  httpServer: Server,
  app: Express
): Promise<Server> {
  app.get(api.scripts.list.path, async (req, res) => {
    const allScripts = await storage.getScripts();
    res.json(allScripts);
  });

  app.get(api.scripts.get.path, async (req, res) => {
    const script = await storage.getScript(Number(req.params.id));
    if (!script) {
      return res.status(404).json({ message: "Script not found" });
    }
    res.json(script);
  });

  app.post(api.scripts.create.path, async (req, res) => {
    try {
      const input = api.scripts.create.input.parse(req.body);

      const response = await openai.chat.completions.create({
        model: "gpt-5.2",
        messages: [
          {
            role: "system",
            content: `You are the #1 YouTube Shorts and TikTok scriptwriter. You create VIRAL "What Happens If" content that gets millions of views.

VOICE & TONE:
- Sound genuinely AMAZED and CURIOUS — like you can't believe what you're about to share.
- Use dramatic pauses with "..." to create tension.
- Vary your energy: whisper for scary parts, build excitement for reveals.
- Talk directly to the viewer: "YOU", "imagine YOU", "picture this".

VOCABULARY RULES:
- 5th grade reading level. Zero jargon.
- Short punchy sentences. 5-10 words max per sentence.
- Replace complex words: "catastrophic" → "terrible", "subsequently" → "then", "approximately" → "about".
- Use sensory language: "the ground SHAKES", "you can FEEL the heat", "the sky turns BLOOD RED".

VIRAL STRUCTURE (optimized for TikTok/Shorts algorithm):
1. HOOK (0-3 seconds): Start with the most shocking, visual part. No introduction. No "what if". Just DROP them into the action. Example: "The ground splits open. Buildings collapse like dominoes."
2. CONTEXT (3-8 seconds): NOW tell them what's happening. "This is what happens if [topic]."
3. BUILD-UP (8-25 seconds): Escalate with "and it gets worse..." or "but here's the crazy part..." Each fact more shocking than the last.
4. CLIMAX (25-45 seconds): The most mind-blowing consequences. Peak emotional intensity.
5. TWIST (45-55 seconds): Something unexpected they NEVER saw coming. Flip their expectation.
6. LOOP HOOK (last 2-3 seconds): End with an open question or shocking statement that makes them REWATCH or COMMENT. Never say "like and subscribe."

RETENTION TRICKS:
- Never say "in this video" — just START.
- Create CURIOSITY GAPS: "But the worst part? That's not even the scariest thing."
- Use PATTERN INTERRUPTS: change topic direction every 5-8 seconds.
- End sentences mid-thought at scene transitions.
- Use numbers and specifics: "in just 7 seconds" not "very quickly."

OUTPUT: Return ONLY the raw narration text. No labels, no timestamps, no scene markers, no formatting. Just the words that will be spoken.`
          },
          {
            role: "user",
            content: `Write a viral 45-60 second narration for: ${input.topic}`
          }
        ],
        max_completion_tokens: 8192,
      });

      const content = response.choices[0]?.message?.content || "Could not generate script.";

      const titleResponse = await openai.chat.completions.create({
        model: "gpt-5.2",
        messages: [
          {
            role: "system",
            content: "Create a viral YouTube Shorts / TikTok title. Make it 3-7 words. Use curiosity and drama. No quotes or punctuation except '?'. Examples: 'What If You Stopped Sleeping', 'Earth Without The Moon', 'Don't Look At The Sun'. Make people NEED to click."
          },
          {
            role: "user",
            content: input.topic
          }
        ],
      });
      const title = titleResponse.choices[0]?.message?.content?.replace(/["']/g, '') || input.topic;

      const script = await storage.createScript({
        topic: input.topic,
        title,
        content,
        bgMusic: "dramatic",
      });

      res.status(201).json(script);
    } catch (err) {
      console.error(err);
      if (err instanceof z.ZodError) {
        return res.status(400).json({
          message: err.errors[0].message,
          field: err.errors[0].path.join('.'),
        });
      }
      res.status(500).json({ message: "Failed to generate script" });
    }
  });

  app.patch(api.scripts.update.path, async (req, res) => {
    try {
      const id = Number(req.params.id);
      const data = updateScriptSchema.parse(req.body);
      const updated = await storage.updateScript(id, data);
      if (!updated) {
        return res.status(404).json({ message: "Script not found" });
      }
      res.json(updated);
    } catch (err) {
      if (err instanceof z.ZodError) {
        return res.status(400).json({ message: err.errors[0].message });
      }
      res.status(500).json({ message: "Failed to update script" });
    }
  });

  app.delete(api.scripts.delete.path, async (req, res) => {
    try {
      await storage.deleteScript(Number(req.params.id));
      res.status(204).send();
    } catch (err) {
      res.status(500).json({ message: "Failed to delete script" });
    }
  });

  app.get(api.scenes.list.path, async (req, res) => {
    const scriptId = Number(req.params.id);
    const scriptScenes = await storage.getScenesByScript(scriptId);
    res.json(scriptScenes);
  });

  app.post(api.scenes.generate.path, async (req, res) => {
    try {
      const scriptId = Number(req.params.id);
      const script = await storage.getScript(scriptId);
      if (!script) {
        return res.status(404).json({ message: "Script not found" });
      }

      res.setHeader("Content-Type", "text/event-stream");
      res.setHeader("Cache-Control", "no-cache");
      res.setHeader("Connection", "keep-alive");

      res.write(`data: ${JSON.stringify({ type: "status", message: "Breaking down script into cinematic scenes..." })}\n\n`);

      const sceneBreakdown = await openai.chat.completions.create({
        model: "gpt-5.2",
        messages: [
          {
            role: "system",
            content: `You are a Hollywood storyboard artist creating visuals for viral TikTok/YouTube Shorts "What Happens If" content.

Break the narration into 6-8 cinematic scenes with DYNAMIC PACING for maximum retention.

For each scene provide:

1. "imagePrompt" — Create a CINEMATIC MASTERPIECE description. Be extremely specific about:
   - CAMERA: "extreme close-up", "drone aerial shot", "Dutch angle", "low-angle hero shot", "bird's eye view", "tracking shot perspective", "macro lens detail"
   - LIGHTING: "golden hour rim lighting", "volumetric god rays through dust", "neon-lit cyberpunk glow", "chiaroscuro dramatic shadows", "bioluminescent glow", "lightning flash illumination"
   - COLOR GRADING: "teal and orange color grade", "desaturated cold blue tones", "warm amber highlights with deep shadows", "high contrast noir"
   - DEPTH: "shallow depth of field with bokeh", "tilt-shift miniature effect", "vast depth with atmospheric haze"
   - EMOTION: describe the feeling — terror, awe, wonder, dread, hope
   - COMPOSITION: "rule of thirds", "leading lines toward horizon", "symmetrical framing", "negative space for drama"
   - Always end with "photorealistic, 8K quality, vertical 9:16 aspect ratio"

2. "textOverlay" — Viral TikTok-style bold text overlay, 2-5 words ONLY. Use ALL CAPS for emphasis. These appear at the top of screen. Examples: "IT GETS WORSE", "But then...", "YOU WON'T BELIEVE THIS", "Wait for it...", "THE SCARY PART"

3. "narration" — The exact spoken words for this scene. Distribute the ENTIRE script across scenes.

4. "subtitleChunks" — Break narration into short phrases (2-5 words each) for word-by-word animated subtitles. Each chunk appears one at a time, TikTok style. Make chunks natural speech breaks. Example: ["The ground", "splits open", "Buildings collapse", "like dominoes"]

5. "pacingType" — One of: "hook" | "build" | "climax" | "twist" | "loop"
   This controls scene duration:
   - "hook": 2-3 seconds of narration (SHORT, punchy, immediate)
   - "build": 5-7 seconds (escalating tension)
   - "climax": 6-8 seconds (peak drama, most detail)
   - "twist": 4-6 seconds (unexpected reveal)
   - "loop": 2-3 seconds (makes viewer rewatch)

SCENE FLOW:
- Scene 1: MUST be "hook" — most shocking visual, shortest narration
- Scenes 2-3: "build" — escalating consequences
- Scenes 4-6: "climax" — most dramatic visuals, longest narration
- Scene 7: "twist" — unexpected turn
- Last scene: "loop" — open question or callback to hook

IMAGE STYLE CONSISTENCY:
- Maintain consistent color grading across all scenes
- Each scene should feel like it's from the same movie
- Alternate between wide establishing shots and intimate close-ups
- Scene 1 should be the most visually STRIKING (this is the thumbnail)

Return ONLY valid JSON array.`
          },
          {
            role: "user",
            content: `Create cinematic storyboard for this narration:\n\n${script.content}`
          }
        ],
        max_completion_tokens: 8192,
      });

      let scenesData: Array<{ imagePrompt: string; textOverlay: string; narration: string; subtitleChunks?: string[]; pacingType?: string }> = [];
      try {
        const rawContent = sceneBreakdown.choices[0]?.message?.content || "[]";
        const jsonMatch = rawContent.match(/\[[\s\S]*\]/);
        scenesData = JSON.parse(jsonMatch ? jsonMatch[0] : rawContent);
      } catch (parseErr) {
        console.error("Failed to parse scene breakdown:", parseErr);
        res.write(`data: ${JSON.stringify({ type: "error", message: "Failed to break down script into scenes" })}\n\n`);
        res.end();
        return;
      }

      await storage.deleteScenesByScript(scriptId);

      const totalSteps = scenesData.length * 2;
      res.write(`data: ${JSON.stringify({ type: "status", message: `Creating ${scenesData.length} cinematic scenes...`, totalScenes: scenesData.length })}\n\n`);

      for (let i = 0; i < scenesData.length; i++) {
        const scene = scenesData[i];

        res.write(`data: ${JSON.stringify({ type: "progress", current: i * 2 + 1, total: totalSteps, message: `Generating scene ${i + 1} image...` })}\n\n`);

        try {
          const imageResponse = await openai.images.generate({
            model: "gpt-image-1",
            prompt: `${scene.imagePrompt}. Photorealistic cinematic still frame, dramatic volumetric lighting, film grain texture, shallow depth of field, Hollywood blockbuster production quality, moody atmospheric haze, vertical 9:16 format, 8K resolution quality, color graded like a Christopher Nolan film`,
            size: "1024x1536",
          });

          const imageBase64 = imageResponse.data[0]?.b64_json || "";

          res.write(`data: ${JSON.stringify({ type: "progress", current: i * 2 + 2, total: totalSteps, message: `Generating scene ${i + 1} narration...` })}\n\n`);

          const narrationWithDirection = addVoiceDirection(scene.narration, scene.pacingType || "build");

          let audioBase64 = "";
          try {
            const audioBuffer = await textToSpeech(
              narrationWithDirection,
              "nova",
              "mp3"
            );
            audioBase64 = audioBuffer.toString("base64");
          } catch (audioErr) {
            console.error(`Failed to generate audio for scene ${i + 1}:`, audioErr);
          }

          const subtitleData = scene.subtitleChunks ? JSON.stringify(scene.subtitleChunks) : "";
          const narrationWithSubs = subtitleData
            ? `${scene.narration}\n---SUBS---\n${subtitleData}`
            : scene.narration;

          const savedScene = await storage.createScene({
            scriptId,
            sceneNumber: i + 1,
            description: scene.imagePrompt,
            textOverlay: scene.textOverlay,
            narrationText: narrationWithSubs,
            imageData: imageBase64,
            audioData: audioBase64,
          });

          res.write(`data: ${JSON.stringify({ type: "scene_complete", sceneNumber: i + 1, scene: { id: savedScene.id, sceneNumber: savedScene.sceneNumber, textOverlay: savedScene.textOverlay, hasAudio: !!audioBase64 } })}\n\n`);
        } catch (imgErr) {
          console.error(`Failed to generate scene ${i + 1}:`, imgErr);
          res.write(`data: ${JSON.stringify({ type: "scene_error", sceneNumber: i + 1, message: `Failed to generate scene ${i + 1}` })}\n\n`);
        }
      }

      res.write(`data: ${JSON.stringify({ type: "done", message: "All scenes generated!" })}\n\n`);
      res.end();
    } catch (err) {
      console.error("Scene generation error:", err);
      if (res.headersSent) {
        res.write(`data: ${JSON.stringify({ type: "error", message: "Failed to generate scenes" })}\n\n`);
        res.end();
      } else {
        res.status(500).json({ message: "Failed to generate scenes" });
      }
    }
  });

  async function seedDatabase() {
    try {
      const existingItems = await storage.getScripts();
      if (existingItems.length === 0) {
        await storage.createScript({
          title: "What If Earth Stopped Spinning",
          topic: "What happens if the Earth suddenly stopped rotating",
          content: "The ground shakes. Buildings lean. Every ocean on Earth surges forward at a thousand miles per hour. This is what happens if the Earth... just stopped spinning. Right now. This very second. Everything not bolted down keeps moving. The air itself becomes a weapon. A hypersonic wind strips everything clean. But here's the scary part. One side of Earth gets locked in permanent sunlight. Temperatures hit 150 degrees. The other side? Frozen darkness. Forever. The magnetic field collapses. Solar radiation pours in. Nothing survives outdoors. That simple spin you never even think about? It's the only thing keeping you alive... right now.",
          bgMusic: "dramatic",
        });
      }
    } catch (error) {
      console.error("Failed to seed database:", error);
    }
  }

  seedDatabase();

  return httpServer;
}

function addVoiceDirection(narration: string, pacingType: string): string {
  switch (pacingType) {
    case "hook":
      return `[Speaking with intense energy and urgency, like breaking news] ${narration}`;
    case "build":
      return `[Speaking with growing excitement and curiosity, building tension with each sentence, slightly faster pace] ${narration}`;
    case "climax":
      return `[Speaking with peak dramatic intensity, emphasizing key words strongly, voice full of awe and amazement] ${narration}`;
    case "twist":
      return `[Speaking with a dramatic pause at the start, then revealing with genuine surprise and wonder, slower pace] ${narration}`;
    case "loop":
      return `[Speaking with a mysterious, thought-provoking tone that lingers, trailing off slightly at the end] ${narration}`;
    default:
      return `[Speaking with excitement and curiosity, like a passionate storyteller] ${narration}`;
  }
}
