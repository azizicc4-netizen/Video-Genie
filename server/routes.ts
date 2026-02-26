import type { Express } from "express";
import type { Server } from "http";
import { storage } from "./storage";
import { api } from "@shared/routes";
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
            content: `You are an expert YouTube Shorts scriptwriter specializing in dramatic "What Happens If" scenarios. Write a gripping 45-60 second video script that:
- Opens with a shocking hook question that immediately grabs attention
- Builds tension with escalating consequences and dramatic details
- Uses vivid, cinematic language that paints mental images
- Includes surprising facts or scientific details
- Ends with a mind-blowing conclusion or twist
- Tone: dramatic narrator voice, like a documentary thriller
Return ONLY the raw narration script text — no stage directions, no labels, no formatting.`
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
            content: "You are a YouTube expert specializing in viral 'What If' content. Give a catchy, dramatic 3-7 word title. Make it punchy and curiosity-driven. Do not include quotes."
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
            content: `You are an expert cinematic storyboard artist for dramatic YouTube Shorts in the "What Happens If" genre. Break down a narration script into 5-8 cinematic scenes for a visually stunning vertical video.

For each scene, provide:
1. "imagePrompt" — An extremely detailed, cinematic image description for AI image generation. Include: dramatic lighting, camera angle, atmosphere, colors, mood. Think Hollywood disaster movie / documentary cinematography. Every image should feel like a frame from a big-budget production. Always specify "vertical 9:16 aspect ratio".
2. "textOverlay" — A short, punchy 3-8 word text that appears on screen (dramatic, attention-grabbing, use caps for emphasis)
3. "narration" — The exact narration text to be spoken during this scene (split the full script evenly across scenes)

The narration field must contain the ACTUAL words from the script distributed across scenes. Together, all narration fields should cover the entire script.

Return ONLY valid JSON array. Example:
[{"imagePrompt": "Hyper-realistic aerial view of Earth from space showing a massive asteroid approaching, dramatic rim lighting, deep space background with stars, volumetric clouds visible on Earth's surface, cinematic NASA-style photography, vertical 9:16 aspect ratio", "textOverlay": "WHAT IF it hits tomorrow?", "narration": "What if a massive asteroid was heading straight for Earth right now?"}]`
          },
          {
            role: "user",
            content: `Break this script into cinematic scenes with narration:\n\n${script.content}`
          }
        ],
        max_completion_tokens: 8192,
      });

      let scenesData: Array<{ imagePrompt: string; textOverlay: string; narration: string }> = [];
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
      res.write(`data: ${JSON.stringify({ type: "status", message: `Creating ${scenesData.length} cinematic scenes with narration...`, totalScenes: scenesData.length })}\n\n`);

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
              "onyx",
              "mp3"
            );
            audioBase64 = audioBuffer.toString("base64");
          } catch (audioErr) {
            console.error(`Failed to generate audio for scene ${i + 1}:`, audioErr);
          }

          const savedScene = await storage.createScene({
            scriptId,
            sceneNumber: i + 1,
            description: scene.imagePrompt,
            textOverlay: scene.textOverlay,
            narrationText: scene.narration,
            imageData: imageBase64,
            audioData: audioBase64,
          });

          res.write(`data: ${JSON.stringify({ type: "scene_complete", sceneNumber: i + 1, scene: { id: savedScene.id, sceneNumber: savedScene.sceneNumber, textOverlay: savedScene.textOverlay, hasAudio: !!audioBase64 } })}\n\n`);
        } catch (imgErr) {
          console.error(`Failed to generate scene ${i + 1}:`, imgErr);
          res.write(`data: ${JSON.stringify({ type: "scene_error", sceneNumber: i + 1, message: `Failed to generate scene ${i + 1}` })}\n\n`);
        }
      }

      res.write(`data: ${JSON.stringify({ type: "done", message: "All scenes generated with narration!" })}\n\n`);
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
          content: "What if the Earth just... stopped spinning? Right now. In this very moment. Everything not bolted to the ground would keep moving at a thousand miles per hour. The oceans would surge across continents in massive tsunamis hundreds of feet tall. The atmosphere itself would become a hypersonic wind, stripping the surface clean. One side of the planet would be locked in eternal scorching daylight, while the other freezes in permanent darkness. The magnetic field would collapse, leaving us exposed to deadly solar radiation. Within weeks, all life on Earth would be gone. The simple rotation we never think about... is the only thing keeping us alive."
        });
        await storage.createScript({
          title: "What If You Fell Into a Black Hole",
          topic: "What happens if you fall into a black hole",
          content: "Imagine you're falling into a black hole. At first, nothing seems wrong. You're floating, weightless, drifting toward the darkness. But something horrifying is already happening. The gravity at your feet is pulling millions of times harder than at your head. Your body begins to stretch like spaghetti — scientists literally call this spaghettification. Time itself warps around you. To an observer watching from a safe distance, you appear to freeze at the edge, your image slowly fading to red, then disappearing forever. But from your perspective, you cross the event horizon in an instant. There is no going back. Light cannot escape. Information cannot escape. You cannot escape. And at the center, the singularity, physics itself breaks down. Everything you are is crushed into an infinitely small point."
        });
      }
    } catch (error) {
      console.error("Failed to seed database:", error);
    }
  }

  seedDatabase();

  return httpServer;
}
