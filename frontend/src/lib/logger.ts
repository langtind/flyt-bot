/**
 * Frontend logger that sends all console logs to backend
 * for centralized debugging via thread ID
 */

let currentThreadId: string | null = null;

// Store original console methods
const originalConsole = {
	log: console.log,
	info: console.info,
	warn: console.warn,
	error: console.error,
	debug: console.debug,
};

// Queue for batching logs (send every 2 seconds or when queue reaches 10 items)
let logQueue: Array<{
	level: string;
	message: string;
	data?: any;
	timestamp: string;
}> = [];

let flushTimer: NodeJS.Timeout | null = null;

/**
 * Send logs to backend
 */
async function flushLogs() {
	if (logQueue.length === 0) {
		return;
	}

	if (!currentThreadId) {
		originalConsole.warn("⚠️ Skipping flush - no thread ID set yet");
		return;
	}

	const logsToSend = [...logQueue];
	logQueue = [];

	try {
		// Send each log individually to preserve order
		for (const log of logsToSend) {
			const response = await fetch("/api/log/frontend", {
				method: "POST",
				headers: {
					"Content-Type": "application/json",
				},
				body: JSON.stringify({
					thread_id: currentThreadId,
					...log,
				}),
			});

			if (!response.ok) {
				originalConsole.error(
					"❌ Failed to send log:",
					response.status,
					response.statusText,
				);
			}
		}
	} catch (error) {
		// Log to original console to avoid infinite loop
		originalConsole.error("❌ Error sending logs to backend:", error);
	}
}

/**
 * Add log to queue and schedule flush
 */
function queueLog(
	level: string,
	message: string,
	data?: any,
	timestamp?: string,
) {
	logQueue.push({
		level,
		message,
		data,
		timestamp: timestamp || new Date().toISOString(),
	});

	// Auto-flush if queue is large (reduce from 10 to 5 for faster sending)
	if (logQueue.length >= 5) {
		if (flushTimer) {
			clearTimeout(flushTimer);
			flushTimer = null;
		}
		flushLogs();
	} else {
		// Schedule flush in 1 second (reduced from 2)
		if (!flushTimer) {
			flushTimer = setTimeout(() => {
				flushTimer = null;
				flushLogs();
			}, 1000);
		}
	}
}

/**
 * Format arguments to string
 */
function formatArgs(args: any[]): string {
	return args
		.map((arg) => {
			if (typeof arg === "string") {
				return arg;
			}
			try {
				return JSON.stringify(arg);
			} catch {
				return String(arg);
			}
		})
		.join(" ");
}

/**
 * Extract data from arguments (skip first string message)
 */
function extractData(args: any[]): any {
	if (args.length <= 1) {
		return undefined;
	}

	const data = args.slice(1);
	if (data.length === 1) {
		return data[0];
	}
	return data;
}

/**
 * Set the current thread ID for logging
 */
export function setThreadId(threadId: string) {
	currentThreadId = threadId;
	originalConsole.log(
		"🔗 Thread ID set for frontend logging:",
		threadId,
	);

	// Send a test log immediately to verify connection
	originalConsole.log("📤 Sending test log to /api/log/frontend...");
	fetch("/api/log/frontend", {
		method: "POST",
		headers: {
			"Content-Type": "application/json",
		},
		body: JSON.stringify({
			thread_id: threadId,
			level: "info",
			message: "🔗 Frontend logging started for this thread",
			timestamp: new Date().toISOString(),
		}),
	})
		.then((response) => {
			originalConsole.log("📥 Test log response received:", response.status, response.statusText);
			if (response.ok) {
				originalConsole.log("✅ Test log sent successfully to backend");
				return response.json();
			} else {
				originalConsole.error("❌ Test log failed:", response.status);
			}
		})
		.then((data) => {
			if (data) {
				originalConsole.log("📦 Test log response data:", data);
			}
		})
		.catch((error) => {
			originalConsole.error("❌ Test log error:", error);
		});

	// Flush any pending logs immediately
	flushLogs();
}

/**
 * Initialize console logging interception
 */
export function initLogger() {
	// Log initialization to original console
	originalConsole.log("🚀 Frontend logger initializing...");

	// Intercept console.log
	console.log = (...args: any[]) => {
		originalConsole.log(...args);
		if (currentThreadId) {
			queueLog("log", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.info
	console.info = (...args: any[]) => {
		originalConsole.info(...args);
		if (currentThreadId) {
			queueLog("info", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.warn
	console.warn = (...args: any[]) => {
		originalConsole.warn(...args);
		if (currentThreadId) {
			queueLog("warn", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.error
	console.error = (...args: any[]) => {
		originalConsole.error(...args);
		if (currentThreadId) {
			queueLog("error", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.debug
	console.debug = (...args: any[]) => {
		originalConsole.debug(...args);
		if (currentThreadId) {
			queueLog("debug", formatArgs(args), extractData(args));
		}
	};

	// Intercept unhandled errors
	window.addEventListener("error", (event) => {
		if (currentThreadId) {
			queueLog(
				"error",
				`Unhandled error: ${event.message}`,
				{
					filename: event.filename,
					lineno: event.lineno,
					colno: event.colno,
					error: event.error?.stack,
				},
				new Date().toISOString(),
			);
		}
	});

	// Intercept unhandled promise rejections
	window.addEventListener("unhandledrejection", (event) => {
		if (currentThreadId) {
			queueLog(
				"error",
				`Unhandled promise rejection: ${event.reason}`,
				{
					reason: event.reason,
				},
				new Date().toISOString(),
			);
		}
	});

	// Flush on page unload
	window.addEventListener("beforeunload", () => {
		flushLogs();
	});
}

/**
 * Manually flush pending logs (useful before navigation)
 */
export function flushPendingLogs() {
	if (flushTimer) {
		clearTimeout(flushTimer);
		flushTimer = null;
	}
	flushLogs();
}
