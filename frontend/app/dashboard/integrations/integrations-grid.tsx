"use client"

import { IntegrationCard } from "@/components/integration-card"

type IntegrationsGridProps = {
    workspaceId: string
    apiBaseUrl: string
}

const PROVIDERS = ["shopify", "meta_ads", "ga4"] as const

export function IntegrationsGrid({
    workspaceId,
    apiBaseUrl,
}: IntegrationsGridProps) {
    return (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {PROVIDERS.map((provider) => (
                <IntegrationCard
                    key={provider}
                    provider={provider}
                    workspaceId={workspaceId}
                    apiBaseUrl={apiBaseUrl}
                />
            ))}
        </div>
    )
}
