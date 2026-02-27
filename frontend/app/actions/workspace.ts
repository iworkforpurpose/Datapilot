"use server"

import { auth } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"

import { createSupabaseServiceRoleClient } from "@/lib/supabase/server"

const DOMAIN_MODE_VALUES = ["commerce", "ad-tech"] as const
type DomainMode = (typeof DOMAIN_MODE_VALUES)[number]

export type CreateWorkspaceState = {
  error: string | null
}

export const initialCreateWorkspaceState: CreateWorkspaceState = {
  error: null,
}

function slugifyBrandName(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
}

function isDomainMode(value: string): value is DomainMode {
  return DOMAIN_MODE_VALUES.includes(value as DomainMode)
}

export async function createWorkspaceAction(
  _prevState: CreateWorkspaceState,
  formData: FormData,
): Promise<CreateWorkspaceState> {
  const { userId } = await auth()

  if (!userId) {
    return { error: "Please sign in before creating a workspace." }
  }

  const clerkUserId = formData.get("clerk_user_id")
  const brandNameInput = formData.get("brand_name")
  const domainModeInput = formData.get("domain_mode")

  if (typeof clerkUserId !== "string" || clerkUserId.length === 0) {
    return { error: "Missing clerk_user_id in form submission." }
  }

  if (clerkUserId !== userId) {
    return { error: "Invalid session. Please refresh and try again." }
  }

  if (typeof brandNameInput !== "string") {
    return { error: "Brand name is required." }
  }

  if (typeof domainModeInput !== "string" || !isDomainMode(domainModeInput)) {
    return { error: "Please select a valid domain mode." }
  }

  const brandName = brandNameInput.trim()
  if (brandName.length < 2) {
    return { error: "Brand name must be at least 2 characters." }
  }
  if (brandName.length > 80) {
    return { error: "Brand name must be under 80 characters." }
  }

  const slugBase = slugifyBrandName(brandName)
  if (!slugBase) {
    return { error: "Use letters or numbers in your brand name." }
  }

  const supabase = createSupabaseServiceRoleClient()

  const { data: userRow, error: userError } = await supabase
    .from("users")
    .select("id")
    .eq("clerk_user_id", clerkUserId)
    .maybeSingle()

  if (userError) {
    return { error: `Unable to load user profile: ${userError.message}` }
  }

  if (!userRow || typeof userRow.id !== "string") {
    return {
      error:
        "No synced user record found. Ensure Clerk webhook user sync has completed.",
    }
  }

  let createdWorkspaceId: string | null = null
  let creationMessage: string | null = null

  for (let attempt = 0; attempt < 5; attempt += 1) {
    const slug =
      attempt === 0
        ? slugBase
        : `${slugBase}-${Math.floor(1000 + Math.random() * 9000)}`

    const { data: workspaceRow, error: workspaceError } = await supabase
      .from("workspaces")
      .insert({
        name: brandName,
        slug,
        created_by: userRow.id,
        domain_mode: domainModeInput,
      })
      .select("id")
      .single()

    if (!workspaceError && workspaceRow?.id) {
      createdWorkspaceId = workspaceRow.id
      break
    }

    if (workspaceError?.code !== "23505") {
      creationMessage = workspaceError?.message ?? "Failed to create workspace."
      break
    }
  }

  if (!createdWorkspaceId) {
    return {
      error:
        creationMessage ??
        "Could not generate a unique workspace slug. Try a slightly different brand name.",
    }
  }

  const { error: membershipError } = await supabase
    .from("workspace_members")
    .insert({
      workspace_id: createdWorkspaceId,
      user_id: userRow.id,
      role: "owner",
    })

  if (membershipError) {
    await supabase.from("workspaces").delete().eq("id", createdWorkspaceId)

    return {
      error: `Workspace membership creation failed: ${membershipError.message}`,
    }
  }

  redirect("/dashboard")
}
