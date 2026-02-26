import { pgTable, text, serial, integer, timestamp } from "drizzle-orm/pg-core";
import { createInsertSchema } from "drizzle-zod";
import { z } from "zod";

export const scripts = pgTable("scripts", {
  id: serial("id").primaryKey(),
  title: text("title").notNull(),
  topic: text("topic").notNull(),
  content: text("content").notNull(),
  createdAt: timestamp("created_at").defaultNow(),
});

export const scenes = pgTable("scenes", {
  id: serial("id").primaryKey(),
  scriptId: integer("script_id").notNull().references(() => scripts.id, { onDelete: "cascade" }),
  sceneNumber: integer("scene_number").notNull(),
  description: text("description").notNull(),
  textOverlay: text("text_overlay").notNull(),
  narrationText: text("narration_text").notNull().default(""),
  imageData: text("image_data").notNull(),
  audioData: text("audio_data").notNull().default(""),
  createdAt: timestamp("created_at").defaultNow(),
});

export const insertScriptSchema = createInsertSchema(scripts).omit({
  id: true,
  createdAt: true,
});

export const insertSceneSchema = createInsertSchema(scenes).omit({
  id: true,
  createdAt: true,
});

export type Script = typeof scripts.$inferSelect;
export type InsertScript = z.infer<typeof insertScriptSchema>;
export type Scene = typeof scenes.$inferSelect;
export type InsertScene = z.infer<typeof insertSceneSchema>;

export type CreateScriptRequest = InsertScript;
export type UpdateScriptRequest = Partial<InsertScript>;
export type ScriptResponse = Script;
export type ScriptsListResponse = Script[];
export type SceneResponse = Scene;
