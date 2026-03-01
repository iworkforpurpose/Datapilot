import { Webhook } from "svix"
import { headers } from "next/headers"
import { type WebhookEvent } from "@clerk/nextjs/server"

import { createSupabaseServiceRoleClient } from "@/lib/supabase/server"

export async function POST(req: Request) {
    // 1. Get the webhook secret from environment variables
    const WEBHOOK_SECRET = process.env.WEBHOOK_SECRET

    if (!WEBHOOK_SECRET) {
        console.error("Missing WEBHOOK_SECRET in environment.")
        return new Response("Error: Please add WEBHOOK_SECRET to .env or .env.local", {
            status: 500,
        })
    }

    // 2. Extract Svix headers for verification
    const headerPayload = await headers()
    const svix_id = headerPayload.get("svix-id")
    const svix_timestamp = headerPayload.get("svix-timestamp")
    const svix_signature = headerPayload.get("svix-signature")

    // If there are no Svix headers, error out
    if (!svix_id || !svix_timestamp || !svix_signature) {
        return new Response("Error: Missing Svix headers", {
            status: 400,
        })
    }

    // 3. Get the raw body
    const payload = await req.json()
    const body = JSON.stringify(payload)

    // 4. Verify the payload using Svix
    const wh = new Webhook(WEBHOOK_SECRET)
    let evt: WebhookEvent

    try {
        evt = wh.verify(body, {
            "svix-id": svix_id,
            "svix-timestamp": svix_timestamp,
            "svix-signature": svix_signature,
        }) as WebhookEvent
    } catch (err) {
        console.error("Error verifying webhook:", err)
        return new Response("Error: Verification failed", {
            status: 400,
        })
    }

    // 5. Handle the event
    const { type, data } = evt

    if (type === "user.created" || type === "user.updated") {
        const { id, email_addresses, first_name, last_name, image_url } = data

        const primaryEmail =
            email_addresses?.find((e) => e.id === data.primary_email_address_id)
                ?.email_address ||
            email_addresses?.[0]?.email_address ||
            "no-email@example.com"

        const fullName = `${first_name || ""} ${last_name || ""}`.trim()

        const supabase = createSupabaseServiceRoleClient()

        const userData = {
            clerk_user_id: id,
            email: primaryEmail,
            full_name: fullName || null,
            avatar_url: image_url || null,
            updated_at: new Date().toISOString(),
        }

        console.log("Attempting Supabase upsert with data:", userData)

        const { error } = await supabase
            .from("users")
            .upsert(userData, { onConflict: "clerk_user_id" })

        if (error) {
            console.error("Supabase upsert error:", error)
            return new Response("Error: Failed to sync user to database", {
                status: 500,
            })
        }

        console.log(`Synced user ${id} to database. Event: ${type}`)
    } else if (type === "user.deleted") {
        const { id } = data
        if (id) {
            const supabase = createSupabaseServiceRoleClient()
            const { error } = await supabase
                .from("users")
                .delete()
                .eq("clerk_user_id", id)

            if (error) {
                console.error("Supabase delete error:", error)
            } else {
                console.log(`Deleted user ${id} from database.`)
            }
        }
    }

    // 6. Return 200 OK
    return new Response("Webhook processed successfully", { status: 200 })
}
