import { Component, type ReactNode } from "react"
import { Button } from "@/shared/ui/button"

// If a screen crashes, say what happened instead of leaving a black page.
export class ErrorScreen extends Component<{ children: ReactNode }, { error: string }> {
  state = { error: "" }

  static getDerivedStateFromError(e: unknown) {
    return { error: e instanceof Error ? e.message : String(e) }
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="max-w-2xl space-y-3 rounded-2xl border bg-card p-5">
        <h1 className="display text-2xl font-bold">Something broke on this screen</h1>
        <p className="text-sm text-muted-foreground">Your files have not been touched. Close the app's window, start it again, then reload this page.</p>
        <p className="rounded-lg bg-muted p-3 font-mono text-sm break-words">{this.state.error}</p>
        <Button onClick={() => window.location.reload()}>Reload</Button>
      </div>
    )
  }
}
