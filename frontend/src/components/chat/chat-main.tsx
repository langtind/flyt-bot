import { useState, useCallback } from "react";
import { ChatContent } from "@/components/chat/chat-content";
import { ChatHeader } from "@/components/chat/chat-header";

interface ChatMainProps {
	onDebugMessageHandler?: (handler: (message: any) => void) => void;
}

export function ChatMain({ onDebugMessageHandler }: ChatMainProps) {
	const [resetThreadFn, setResetThreadFn] = useState<(() => void) | null>(
		null,
	);
	const [threadId, setThreadId] = useState<string>("");

	const handleResetThreadFn = useCallback((fn: () => void) => {
		setResetThreadFn(() => fn);
	}, []);

	const handleThreadIdChange = useCallback((newThreadId: string) => {
		setThreadId(newThreadId);
	}, []);

	return (
		<div className="flex-1 flex flex-col h-full">
			<ChatHeader
				onResetThread={resetThreadFn || undefined}
				threadId={threadId}
			/>
			<ChatContent
				onResetThread={handleResetThreadFn}
				onDebugMessageHandler={onDebugMessageHandler}
				onThreadIdChange={handleThreadIdChange}
			/>
		</div>
	);
}
