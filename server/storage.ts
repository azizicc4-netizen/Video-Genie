import { db } from "./db";
import { scripts, scenes, type InsertScript, type InsertScene, type ScriptResponse, type SceneResponse, type UpdateScript } from "@shared/schema";
import { eq, desc, asc } from "drizzle-orm";

export interface IStorage {
  getScripts(): Promise<ScriptResponse[]>;
  getScript(id: number): Promise<ScriptResponse | undefined>;
  createScript(script: InsertScript): Promise<ScriptResponse>;
  updateScript(id: number, data: UpdateScript): Promise<ScriptResponse | undefined>;
  deleteScript(id: number): Promise<void>;
  getScenesByScript(scriptId: number): Promise<SceneResponse[]>;
  createScene(scene: InsertScene): Promise<SceneResponse>;
  deleteScenesByScript(scriptId: number): Promise<void>;
}

export class DatabaseStorage implements IStorage {
  async getScripts(): Promise<ScriptResponse[]> {
    return await db.select().from(scripts).orderBy(desc(scripts.createdAt));
  }

  async getScript(id: number): Promise<ScriptResponse | undefined> {
    const [script] = await db.select().from(scripts).where(eq(scripts.id, id));
    return script;
  }

  async createScript(script: InsertScript): Promise<ScriptResponse> {
    const [created] = await db.insert(scripts).values(script).returning();
    return created;
  }

  async updateScript(id: number, data: UpdateScript): Promise<ScriptResponse | undefined> {
    const updateData: Record<string, string> = {};
    if (data.title !== undefined) updateData.title = data.title;
    if (data.content !== undefined) updateData.content = data.content;
    if (data.bgMusic !== undefined) updateData.bgMusic = data.bgMusic;

    if (Object.keys(updateData).length === 0) return this.getScript(id);

    const [updated] = await db.update(scripts).set(updateData).where(eq(scripts.id, id)).returning();
    return updated;
  }

  async deleteScript(id: number): Promise<void> {
    await db.delete(scenes).where(eq(scenes.scriptId, id));
    await db.delete(scripts).where(eq(scripts.id, id));
  }

  async getScenesByScript(scriptId: number): Promise<SceneResponse[]> {
    return await db.select().from(scenes).where(eq(scenes.scriptId, scriptId)).orderBy(asc(scenes.sceneNumber));
  }

  async createScene(scene: InsertScene): Promise<SceneResponse> {
    const [created] = await db.insert(scenes).values(scene).returning();
    return created;
  }

  async deleteScenesByScript(scriptId: number): Promise<void> {
    await db.delete(scenes).where(eq(scenes.scriptId, scriptId));
  }
}

export const storage = new DatabaseStorage();
