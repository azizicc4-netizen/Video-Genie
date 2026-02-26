import { db } from "./db";
import { scripts, type InsertScript, type ScriptResponse } from "@shared/schema";
import { eq, desc } from "drizzle-orm";

export interface IStorage {
  getScripts(): Promise<ScriptResponse[]>;
  getScript(id: number): Promise<ScriptResponse | undefined>;
  createScript(script: InsertScript): Promise<ScriptResponse>;
  deleteScript(id: number): Promise<void>;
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

  async deleteScript(id: number): Promise<void> {
    await db.delete(scripts).where(eq(scripts.id, id));
  }
}

export const storage = new DatabaseStorage();
