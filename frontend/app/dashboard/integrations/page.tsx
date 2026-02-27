import { auth } from "@clerk/nextjs/server"
import { UserButton } from "@clerk/nextjs"
import { redirect } from "next/navigation"

import { getActiveWorkspace } from "@/app/actions/workspace-queries"
import { IntegrationsGrid } from "./integrations-grid"

export const dynamic = "force-dynamic"

export const metadata = {
    title: "Integrations — DataPilot",
    description: "Connect your data sources to DataPilot.",
}

export default async function IntegrationsPage() {
    await auth.protect()

    const workspace = await getActiveWorkspace()

    if (!workspace) {
        redirect("/onboarding")
    }

    const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

    return (
        <main className="mx-auto flex min-h-screen w-full max-w-5xl flex-col gap-8 px-6 py-16">
            {/* Header */}
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-3xl font-semibold tracking-tight">
                        Integrations
                    </h1>
                    <p className="mt-1 text-sm text-muted-foreground">
                        Connect your data sources to start receiving automated reports for{" "}
                        <span className="font-medium text-foreground">
                            {workspace.name}
                        </span>
                        .
                    </p>
                </div>
                <UserButton afterSignOutUrl="/" />
            </div>

            {/* Separator */}
            <div className="h-px bg-border" />

            {/* Integration cards */}
            <IntegrationsGrid
                workspaceId={workspace.id}
                apiBaseUrl={apiBaseUrl}
            />

            {/* Helper text */}
            <div className="rounded-lg border border-dashed border-border bg-muted/30 px-4 py-3">
                <p className="text-sm text-muted-foreground">
                    <span className="font-medium text-foreground">How it works:</span>{" "}
                    Shopify and Meta Ads use OAuth — click Connect and authorize in the
                    provider's window. For GA4, upload your Google Cloud Service Account
                    JSON key file directly.
                </p>
            </div>
        </main>
    )
}
