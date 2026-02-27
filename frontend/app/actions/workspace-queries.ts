"use server"

import { auth } from "@clerk/nextjs/server"

import { createSupabaseServiceRoleClient } from "@/lib/supabase/server"

export type WorkspaceInfo = {
    id: string
    name: string
    slug: string
}

/**
 * Fetch the active workspace for the current Clerk user.
 * Returns the first workspace where the user is a member.
 */
export async function getActiveWorkspace(): Promise<WorkspaceInfo | null> {
    const { userId } = await auth()
    if (!userId) return null

    const supabase = createSupabaseServiceRoleClient()

    // Resolve internal user ID from Clerk ID
    const { data: userRow } = await supabase
        .from("users")
        .select("id")
        .eq("clerk_user_id", userId)
        .maybeSingle()

    if (!userRow?.id) return null

    // Get the first workspace the user belongs to
    const { data: membership } = await supabase
        .from("workspace_members")
        .select("workspace_id")
        .eq("user_id", userRow.id)
        .limit(1)
        .maybeSingle()

    if (!membership?.workspace_id) return null

    const { data: workspace } = await supabase
        .from("workspaces")
        .select("id, name, slug")
        .eq("id", membership.workspace_id)
        .single()

    if (!workspace) return null

    return {
        id: workspace.id,
        name: workspace.name,
        slug: workspace.slug,
    }
}
