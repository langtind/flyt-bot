"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import { Copy, ThumbsUp } from "lucide-react";
import type { ComponentPropsWithoutRef } from "react";
import { useState, useEffect, useCallback, useRef } from "react";
import { setThreadId } from "@/lib/logger";
import {
	ChatInput,
	ChatInputEditor,
	ChatInputGroupAddon,
	ChatInputSubmitButton,
	useChatInput,
} from "@/components/ui/chat-input";
import {
	ChatMessage,
	ChatMessageAction,
	ChatMessageActions,
	ChatMessageAuthor,
	ChatMessageAvatar,
	ChatMessageAvatarFallback,
	ChatMessageContainer,
	ChatMessageContent,
	ChatMessageHeader,
	ChatMessageMarkdown,
	ChatMessageTimestamp,
} from "@/components/ui/chat-message";
import {
	ChatMessageArea,
	ChatMessageAreaContent,
	ChatMessageAreaScrollButton,
} from "@/components/ui/chat-message-area";
import {
	ToolInvocation,
	ToolInvocationContentCollapsible,
	ToolInvocationHeader,
	ToolInvocationName,
	ToolInvocationRawData,
} from "@/components/ui/tool-invocation";

interface ChatContentProps extends ComponentPropsWithoutRef<"div"> {
	onResetThread?: (resetFn: () => void) => void;
	onDebugMessageHandler?: (handler: (message: any) => void) => void;
	onThreadIdChange?: (threadId: string) => void;
}

export function ChatContent({
	className,
	onResetThread,
	onDebugMessageHandler,
	onThreadIdChange,
	...props
}: ChatContentProps) {
	// Track if we just reset the thread (to show welcome message)
	const [justReset, setJustReset] = useState(false);

	// File upload state
	const [attachedFiles, setAttachedFiles] = useState<File[]>([]);
	const [isDragging, setIsDragging] = useState(false);
	const filesToSendRef = useRef<File[]>([]);

	// Interrupt state
	const [currentInterrupt, setCurrentInterrupt] = useState<any>(null);

	// Generate or retrieve thread_id (could be from URL params or localStorage)
	const [threadId, setThreadId] = useState(() => {
		const stored = localStorage.getItem("expense_thread_id");
		if (stored) return stored;
		const newId = `thread_${Date.now()}`;
		localStorage.setItem("expense_thread_id", newId);
		return newId;
	});

	const { messages, sendMessage, status, stop, setMessages } = useChat({
		id: threadId,
		transport: new DefaultChatTransport({
			api: "/api/ai/chat",
			fetch: async (url: string, options: any) => {
				// If we have files to send, use FormData
				if (filesToSendRef.current.length > 0) {
					console.log("📎 Sending with files:", filesToSendRef.current.length);
					const formData = new FormData();

					// Parse the body from options
					const body = options?.body ? JSON.parse(options.body) : {};
					const lastMessage = body.messages?.[body.messages.length - 1];
					const messageText =
						lastMessage?.parts?.find((p: any) => p.type === "text")
							?.text || "";

					formData.append("message", messageText);
					formData.append("navn", "User");
					if (threadId) {
						formData.append("thread_id", threadId);
					}

					// Append all files
					filesToSendRef.current.forEach((file) => {
						formData.append("files", file);
						console.log("📎 Appending file:", file.name);
					});

					// Clear the ref after sending
					filesToSendRef.current = [];

					// Call backend with FormData - use relative path for Vite proxy
					return fetch("/api/ai/chat", {
						method: "POST",
						body: formData,
					});
				}

				// No files - use standard fetch
				return fetch(url, options);
			},
		}),
		body: {
			user_name: "User",
		},
		onData: (dataPart) => {
			console.log("📦 Received data part:", dataPart);

			// Handle interrupt events
			if (dataPart.type === "interrupt") {
				console.log("⏸️ Interrupt received:", dataPart.data);
				setCurrentInterrupt(dataPart.data);
				return;
			}

			// Handle tool invocation events from Vercel AI SDK protocol
			if (dataPart.type === "tool-input-available") {
				console.log("🔧 Tool input:", dataPart);
			} else if (dataPart.type === "tool-output-available") {
				console.log("✅ Tool output:", dataPart);
			} else if (dataPart.type && dataPart.type.startsWith("tool-")) {
				console.log("🔧 Tool part:", dataPart);
			}
		},
		onFinish: (message) => {
			console.log("✅ Chat finished:", message);
		},
		onError: (error) => {
			console.error("❌ Chat error:", error);
		},
	});

	const isLoading = status === "streaming" || status === "submitted";

	// Show welcome message after reset
	useEffect(() => {
		if (justReset && messages.length === 0) {
			setMessages([
				{
					id: `system-${threadId}`,
					role: "assistant",
					parts: [
						{
							type: "text",
							text: "👋 Ny chat startet! Hvordan kan jeg hjelpe deg med reiseregningen?",
						},
					],
				},
			]);
			setJustReset(false);
		}
	}, [justReset, messages.length, threadId, setMessages]);

	// Notify parent of thread ID changes
	useEffect(() => {
		if (onThreadIdChange) {
			onThreadIdChange(threadId);
		}
	}, [threadId, onThreadIdChange]);

	// Update logger with current thread ID
	useEffect(() => {
		setThreadId(threadId);
		console.log("🔗 Thread ID set for logging:", threadId);
		console.log("✅ Frontend logging initialized");
	}, [threadId]);

	// Reset thread function - clears conversation and starts fresh
	const resetThread = useCallback(() => {
		// Stop streaming if active
		if (status === "streaming" || status === "submitted") {
			stop();
		}

		// Clear localStorage
		localStorage.removeItem("expense_thread_id");

		// Generate new thread ID
		const newId = `thread_${Date.now()}`;
		localStorage.setItem("expense_thread_id", newId);
		setThreadId(newId);
		setJustReset(true);

		// Clear attached files and interrupts
		setAttachedFiles([]);
		setCurrentInterrupt(null);

		console.log("🔄 Thread reset:", newId);
	}, [status, stop, setThreadId]);

	// Pass resetThread to parent
	useEffect(() => {
		if (onResetThread) {
			onResetThread(resetThread);
		}
	}, [onResetThread, resetThread]);

	// Expose debug message handler to parent
	const addDebugMessage = useCallback((message: any) => {
		setMessages((prev) => [...prev, message]);
	}, [setMessages]);

	useEffect(() => {
		if (onDebugMessageHandler) {
			onDebugMessageHandler(addDebugMessage);
		}
	}, [onDebugMessageHandler, addDebugMessage]);

	console.log("📊 Chat state:", {
		messageCount: messages.length,
		status,
		isLoading,
		threadId,
	});

	useEffect(() => {
		console.log("📨 Messages updated:", messages);
		messages.forEach((msg, idx) => {
			console.log(`  [${idx}] ${msg.role}:`, msg.parts);
		});
	}, [messages]);

	// File handling functions
	const handleFileSelect = useCallback((files: FileList | File[]) => {
		const fileArray = Array.from(files);
		setAttachedFiles((prev) => {
			const newFiles = fileArray.filter(
				(file) =>
					!prev.find(
						(f) => f.name === file.name && f.size === file.size,
					),
			);
			return [...prev, ...newFiles];
		});
	}, []);

	const removeFile = useCallback((fileName: string) => {
		setAttachedFiles((prev) => prev.filter((f) => f.name !== fileName));
	}, []);

	// Drag & drop handlers
	const handleDragOver = useCallback((e: React.DragEvent) => {
		e.preventDefault();
		e.stopPropagation();
		setIsDragging(true);
	}, []);

	const handleDragLeave = useCallback((e: React.DragEvent) => {
		e.preventDefault();
		e.stopPropagation();
		// Only set dragging to false if we're leaving the chat area itself
		if (e.currentTarget === e.target) {
			setIsDragging(false);
		}
	}, []);

	const handleDrop = useCallback(
		(e: React.DragEvent) => {
			e.preventDefault();
			e.stopPropagation();
			setIsDragging(false);

			const files = e.dataTransfer.files;
			if (files.length > 0) {
				handleFileSelect(files);
			}
		},
		[handleFileSelect],
	);

	const { value, onChange, handleSubmit } = useChatInput({
		onSubmit: (parsedValue) => {
			console.log("📤 Sending message:", parsedValue.content);
			console.log("📎 Attached files:", attachedFiles.length);

			// Store files in ref for fetch to access
			filesToSendRef.current = [...attachedFiles];

			// Build message parts: text + files
			const parts: any[] = [
				{ type: "text", text: parsedValue.content },
			];

			// Add file parts for display in chat
			attachedFiles.forEach((file) => {
				parts.push({
					type: "file",
					name: file.name,
					size: file.size,
					mimeType: file.type,
					url: URL.createObjectURL(file), // Create URL for preview
				});
			});

			sendMessage({
				role: "user",
				parts,
			});

			// Clear attached files and interrupts after sending
			setAttachedFiles([]);
			setCurrentInterrupt(null);
		},
	});

	return (
		<div
			className="flex-1 flex flex-col overflow-y-auto relative"
			onDragOver={handleDragOver}
			onDragLeave={handleDragLeave}
			onDrop={handleDrop}
			{...props}
		>
			{/* Drag & Drop Overlay */}
			{isDragging && (
				<div className="absolute inset-0 z-50 bg-primary/10 border-2 border-dashed border-primary flex items-center justify-center">
					<div className="text-center">
						<p className="text-lg font-semibold text-primary">
							Slipp filer her
						</p>
						<p className="text-sm text-muted-foreground">
							Bilder og PDF-filer støttes
						</p>
					</div>
				</div>
			)}

			<ChatMessageArea>
				<ChatMessageAreaContent className="pt-6">
					{messages.map((message) => {
						const userName =
							message.role === "user" ? "You" : "Assistent";
						const userInitial =
							message.role === "user" ? "Y" : "A";

						// Extract text content from message parts
						const messageText = message.parts
							.filter((part) => part.type === "text")
							.map((part) => part.text)
							.join("");

						const handleCopy = async () => {
							try {
								await navigator.clipboard.writeText(messageText);
								console.log("✅ Copied to clipboard");
							} catch (err) {
								console.error("❌ Failed to copy:", err);
							}
						};

						return (
							<ChatMessage key={message.id}>
								<ChatMessageActions>
									<ChatMessageAction label="Copy" onClick={handleCopy}>
										<Copy className="size-4" />
									</ChatMessageAction>
									<ChatMessageAction label="Like">
										<ThumbsUp className="size-4" />
									</ChatMessageAction>
								</ChatMessageActions>
								<ChatMessageAvatar>
									<ChatMessageAvatarFallback>
										{userInitial}
									</ChatMessageAvatarFallback>
								</ChatMessageAvatar>

								<ChatMessageContainer>
									<ChatMessageHeader>
										<ChatMessageAuthor>
											{userName}
										</ChatMessageAuthor>
										<ChatMessageTimestamp
											createdAt={new Date()}
										/>
									</ChatMessageHeader>

									<ChatMessageContent>
										{(() => {
											// Group tool parts by toolCallId
											const toolCallsMap = new Map<
												string,
												{
													type: string;
													toolCallId: string;
													states: Array<{
														state: string;
														input?: unknown;
														output?: unknown;
														errorText?: string;
													}>;
												}
											>();

											const textParts: Array<{
												text: string;
												index: number;
											}> = [];
											const fileParts: Array<{
												name: string;
												size: number;
												mimeType: string;
												url: string;
												index: number;
											}> = [];
											const toolPartsOrder: string[] = [];

											// First pass: collect and group parts
											message.parts.forEach((part, index) => {
												if (part.type === "text") {
													textParts.push({
														text: part.text,
														index,
													});
												} else if (part.type === "file") {
													fileParts.push({
														name: (part as any).name,
														size: (part as any).size,
														mimeType: (part as any).mimeType,
														url: (part as any).url,
														index,
													});
												} else if (
													part.type.startsWith("tool-")
												) {
													if (
														!("toolCallId" in part) ||
														!("state" in part)
													) {
														return;
													}

													const toolPart = part as {
														type: string;
														toolCallId: string;
														state: string;
														input?: unknown;
														output?: unknown;
														errorText?: string;
													};

													if (
														!toolCallsMap.has(
															toolPart.toolCallId,
														)
													) {
														toolCallsMap.set(
															toolPart.toolCallId,
															{
																type: toolPart.type,
																toolCallId:
																	toolPart.toolCallId,
																states: [],
															},
														);
														toolPartsOrder.push(
															toolPart.toolCallId,
														);
													}

													toolCallsMap
														.get(toolPart.toolCallId)!
														.states.push({
															state: toolPart.state,
															input: toolPart.input,
															output: toolPart.output,
															errorText:
																toolPart.errorText,
														});
												}
											});

											// Second pass: render in order
											const elements: React.ReactNode[] = [];

											// Render file parts (ChatGPT style)
											if (fileParts.length > 0) {
												elements.push(
													<div
														key={`${message.id}-files`}
														className="flex flex-wrap gap-2 mb-3"
													>
														{fileParts.map(
															({ name, size, mimeType, url, index }) => (
																<div
																	key={`${message.id}-file-${index}`}
																	className="flex items-center gap-2 pl-3 pr-2 py-2 bg-secondary rounded-lg border border-border max-w-xs"
																>
																	<div className="flex items-center gap-2 flex-1 min-w-0">
																		{mimeType.startsWith(
																			"image/",
																		) ? (
																			<div className="w-8 h-8 rounded overflow-hidden flex-shrink-0">
																				<img
																					src={url}
																					alt={name}
																					className="w-full h-full object-cover"
																				/>
																			</div>
																		) : (
																			<div className="w-8 h-8 flex items-center justify-center flex-shrink-0 text-lg">
																				📄
																			</div>
																		)}
																		<div className="flex flex-col min-w-0">
																			<span className="text-sm font-medium truncate">
																				{name.length > 30
																					? name.substring(0, 30) +
																						"..."
																					: name}
																			</span>
																			<span className="text-xs text-muted-foreground">
																				{mimeType
																					.split("/")[1]
																					?.toUpperCase() ||
																					"FILE"}
																			</span>
																		</div>
																	</div>
																</div>
															),
														)}
													</div>,
												);
											}

											// Render text parts
											textParts.forEach(({ text, index }) => {
												elements.push(
													<ChatMessageMarkdown
														key={`${message.id}-text-${index}`}
														content={text}
													/>,
												);
											});

											// Render grouped tool calls
											toolPartsOrder.forEach(
												(toolCallId) => {
													const toolCall =
														toolCallsMap.get(
															toolCallId,
														)!;
													const toolName =
														toolCall.type.slice(5);

													// Skip ask_user - it's shown as interrupt dialog, not tool output
													if (toolName === "ask_user") {
														return;
													}

													// Aggregate all inputs, outputs, errors
													let combinedInput:
														| unknown
														| undefined;
													let combinedOutput:
														| unknown
														| undefined;
													let combinedError:
														| string
														| undefined;
													let finalState =
														"input-available";

													toolCall.states.forEach(
														(state) => {
															if (state.input) {
																combinedInput =
																	state.input;
															}
															if (state.output) {
																combinedOutput =
																	state.output;
																finalState =
																	"output-available";
															}
															if (state.errorText) {
																combinedError =
																	state.errorText;
																finalState =
																	"output-error";
															}
														},
													);

													const hasInput =
														combinedInput != null &&
														combinedInput !==
															undefined;
													const hasOutput =
														combinedOutput != null &&
														combinedOutput !==
															undefined;

													elements.push(
														<ToolInvocation
															key={toolCallId}
															className="w-full"
														>
															<ToolInvocationHeader>
																<ToolInvocationName
																	name={
																		toolName
																	}
																	type={
																		finalState
																	}
																	isError={
																		finalState ===
																		"output-error"
																	}
																/>
															</ToolInvocationHeader>
															{(hasInput ||
																hasOutput ||
																combinedError) && (
																<ToolInvocationContentCollapsible>
																	{hasInput && (
																		<ToolInvocationRawData
																			data={
																				combinedInput
																			}
																			title="Arguments"
																		/>
																	)}
																	{combinedError && (
																		<ToolInvocationRawData
																			data={{
																				error: combinedError,
																			}}
																			title="Error"
																		/>
																	)}
																	{hasOutput && (
																		<ToolInvocationRawData
																			data={
																				combinedOutput
																			}
																			title="Result"
																		/>
																	)}
																</ToolInvocationContentCollapsible>
															)}
														</ToolInvocation>,
													);
												},
											);

											return elements;
										})()}
									</ChatMessageContent>
								</ChatMessageContainer>
							</ChatMessage>
						);
					})}
					{isLoading && messages.length > 0 && messages[messages.length - 1].role === "user" && (
						<ChatMessage>
							<ChatMessageAvatar>
								<ChatMessageAvatarFallback>A</ChatMessageAvatarFallback>
							</ChatMessageAvatar>
							<ChatMessageContainer>
								<ChatMessageHeader>
									<ChatMessageAuthor>Assistent</ChatMessageAuthor>
								</ChatMessageHeader>
								<ChatMessageContent>
									<div className="flex items-center gap-1 text-muted-foreground">
										<span className="animate-pulse">●</span>
										<span className="animate-pulse delay-75">●</span>
										<span className="animate-pulse delay-150">●</span>
									</div>
								</ChatMessageContent>
							</ChatMessageContainer>
						</ChatMessage>
					)}
				</ChatMessageAreaContent>
				<ChatMessageAreaScrollButton alignment="center" />
			</ChatMessageArea>
			<div className="px-2 py-4 max-w-2xl mx-auto w-full">
				{/* Interrupt dialog */}
				{currentInterrupt && (
					<div className="mb-4 p-4 bg-blue-50 border border-blue-200 rounded-lg">
						<h3 className="font-semibold text-blue-900 mb-2">
							{currentInterrupt.question}
						</h3>
						{currentInterrupt.context && (
							<p className="text-sm text-blue-700 mb-3">
								{currentInterrupt.context}
							</p>
						)}
						{currentInterrupt.clarifications &&
							currentInterrupt.clarifications.length > 0 && (
								<div className="space-y-2">
									{currentInterrupt.clarifications.map((clarification: any) => (
										<div key={clarification.id} className="bg-white p-2 rounded">
											<label className="block text-sm font-medium mb-1">
												{clarification.question}
											</label>
											{clarification.type === "freetext" && (
												<input
													type="text"
													className="w-full px-3 py-2 border border-gray-300 rounded-md"
													placeholder={clarification.placeholder || ""}
												/>
											)}
											{clarification.type === "yes_no" && (
												<div className="flex gap-2">
													<button className="px-4 py-2 bg-blue-600 text-white rounded">
														Ja
													</button>
													<button className="px-4 py-2 bg-gray-200 rounded">
														Nei
													</button>
												</div>
											)}
											{clarification.type === "single_select" &&
												clarification.options && (
													<select className="w-full px-3 py-2 border border-gray-300 rounded-md">
														<option value="">Velg...</option>
														{clarification.options.map((opt: string) => (
															<option key={opt} value={opt}>
																{opt}
															</option>
														))}
													</select>
												)}
										</div>
									))}
									<button
										className="mt-3 px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700"
										onClick={() => {
											// TODO: Submit answers
											console.log("TODO: Submit interrupt answers");
											setCurrentInterrupt(null);
										}}
									>
										Send svar
									</button>
								</div>
							)}
					</div>
				)}

				{/* File chips - ChatGPT style */}
				{attachedFiles.length > 0 && (
					<div className="mb-2 flex flex-wrap gap-2">
						{attachedFiles.map((file) => (
							<div
								key={`${file.name}-${file.size}`}
								className="flex items-center gap-2 pl-3 pr-2 py-2 bg-secondary rounded-lg border border-border max-w-xs"
							>
								<div className="flex items-center gap-2 flex-1 min-w-0">
									{file.type.startsWith("image/") ? (
										<div className="w-8 h-8 rounded overflow-hidden flex-shrink-0">
											<img
												src={URL.createObjectURL(file)}
												alt={file.name}
												className="w-full h-full object-cover"
											/>
										</div>
									) : (
										<div className="w-8 h-8 flex items-center justify-center flex-shrink-0 text-lg">
											📄
										</div>
									)}
									<div className="flex flex-col min-w-0">
										<span className="text-sm font-medium truncate">
											{file.name.length > 30
												? file.name.substring(0, 30) + "..."
												: file.name}
										</span>
										<span className="text-xs text-muted-foreground">
											{file.type.split("/")[1]?.toUpperCase() || "FILE"}
										</span>
									</div>
								</div>
								<button
									onClick={() => removeFile(file.name)}
									className="w-5 h-5 rounded-full hover:bg-muted flex items-center justify-center flex-shrink-0"
									aria-label="Remove file"
								>
									<svg
										width="14"
										height="14"
										viewBox="0 0 14 14"
										fill="none"
										stroke="currentColor"
										strokeWidth="2"
									>
										<path d="M1 1l12 12M13 1L1 13" />
									</svg>
								</button>
							</div>
						))}
					</div>
				)}

				<ChatInput
					onSubmit={handleSubmit}
					isStreaming={isLoading}
					onStop={stop}
				>
					<input
						type="file"
						id="file-upload"
						className="hidden"
						accept="image/*,.pdf"
						multiple
						onChange={(e) => {
							if (e.target.files) {
								handleFileSelect(e.target.files);
								e.target.value = ""; // Reset so same file can be selected again
							}
						}}
					/>
					<ChatInputEditor
						value={value}
						onChange={onChange}
						placeholder="Skriv en melding..."
					/>
					<ChatInputGroupAddon align="block-end">
						<button
							type="button"
							onClick={() =>
								document.getElementById("file-upload")?.click()
							}
							className="flex items-center justify-center w-9 h-9 rounded-full hover:bg-accent transition-colors mr-auto"
							aria-label="Legg ved filer"
							title="Legg ved filer"
						>
							<svg
								xmlns="http://www.w3.org/2000/svg"
								width="20"
								height="20"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								strokeWidth="2"
								strokeLinecap="round"
								strokeLinejoin="round"
							>
								<path d="M12 5v14M5 12h14" />
							</svg>
						</button>
						<ChatInputSubmitButton className="ml-auto" />
					</ChatInputGroupAddon>
				</ChatInput>
			</div>
		</div>
	);
}
