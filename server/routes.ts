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
      
      // Auto-generate a title based on the topic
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

  // Seed data function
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

  // Run seeding on startup
  seedDatabase();

  return httpServer;
}
