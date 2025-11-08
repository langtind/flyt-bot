import { useState } from "react";
import { ChatMain } from "@/components/chat/chat-main";
import { ExpensePreview } from "@/components/expense-preview";
import { DebugPanel } from "@/components/debug/debug-panel";

function App() {
	const [debugMessageHandler, setDebugMessageHandler] = useState<
		((message: any) => void) | null
	>(null);

	return (
		<div className="flex h-screen w-full">
			{/* Left: Chat Panel (40% width) */}
			<div className="w-2/5 border-r flex flex-col bg-background">
				<ChatMain
					onDebugMessageHandler={(handler) =>
						setDebugMessageHandler(() => handler)
					}
				/>
			</div>

			{/* Right: Preview Panel (60% width) */}
			<div className="flex-1 bg-muted/30 p-6 overflow-y-auto space-y-6">
				<DebugPanel
					onFakeMessage={
						debugMessageHandler ? debugMessageHandler : undefined
					}
				/>
				<ExpensePreview />
			</div>
		</div>
	);
}

export default App;
