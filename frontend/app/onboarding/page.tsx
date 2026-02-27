import { auth } from "@clerk/nextjs/server"
import { redirect } from "next/navigation"

import { OnboardingForm } from "@/components/onboarding-form"

export const dynamic = "force-dynamic"

export default async function OnboardingPage() {
  const { userId } = await auth()

  if (!userId) {
    redirect("/sign-in")
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <OnboardingForm clerkUserId={userId} />
    </main>
  )
}
