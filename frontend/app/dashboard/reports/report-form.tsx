"use client"

import { useState } from "react"
import { useAuth } from "@clerk/nextjs"
import {
    FileBarChart,
    Loader2,
    Mail,
    Send,
    Sparkles,
    CheckCircle2,
    ShoppingBag,
    Megaphone,
    BarChart3,
} from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
    Card,
    CardContent,
    CardDescription,
    CardFooter,
    CardHeader,
    CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

// ─────────────────────── Types ─────────────────────────────────

type ReportFormProps = {
    workspaceId: string
    apiBaseUrl: string
}

type Provider = "shopify" | "meta_ads" | "ga4"

const PROVIDERS: {
    key: Provider
    label: string
    icon: React.ElementType
    color: string
}[] = [
        { key: "shopify", label: "Shopify", icon: ShoppingBag, color: "text-emerald-500" },
        { key: "meta_ads", label: "Meta Ads", icon: Megaphone, color: "text-blue-500" },
        { key: "ga4", label: "Google Analytics", icon: BarChart3, color: "text-amber-500" },
    ]

// ─────────────────────── Component ─────────────────────────────

export function ReportForm({ workspaceId, apiBaseUrl }: ReportFormProps) {
    const { getToken } = useAuth()

    const [email, setEmail] = useState("")
    const [isLoading, setIsLoading] = useState(false)
    const [isSuccess, setIsSuccess] = useState(false)
    const [selectedProviders, setSelectedProviders] = useState<Provider[]>([
        "shopify",
        "meta_ads",
        "ga4",
    ])

    function toggleProvider(provider: Provider) {
        setSelectedProviders((prev) =>
            prev.includes(provider)
                ? prev.filter((p) => p !== provider)
                : [...prev, provider]
        )
    }

    async function handleSubmit(e: React.FormEvent) {
        e.preventDefault()

        if (!email.trim()) {
            toast.error("Please enter a valid email address.")
            return
        }

        if (selectedProviders.length === 0) {
            toast.error("Please select at least one data source.")
            return
        }

        setIsLoading(true)
        setIsSuccess(false)

        try {
            const token = await getToken()

            const response = await fetch(
                `${apiBaseUrl}/api/v1/reports/generate`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Authorization: `Bearer ${token}`,
                    },
                    body: JSON.stringify({
                        workspace_id: workspaceId,
                        target_email: email,
                        connected_providers: selectedProviders,
                    }),
                }
            )

            if (!response.ok) {
                const body = await response.json().catch(() => ({}))
                throw new Error(
                    body.detail || `Request failed (HTTP ${response.status})`
                )
            }

            setIsSuccess(true)
            toast.success(
                "Report generation started! Check your inbox in a few minutes.",
                {
                    description: `We'll deliver the executive deck to ${email}`,
                    duration: 6000,
                }
            )
        } catch (err) {
            toast.error("Failed to start report generation", {
                description:
                    err instanceof Error
                        ? err.message
                        : "An unexpected error occurred. Please try again.",
            })
        } finally {
            setIsLoading(false)
        }
    }

    return (
        <div className="space-y-6">
            {/* Main card */}
            <Card className="relative overflow-hidden ring-1 ring-border/50">
                {/* Gradient accent */}
                <div className="pointer-events-none absolute inset-x-0 top-0 h-32 bg-gradient-to-b from-violet-500/8 to-transparent" />

                <CardHeader className="relative">
                    <div className="flex items-center gap-3">
                        <div className="flex size-10 items-center justify-center rounded-lg bg-violet-500/10 ring-1 ring-violet-500/20">
                            <FileBarChart className="size-5 text-violet-600 dark:text-violet-400" />
                        </div>
                        <div>
                            <CardTitle className="text-lg">
                                Generate Executive Deck
                            </CardTitle>
                            <CardDescription>
                                AI-powered performance report delivered to your
                                inbox
                            </CardDescription>
                        </div>
                    </div>
                </CardHeader>

                <form onSubmit={handleSubmit}>
                    <CardContent className="relative space-y-6">
                        {/* Data sources selector */}
                        <div className="space-y-3">
                            <Label className="text-sm font-medium">
                                Data Sources
                            </Label>
                            <div className="grid grid-cols-3 gap-3">
                                {PROVIDERS.map(({ key, label, icon: Icon, color }) => {
                                    const isSelected =
                                        selectedProviders.includes(key)
                                    return (
                                        <button
                                            key={key}
                                            type="button"
                                            onClick={() => toggleProvider(key)}
                                            className={`
                                                group flex flex-col items-center gap-2 rounded-lg border px-4 py-3 text-sm
                                                transition-all duration-200
                                                ${isSelected
                                                    ? "border-foreground/20 bg-accent shadow-sm"
                                                    : "border-border/50 bg-transparent hover:border-border hover:bg-accent/50"
                                                }
                                            `}
                                        >
                                            <Icon
                                                className={`size-5 transition-colors ${isSelected
                                                        ? color
                                                        : "text-muted-foreground group-hover:text-foreground/70"
                                                    }`}
                                            />
                                            <span
                                                className={`font-medium transition-colors ${isSelected
                                                        ? "text-foreground"
                                                        : "text-muted-foreground"
                                                    }`}
                                            >
                                                {label}
                                            </span>
                                            {isSelected && (
                                                <CheckCircle2 className="size-3.5 text-emerald-500" />
                                            )}
                                        </button>
                                    )
                                })}
                            </div>
                        </div>

                        {/* Email input */}
                        <div className="space-y-2">
                            <Label htmlFor="report-email" className="text-sm font-medium">
                                Delivery Email
                            </Label>
                            <div className="relative">
                                <Mail className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                                <Input
                                    id="report-email"
                                    type="email"
                                    placeholder="you@company.com"
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    className="pl-10"
                                    required
                                    disabled={isLoading}
                                />
                            </div>
                            <p className="text-xs text-muted-foreground">
                                The PowerPoint report will be attached to this
                                email.
                            </p>
                        </div>
                    </CardContent>

                    <CardFooter className="relative flex flex-col gap-3">
                        <Button
                            id="generate-report"
                            type="submit"
                            disabled={isLoading || !email.trim() || selectedProviders.length === 0}
                            className="w-full"
                            size="lg"
                        >
                            {isLoading ? (
                                <>
                                    <Loader2 className="size-4 animate-spin" />
                                    Generating Report…
                                </>
                            ) : isSuccess ? (
                                <>
                                    <CheckCircle2 className="size-4" />
                                    Report Sent — Generate Another
                                </>
                            ) : (
                                <>
                                    <Sparkles className="size-4" />
                                    Generate Executive Deck
                                </>
                            )}
                        </Button>

                        {isSuccess && (
                            <div className="w-full rounded-lg border border-emerald-500/20 bg-emerald-500/5 px-4 py-3">
                                <div className="flex items-start gap-3">
                                    <Send className="mt-0.5 size-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                                    <div className="text-sm">
                                        <p className="font-medium text-emerald-700 dark:text-emerald-300">
                                            Report is being generated
                                        </p>
                                        <p className="mt-0.5 text-emerald-600/80 dark:text-emerald-400/80">
                                            Your executive deck will be
                                            delivered to{" "}
                                            <span className="font-medium">
                                                {email}
                                            </span>{" "}
                                            in a few minutes. The AI is
                                            analyzing your data and writing
                                            boardroom-quality commentary.
                                        </p>
                                    </div>
                                </div>
                            </div>
                        )}
                    </CardFooter>
                </form>
            </Card>

            {/* How it works */}
            <div className="rounded-lg border border-dashed border-border bg-muted/30 px-4 py-3">
                <p className="text-sm text-muted-foreground">
                    <span className="font-medium text-foreground">
                        How it works:
                    </span>{" "}
                    DataPilot fetches live data from your connected sources,
                    computes business metrics using deterministic math, then
                    generates AI-powered commentary. The final report is
                    assembled as a branded PowerPoint deck and emailed to you.
                </p>
            </div>
        </div>
    )
}
