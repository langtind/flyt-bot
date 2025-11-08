import { MessagesSquare, Plus, Copy, Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { useState } from "react";

interface ChatHeaderProps {
	onResetThread?: () => void;
	threadId?: string;
}

export function ChatHeader({ onResetThread, threadId }: ChatHeaderProps) {
	const [copied, setCopied] = useState(false);

	const copyThreadId = async () => {
		if (!threadId) return;
		try {
			await navigator.clipboard.writeText(threadId);
			setCopied(true);
			setTimeout(() => setCopied(false), 2000);
		} catch (err) {
			console.error("Failed to copy thread ID:", err);
		}
	};

	return (
		<header className="flex h-14 items-center gap-4 border-b bg-background px-4">
			<div className="flex items-center gap-2">
				<MessagesSquare className="h-5 w-5" />
				<h2 className="text-base font-semibold">Reiseregning Assistent</h2>
			</div>
			<div className="ml-auto flex items-center gap-2">
				{threadId && (
					<Button
						variant="ghost"
						size="sm"
						onClick={copyThreadId}
						aria-label="Kopier thread ID"
						title={`Thread ID: ${threadId}`}
						className="font-mono text-xs"
					>
						{copied ? (
							<Check className="h-3 w-3 mr-1" />
						) : (
							<Copy className="h-3 w-3 mr-1" />
						)}
						{copied ? "Kopiert!" : threadId}
					</Button>
				)}
				{onResetThread && (
					<Button
						variant="outline"
						size="sm"
						onClick={onResetThread}
						aria-label="Start ny chat"
						title="Start ny chat"
					>
						<Plus className="h-4 w-4" />
						Ny Chat
					</Button>
				)}
			</div>
		</header>
	);
}

function ChatRoomConnectionStatus({
	className,
	connectionStatus,
}: {
	className?: string;
	connectionStatus: "connected" | "connecting" | "disconnected";
}) {
	return (
		<div
			className={cn(
				"h-2 w-2 rounded-full transition-colors",
				{
					"bg-green-500": connectionStatus === "connected",
					"bg-yellow-500": connectionStatus === "connecting",
					"bg-orange-500": connectionStatus === "disconnected",
				},
				className,
			)}
		/>
	);
}
