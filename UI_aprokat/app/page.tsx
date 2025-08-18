// Root page, redirects to the main application view (Aprokat Bot)
import { redirect } from "next/navigation"

export default function RootPage() {
  redirect("/aprokat-bot")
  // Or, if you want this to be the actual default page for the (main) group,
  // you could have app/(main)/page.tsx handle the redirect or content.
  // For simplicity, direct redirect from root.
}
