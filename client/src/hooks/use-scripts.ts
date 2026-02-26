import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, buildUrl } from "@shared/routes";
import { z } from "zod";
import type { Scene } from "@shared/schema";

export function useScripts() {
  return useQuery({
    queryKey: [api.scripts.list.path],
    queryFn: async () => {
      const res = await fetch(api.scripts.list.path, { credentials: "include" });
      if (!res.ok) throw new Error("Failed to fetch scripts");
      return api.scripts.list.responses[200].parse(await res.json());
    },
  });
}

export function useScript(id: number | null) {
  return useQuery({
    queryKey: [api.scripts.get.path, id],
    queryFn: async () => {
      if (!id) return null;
      const url = buildUrl(api.scripts.get.path, { id });
      const res = await fetch(url, { credentials: "include" });

      if (res.status === 404) return null;
      if (!res.ok) throw new Error("Failed to fetch script");

      return api.scripts.get.responses[200].parse(await res.json());
    },
    enabled: id !== null,
  });
}

export function useScenes(scriptId: number | null) {
  return useQuery<Scene[]>({
    queryKey: ["/api/scripts", scriptId, "scenes"],
    queryFn: async () => {
      if (!scriptId) return [];
      const url = buildUrl(api.scenes.list.path, { id: scriptId });
      const res = await fetch(url, { credentials: "include" });
      if (!res.ok) throw new Error("Failed to fetch scenes");
      return res.json();
    },
    enabled: scriptId !== null,
  });
}

export function useCreateScript() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: z.infer<typeof api.scripts.create.input>) => {
      const validated = api.scripts.create.input.parse(data);
      const res = await fetch(api.scripts.create.path, {
        method: api.scripts.create.method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validated),
        credentials: "include",
      });

      if (!res.ok) {
        if (res.status === 400) {
          const err = api.scripts.create.responses[400].parse(await res.json());
          throw new Error(err.message || "Validation failed");
        }
        throw new Error("Failed to create script");
      }

      return api.scripts.create.responses[201].parse(await res.json());
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.scripts.list.path] });
    },
  });
}

export function useUpdateScript() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ id, data }: { id: number; data: z.infer<typeof api.scripts.update.input> }) => {
      const url = buildUrl(api.scripts.update.path, { id });
      const res = await fetch(url, {
        method: api.scripts.update.method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
        credentials: "include",
      });

      if (res.status === 404) throw new Error("Script not found");
      if (!res.ok) throw new Error("Failed to update script");
      return res.json();
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: [api.scripts.list.path] });
      queryClient.invalidateQueries({ queryKey: [api.scripts.get.path, variables.id] });
    },
  });
}

export function useDeleteScript() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: number) => {
      const url = buildUrl(api.scripts.delete.path, { id });
      const res = await fetch(url, {
        method: api.scripts.delete.method,
        credentials: "include",
      });

      if (res.status === 404) throw new Error("Script not found");
      if (!res.ok) throw new Error("Failed to delete script");
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [api.scripts.list.path] });
    },
  });
}
