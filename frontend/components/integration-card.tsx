"use client"

import { useRef, useState } from "react"
import {
    CheckCircle2,
    CloudUpload,
    ExternalLink,
    FileJson,
    Loader2,
    ShoppingBag,
    Megaphone,
    BarChart3,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import {
    Card,
    CardContent,
    CardDescription,
    CardFooter,
    CardHeader,
    CardTitle,
} from "@/components/ui/card"

// ─────────────────────── Types ─────────────────────────────────

type Provider = "shopify" | "meta_ads" | "ga4"
type ConnectionStatus = "disconnected" | "connecting" | "connected" | "error"

type IntegrationCardProps = {
    provider: Provider
    workspaceId: string
    apiBaseUrl: string
    initialStatus?: ConnectionStatus
}

// ─────────────────────── Provider metadata ─────────────────────

const PROVIDER_META: Record<
    Provider,
    {
        label: string
        description: string
        icon: React.ElementType
        gradient: string
        accentRing: string
        tagline: string
    }
> = {
    shopify: {
        label: "Shopify",
        description: "Pull orders, products, and customer data from your store.",
        icon: ShoppingBag,
        gradient: "from-emerald-500/10 to-green-500/5",
        accentRing: "ring-emerald-500/20 hover:ring-emerald-500/40",
        tagline: "Commerce",
    },
    meta_ads: {
        label: "Meta Ads",
        description: "Pull campaign performance, spend, ROAS, and conversions.",
        icon: Megaphone,
        gradient: "from-blue-500/10 to-cyan-500/5",
        accentRing: "ring-blue-500/20 hover:ring-blue-500/40",
        tagline: "Advertising",
    },
    ga4: {
        label: "Google Analytics 4",
        description: "Pull traffic, sessions, conversions, and revenue data.",
        icon: BarChart3,
        gradient: "from-amber-500/10 to-orange-500/5",
        accentRing: "ring-amber-500/20 hover:ring-amber-500/40",
        tagline: "Analytics",
    },
}

// ─────────────────────── Component ─────────────────────────────

export function IntegrationCard({
    provider,
    workspaceId,
    apiBaseUrl,
    initialStatus = "disconnected",
}: IntegrationCardProps) {
    const meta = PROVIDER_META[provider]
    const Icon = meta.icon

    const [status, setStatus] = useState<ConnectionStatus>(initialStatus)
    const [error, setError] = useState<string | null>(null)
    const [uploadedFile, setUploadedFile] = useState<string | null>(null)
    const fileInputRef = useRef<HTMLInputElement>(null)

    // ── OAuth connect (Shopify + Meta Ads) ──────────────────────

    function handleOAuthConnect() {
        setStatus("connecting")
        setError(null)

        const connectUrl = new URL(
            `/api/v1/integrations/${provider}/connect`,
            apiBaseUrl,
        )
        connectUrl.searchParams.set("workspace_id", workspaceId)

        window.location.href = connectUrl.toString()
    }

    // ── GA4 file upload ─────────────────────────────────────────

    async function handleGA4Upload(event: React.ChangeEvent<HTMLInputElement>) {
        const file = event.target.files?.[0]
        if (!file) return

        if (!file.name.endsWith(".json")) {
            setError("Please upload a JSON file.")
            return
        }

        setStatus("connecting")
        setError(null)

        try {
            const text = await file.text()
            const parsed = JSON.parse(text)

            // Validate required fields before sending to backend
            const required = ["project_id", "private_key", "client_email", "type"]
            const missing = required.filter((k) => !(k in parsed))
            if (missing.length > 0) {
                setError(`Missing fields in JSON: ${missing.join(", ")}`)
                setStatus("error")
                return
            }
            if (parsed.type !== "service_account") {
                setError(`Expected type "service_account", got "${parsed.type}"`)
                setStatus("error")
                return
            }

            const response = await fetch(
                `${apiBaseUrl}/api/v1/integrations/ga4/connect`,
                {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        workspace_id: workspaceId,
                        service_account_json: parsed,
                    }),
                },
            )

            if (!response.ok) {
                const body = await response.json().catch(() => ({}))
                throw new Error(body.detail || `Upload failed (HTTP ${response.status})`)
            }

            setUploadedFile(file.name)
            setStatus("connected")
        } catch (err) {
            setError(err instanceof Error ? err.message : "Upload failed")
            setStatus("error")
        } finally {
            // Reset file input so re-uploads are possible
            if (fileInputRef.current) fileInputRef.current.value = ""
        }
    }

    // ── Status badge ────────────────────────────────────────────

    function StatusBadge() {
        if (status === "connected") {
            return (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 className="size-3" />
                    Connected
                </span>
            )
        }
        if (status === "connecting") {
            return (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-600 dark:text-amber-400">
                    <Loader2 className="size-3 animate-spin" />
                    Connecting…
                </span>
            )
        }
        if (status === "error") {
            return (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-red-500/10 px-2.5 py-0.5 text-xs font-medium text-red-600 dark:text-red-400">
                    Error
                </span>
            )
        }
        return null
    }

    // ── Render ──────────────────────────────────────────────────

    return (
        <Card
            id={`integration-card-${provider}`}
            className={`relative overflow-hidden ring-1 transition-all duration-300 ${meta.accentRing}`}
        >
            {/* Gradient accent at top */}
            <div
                className={`pointer-events-none absolute inset-x-0 top-0 h-24 bg-gradient-to-b ${meta.gradient}`}
            />

            <CardHeader className="relative">
                <div className="flex items-start justify-between">
                    <div className="flex items-center gap-3">
                        <div className="flex size-10 items-center justify-center rounded-lg bg-background shadow-sm ring-1 ring-border">
                            <Icon className="size-5 text-foreground/80" />
                        </div>
                        <div>
                            <CardTitle className="text-base">{meta.label}</CardTitle>
                            <p className="text-xs font-medium text-muted-foreground">
                                {meta.tagline}
                            </p>
                        </div>
                    </div>
                    <StatusBadge />
                </div>
                <CardDescription className="mt-2">{meta.description}</CardDescription>
            </CardHeader>

            <CardContent className="relative">
                {error && (
                    <div className="mb-4 rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
                        {error}
                    </div>
                )}

                {provider === "ga4" && status !== "connected" && (
                    <div className="space-y-3">
                        <p className="text-sm text-muted-foreground">
                            Upload your Google Cloud Service Account JSON key file.
                        </p>
                        <label
                            htmlFor="ga4-file-upload"
                            className="flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed border-border px-4 py-6 transition-colors hover:border-foreground/30 hover:bg-accent/50"
                        >
                            <CloudUpload className="size-8 text-muted-foreground" />
                            <span className="text-sm font-medium">
                                Drop JSON key or click to browse
                            </span>
                            <span className="text-xs text-muted-foreground">
                                .json files only
                            </span>
                        </label>
                        <input
                            ref={fileInputRef}
                            id="ga4-file-upload"
                            type="file"
                            accept=".json,application/json"
                            className="sr-only"
                            onChange={handleGA4Upload}
                        />
                    </div>
                )}

                {provider === "ga4" && status === "connected" && uploadedFile && (
                    <div className="flex items-center gap-2 rounded-md bg-emerald-500/10 px-3 py-2 text-sm text-emerald-700 dark:text-emerald-400">
                        <FileJson className="size-4 shrink-0" />
                        <span className="truncate">{uploadedFile}</span>
                    </div>
                )}
            </CardContent>

            <CardFooter className="relative">
                {provider !== "ga4" ? (
                    <Button
                        id={`connect-${provider}`}
                        onClick={handleOAuthConnect}
                        disabled={status === "connecting" || status === "connected"}
                        className="w-full"
                        variant={status === "connected" ? "secondary" : "default"}
                    >
                        {status === "connecting" && (
                            <Loader2 className="size-4 animate-spin" />
                        )}
                        {status === "connected" ? (
                            <>
                                <CheckCircle2 className="size-4" />
                                Connected
                            </>
                        ) : (
                            <>
                                <ExternalLink className="size-4" />
                                Connect {meta.label}
                            </>
                        )}
                    </Button>
                ) : status === "connected" ? (
                    <Button
                        id="connect-ga4"
                        variant="secondary"
                        className="w-full"
                        disabled
                    >
                        <CheckCircle2 className="size-4" />
                        Service Account Uploaded
                    </Button>
                ) : null}
            </CardFooter>
        </Card>
    )
}
