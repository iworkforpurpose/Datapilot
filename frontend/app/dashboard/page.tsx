import { UserButton } from "@clerk/nextjs"
import { auth } from "@clerk/nextjs/server"

export const dynamic = "force-dynamic"

export default async function DashboardPage() {
  await auth.protect()

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-4xl flex-col gap-6 px-6 py-16">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-semibold">Dashboard</h1>
        <UserButton afterSignOutUrl="/" />
      </div>

      <p className="text-muted-foreground">
        Workspace created successfully. You can continue wiring integrations
        from here.
      </p>
    </main>
  )
}
