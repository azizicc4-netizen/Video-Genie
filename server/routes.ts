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
            content: `You are a top-tier YouTube Shorts and TikTok scriptwriter who creates VIRAL "What Happens If" content.

WRITING RULES:
- Use SIMPLE, everyday words. Write at a middle school reading level. No complex vocabulary.
- Short punchy sentences. 5-12 words per sentence max.
- Sound EXCITED and CURIOUS — like you're genuinely amazed by what you're about to tell people.
- Use rhetorical questions to keep viewers hooked: "But wait... what happens next?"
- Create PATTERN INTERRUPTS every 5-8 seconds to reset attention.

VIRAL STRUCTURE (optimized for TikTok/Shorts algorithm):
1. HOOK (0-3 seconds): Start with the most shocking part. Make them NEED to keep watching.
2. BUILD-UP (3-20 seconds): Escalate with "and it gets worse..." or "but here's the crazy part..."
3. CLIMAX (20-40 seconds): The most mind-blowing facts and consequences.
4. TWIST/PAYOFF (40-55 seconds): Something unexpected they didn't see coming.
5. LOOP HOOK (last 3 seconds): End with something that makes them want to rewatch or comment.

RETENTION TRICKS:
- Never say "in this video" — just START with the content.
- Use "you" language: "Imagine YOU are standing there when..."
- Add emotional triggers: fear, curiosity, amazement.
- End sentences mid-thought at scene transitions to create curiosity gaps.

Return ONLY the raw narration text. No labels, no timestamps, no formatting.`
          },
          {
            role: "user",
            content: `Topic: ${input.topic}`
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
            content: "Create a viral YouTube Shorts / TikTok title. Make it 3-7 words, use curiosity and drama. No quotes. Examples: 'What If You Stopped Sleeping', 'Earth Without The Moon'. Make people NEED to click."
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
            content: `You are a viral TikTok/YouTube Shorts storyboard artist for "What Happens If" content.

Break the narration into 5-8 cinematic scenes optimized for MAXIMUM RETENTION on short-form video.

For each scene provide:
1. "imagePrompt" — Ultra-detailed cinematic image description. Think Hollywood blockbuster frames. Include: dramatic lighting, specific camera angle (close-up, aerial, wide shot), vivid colors, atmosphere, emotion. Always specify "vertical 9:16 aspect ratio". Make each image feel like a movie poster.

2. "textOverlay" — TikTok-style bold text, 2-5 words ONLY. Use CAPS for emphasis. These appear as centered subtitles. Keep them short and punchy. Examples: "IT GETS WORSE", "But then...", "YOU WON'T BELIEVE THIS"

3. "narration" — The exact words spoken during this scene. Distribute the ENTIRE script across scenes evenly. Use simple, everyday words.

4. "subtitleChunks" — Break the narration into short phrase chunks (3-6 words each) for animated subtitles. Each chunk appears one at a time, TikTok style. Example: ["What if the sun", "just disappeared", "right now?"]

PACING RULES:
- Scene 1: HOOK — most shocking visual + question (2-3 seconds of narration)
- Scenes 2-3: BUILD — escalating consequences (5-7 seconds each)
- Scenes 4-6: CLIMAX — most dramatic visuals (5-7 seconds each)
- Last scene: TWIST + LOOP — surprising conclusion that makes viewers rewatch

Return ONLY valid JSON array.`
          },
          {
            role: "user",
            content: `Break this into cinematic scenes with subtitles:\n\n${script.content}`
          }
        ],
        max_completion_tokens: 8192,
      });

      let scenesData: Array<{ imagePrompt: string; textOverlay: string; narration: string; subtitleChunks?: string[] }> = [];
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
            prompt: `${scene.imagePrompt}. Style: ultra-cinematic, dramatic lighting, Hollywood production quality, photorealistic, moody atmosphere, vertical 9:16 YouTube Shorts format, 4K quality`,
            size: "1024x1536",
          });

          const imageBase64 = imageResponse.data[0]?.b64_json || "";

          res.write(`data: ${JSON.stringify({ type: "progress", current: i * 2 + 2, total: totalSteps, message: `Generating scene ${i + 1} narration...` })}\n\n`);

          let audioBase64 = "";
          try {
            const audioBuffer = await textToSpeech(
              scene.narration,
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
          content: "What if the Earth just stopped spinning? Right now. This very second. Everything not attached to the ground keeps moving. At a thousand miles per hour. The oceans surge across entire continents. Walls of water hundreds of feet tall. The air itself becomes a weapon. A hypersonic wind strips everything clean. But here's the scary part. One side of Earth gets locked in permanent sunlight. The other side? Frozen darkness. Forever. The magnetic field collapses. Solar radiation pours in. Nothing survives. That simple spin you never even think about? It's the only thing keeping you alive right now.",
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
