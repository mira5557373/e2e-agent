import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { AgentBanner } from "../components/AgentBanner";

describe("AgentBanner", () => {
  it("shows file path when provided", () => {
    render(<AgentBanner filePath="tests/login.spec.ts" connected={true} />);
    expect(screen.getByText("tests/login.spec.ts")).toBeInTheDocument();
  });

  it("shows agent-owns-file message", () => {
    render(<AgentBanner filePath="tests/login.spec.ts" connected={true} />);
    expect(screen.getByText(/agent owns this file/i)).toBeInTheDocument();
  });

  it("shows waiting message when no file", () => {
    render(<AgentBanner filePath={null} connected={true} />);
    expect(screen.getByText(/waiting for agent/i)).toBeInTheDocument();
  });

  it("shows disconnected indicator when not connected", () => {
    render(<AgentBanner filePath="test.spec.ts" connected={false} />);
    expect(screen.getByText(/disconnected/i)).toBeInTheDocument();
  });

  it("shows connected indicator when connected", () => {
    render(<AgentBanner filePath="test.spec.ts" connected={true} />);
    expect(screen.getByText(/connected/i)).toBeInTheDocument();
  });
});
