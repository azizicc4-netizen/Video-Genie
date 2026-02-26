import type { Express } from "express";
import type { Server } from "http";
import { storage } from "./storage";
import { api } from "@shared/routes";
import { z } from "zod";
import OpenAI from "openai";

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
            content: "You are an expert YouTube short scriptwriter. Generate a high-retention, engaging 60-second video script based on the given topic. Include title, hook, body, and call to action. Return ONLY the script text."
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
            content: "You are a YouTube expert. Give a catchy 3-6 word title for a video about the user's topic. Do not include quotes."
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

      res.write(`data: ${JSON.stringify({ type: "status", message: "Analyzing script and creating scene breakdown..." })}\n\n`);

      const sceneBreakdown = await openai.chat.completions.create({
        model: "gpt-5.2",
        messages: [
          {
            role: "system",
            content: `You are an expert storyboard artist for YouTube shorts. Break down a video script into 4-6 visual scenes. For each scene, provide:
1. A vivid, detailed image description (for AI image generation) - describe the visual composition, colors, mood, style. Use a cinematic, high quality style.
2. A short text overlay (1-2 lines max) that appears on screen during this scene.

Return ONLY valid JSON array with objects having "imagePrompt" and "textOverlay" fields. Example:
[{"imagePrompt": "A dramatic close-up of a steaming cup of coffee on a wooden desk, warm golden morning light streaming through window, photorealistic, cinematic, 9:16 vertical format", "textOverlay": "Your morning coffee might be sabotaging your energy..."}]`
          },
          {
            role: "user",
            content: `Break this YouTube short script into visual scenes:\n\n${script.content}`
          }
        ],
        max_completion_tokens: 8192,
      });

      let scenesData: Array<{ imagePrompt: string; textOverlay: string }> = [];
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

      res.write(`data: ${JSON.stringify({ type: "status", message: `Creating ${scenesData.length} scene images...`, totalScenes: scenesData.length })}\n\n`);

      for (let i = 0; i < scenesData.length; i++) {
        const scene = scenesData[i];
        res.write(`data: ${JSON.stringify({ type: "progress", current: i + 1, total: scenesData.length, message: `Generating scene ${i + 1} of ${scenesData.length}...` })}\n\n`);

        try {
          const imageResponse = await openai.images.generate({
            model: "gpt-image-1",
            prompt: `${scene.imagePrompt}. Style: cinematic, vibrant, vertical 9:16 YouTube Shorts format, high quality, professional lighting`,
            size: "1024x1024",
          });

          const imageBase64 = imageResponse.data[0]?.b64_json || "";

          const savedScene = await storage.createScene({
            scriptId,
            sceneNumber: i + 1,
            description: scene.imagePrompt,
            textOverlay: scene.textOverlay,
            imageData: imageBase64,
          });

          res.write(`data: ${JSON.stringify({ type: "scene_complete", sceneNumber: i + 1, scene: { id: savedScene.id, sceneNumber: savedScene.sceneNumber, textOverlay: savedScene.textOverlay } })}\n\n`);
        } catch (imgErr) {
          console.error(`Failed to generate image for scene ${i + 1}:`, imgErr);
          res.write(`data: ${JSON.stringify({ type: "scene_error", sceneNumber: i + 1, message: `Failed to generate image for scene ${i + 1}` })}\n\n`);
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
          title: "10 CSS Tricks You Didn't Know",
          topic: "CSS Tips",
          content: "Hook: Stop writing CSS the hard way! Here are 10 tricks that will save you hours.\n\nBody: Did you know you can use aspect-ratio instead of padding hacks? Or that gap works with flexbox too? [Show examples of each trick rapidly].\n\nCTA: Subscribe for more web development tips every day!"
        });
        await storage.createScript({
          title: "How to Build a Startup in 24 Hours",
          topic: "Startup advice",
          content: "Hook: I built a profitable startup in 24 hours, and you can too.\n\nBody: First, find a problem on Reddit. Second, build a landing page with a waitlist. Third, share it everywhere. Only build the product if people sign up.\n\nCTA: Link in bio for the exact tools I use."
        });
      }
    } catch (error) {
      console.error("Failed to seed database:", error);
    }
  }

  seedDatabase();

  return httpServer;
}
