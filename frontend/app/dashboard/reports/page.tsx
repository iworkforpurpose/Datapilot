import { auth } from "@clerk/nextjs/server"
import { UserButton } from "@clerk/nextjs"
import { redirect } from "next/navigation"

import { getActiveWorkspace } from "@/app/actions/workspace-queries"
import { ReportForm } from "./report-form"

export const dynamic = "force-dynamic"

export const metadata = {
    title: "Reports — DataPilot",
    description: "Generate and deliver executive performance reports.",
}

export default async function ReportsPage() {
    await auth.protect()

    const workspace = await getActiveWorkspace()

    if (!workspace) {
        redirect("/onboarding")
    }

    const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

    return (
        <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-8 px-6 py-16">
            {/* Header */}
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-3xl font-semibold tracking-tight">
                        Reports
                    </h1>
                    <p className="mt-1 text-sm text-muted-foreground">
                        Generate an executive performance deck for{" "}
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

            {/* Report Form */}
            <ReportForm
                workspaceId={workspace.id}
                apiBaseUrl={apiBaseUrl}
            />
        </main>
    )
}
