interface AgentBannerProps {
  filePath: string | null;
  connected: boolean;
}

export function AgentBanner({ filePath, connected }: AgentBannerProps) {
  return (
    <div className="flex items-center justify-between border-b bg-blue-50 px-3 py-1.5 text-sm">
      <div className="flex items-center gap-2">
        {filePath ? (
          <>
            <span className="font-mono text-blue-800">{filePath}</span>
            <span className="text-blue-600">— Agent owns this file</span>
          </>
        ) : (
          <span className="text-gray-500">Waiting for agent to create a file...</span>
        )}
      </div>
      <span
        className={`flex items-center gap-1 text-xs ${connected ? "text-green-600" : "text-red-500"}`}
      >
        <span
          className={`inline-block h-2 w-2 rounded-full ${connected ? "bg-green-500" : "bg-red-500"}`}
        />
        {connected ? "Connected" : "Disconnected"}
      </span>
    </div>
  );
}
