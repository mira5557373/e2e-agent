import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("@monaco-editor/react", () => ({
  default: (props: {
    value?: string;
    language?: string;
    options?: { readOnly?: boolean };
    onChange?: (value: string | undefined) => void;
  }) => (
    <div data-testid="mock-monaco">
      <span data-testid="monaco-value">{props.value ?? ""}</span>
      <span data-testid="monaco-language">{props.language ?? ""}</span>
      <span data-testid="monaco-readonly">
        {String(props.options?.readOnly ?? false)}
      </span>
      <button
        data-testid="monaco-type"
        onClick={() =>
          props.onChange?.("// HINT: test hint\nnew content")
        }
      >
        type
      </button>
    </div>
  ),
}));

describe("MonacoEditor", () => {
  it("renders with loading fallback via lazy import", async () => {
    const { LazyMonacoEditor } = await import(
      "../components/MonacoEditor"
    );
    render(
      <LazyMonacoEditor
        content="// test"
        language="typescript"
        onChange={vi.fn()}
      />,
    );
    expect(
      await screen.findByTestId("mock-monaco"),
    ).toBeInTheDocument();
  });

  it("passes content as value", async () => {
    const { LazyMonacoEditor } = await import(
      "../components/MonacoEditor"
    );
    render(
      <LazyMonacoEditor
        content="const x = 1;"
        language="typescript"
        onChange={vi.fn()}
      />,
    );
    expect(
      await screen.findByTestId("monaco-value"),
    ).toHaveTextContent("const x = 1;");
  });

  it("passes language prop", async () => {
    const { LazyMonacoEditor } = await import(
      "../components/MonacoEditor"
    );
    render(
      <LazyMonacoEditor
        content=""
        language="javascript"
        onChange={vi.fn()}
      />,
    );
    expect(
      await screen.findByTestId("monaco-language"),
    ).toHaveTextContent("javascript");
  });

  it("calls onChange when editor content changes", async () => {
    const { LazyMonacoEditor } = await import(
      "../components/MonacoEditor"
    );
    const onChange = vi.fn();
    render(
      <LazyMonacoEditor
        content=""
        language="typescript"
        onChange={onChange}
      />,
    );
    const btn = await screen.findByTestId("monaco-type");
    btn.click();
    expect(onChange).toHaveBeenCalledWith(
      "// HINT: test hint\nnew content",
    );
  });
});
