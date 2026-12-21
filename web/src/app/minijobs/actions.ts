"use server";

import { createClient } from "@/lib/supabase/server";
import { revalidatePath } from "next/cache";

const STATUSES = ["new", "saved", "applied", "dismissed"];

export async function triggerMinijobSearch(): Promise<{ ok: true } | { ok: false; error: string }> {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) return { ok: false, error: "Not signed in." };

  const owner = process.env.GITHUB_REPO_OWNER!;
  const repo = process.env.GITHUB_REPO_NAME!;

  const response = await fetch(
    `https://api.github.com/repos/${owner}/${repo}/actions/workflows/minijobs.yml/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${process.env.GITHUB_PAT!}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main" }),
    },
  );

  if (!response.ok) {
    return { ok: false, error: `Failed to trigger (${response.status}): ${await response.text()}` };
  }
  return { ok: true };
}

export async function setMinijobStatus(id: string, status: string): Promise<void> {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user || !STATUSES.includes(status)) throw new Error("Not allowed.");

  const { error } = await supabase
    .from("minijobs")
    .update({ status })
    .eq("user_id", user.id)
    .eq("id", id);
  if (error) throw new Error(error.message);

  revalidatePath("/minijobs");
}
