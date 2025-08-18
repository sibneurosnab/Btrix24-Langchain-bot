// This will be the default page for the (main) group, effectively '/' if no other root page.tsx exists
// or if app/page.tsx redirects to a path within (main) like /aprokat-bot.
// Let's make this render the AprokatBotPage content.
import AprokatBotPageContent from "./aprokat-bot/page" // Assuming the export from aprokat-bot/page.tsx is the content

export default function DefaultMainPage() {
  return <AprokatBotPageContent />
}
