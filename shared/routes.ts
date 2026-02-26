import { z } from "zod";
import { insertScriptSchema, scripts, scenes } from "./schema";

export const errorSchemas = {
  validation: z.object({
    message: z.string(),
    field: z.string().optional(),
  }),
  notFound: z.object({
    message: z.string(),
  }),
  internal: z.object({
    message: z.string(),
  }),
};

export const api = {
  scripts: {
    list: {
      method: "GET" as const,
      path: "/api/scripts" as const,
      responses: {
        200: z.array(z.custom<typeof scripts.$inferSelect>()),
      },
    },
    get: {
      method: "GET" as const,
      path: "/api/scripts/:id" as const,
      responses: {
        200: z.custom<typeof scripts.$inferSelect>(),
        404: errorSchemas.notFound,
      },
    },
    create: {
      method: "POST" as const,
      path: "/api/scripts" as const,
      input: z.object({
        topic: z.string().min(1, "Topic is required"),
      }),
      responses: {
        201: z.custom<typeof scripts.$inferSelect>(),
        400: errorSchemas.validation,
        500: errorSchemas.internal,
      },
    },
    update: {
      method: "PATCH" as const,
      path: "/api/scripts/:id" as const,
      input: z.object({
        title: z.string().optional(),
        content: z.string().optional(),
        bgMusic: z.string().optional(),
      }),
      responses: {
        200: z.custom<typeof scripts.$inferSelect>(),
        404: errorSchemas.notFound,
        500: errorSchemas.internal,
      },
    },
    delete: {
      method: "DELETE" as const,
      path: "/api/scripts/:id" as const,
      responses: {
        204: z.void(),
        404: errorSchemas.notFound,
      },
    },
  },
  scenes: {
    list: {
      method: "GET" as const,
      path: "/api/scripts/:id/scenes" as const,
      responses: {
        200: z.array(z.custom<typeof scenes.$inferSelect>()),
      },
    },
    generate: {
      method: "POST" as const,
      path: "/api/scripts/:id/scenes/generate" as const,
      responses: {
        200: z.object({ message: z.string() }),
        404: errorSchemas.notFound,
        500: errorSchemas.internal,
      },
    },
  },
};

export function buildUrl(path: string, params?: Record<string, string | number>): string {
  let url = path;
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (url.includes(`:${key}`)) {
        url = url.replace(`:${key}`, String(value));
      }
    });
  }
  return url;
}

export type ScriptResponse = z.infer<typeof api.scripts.create.responses[201]>;
export type ScriptsListResponse = z.infer<typeof api.scripts.list.responses[200]>;
