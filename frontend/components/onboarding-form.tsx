"use client"

import { useActionState } from "react"
import { useFormStatus } from "react-dom"

import {
  createWorkspaceAction,
  type CreateWorkspaceState,
} from "@/app/actions/workspace"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

const initialCreateWorkspaceState: CreateWorkspaceState = {
  error: null,
}

type OnboardingFormProps = {
  clerkUserId: string
}

function SubmitButton() {
  const { pending } = useFormStatus()

  return (
    <Button type="submit" className="w-full" disabled={pending}>
      {pending ? "Creating workspace..." : "Create workspace"}
    </Button>
  )
}

export function OnboardingForm({ clerkUserId }: OnboardingFormProps) {
  const [state, formAction] = useActionState(
    createWorkspaceAction,
    initialCreateWorkspaceState,
  )

  return (
    <Card className="w-full max-w-lg">
      <CardHeader>
        <CardTitle>Name your company or brand</CardTitle>
        <CardDescription>
          This will create your workspace and set you as the owner.
        </CardDescription>
      </CardHeader>

      <CardContent>
        <form action={formAction} className="space-y-5">
          <input type="hidden" name="clerk_user_id" value={clerkUserId} />

          <div className="space-y-2">
            <Label htmlFor="brand_name">Company/Brand Name</Label>
            <Input
              id="brand_name"
              name="brand_name"
              type="text"
              placeholder="Acme Commerce"
              minLength={2}
              maxLength={80}
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="domain_mode">Domain Mode</Label>
            <select
              id="domain_mode"
              name="domain_mode"
              defaultValue=""
              className="border-input bg-transparent focus-visible:border-ring focus-visible:ring-ring/50 h-9 w-full rounded-md border px-3 py-1 text-sm outline-none focus-visible:ring-[3px]"
              required
            >
              <option value="" disabled>
                Select domain mode
              </option>
              <option value="commerce">Commerce</option>
              <option value="ad-tech">Ad-tech</option>
            </select>
          </div>

          {state.error ? (
            <p className="text-sm text-destructive">{state.error}</p>
          ) : null}

          <SubmitButton />
        </form>
      </CardContent>
    </Card>
  )
}
