import Editor from "@monaco-editor/react";

interface MonacoEditorInnerProps {
  content: string;
  language: string;
  onChange?: (value: string) => void;
}

export default function MonacoEditorInner({
  content,
  language,
  onChange,
}: MonacoEditorInnerProps) {
  return (
    <Editor
      value={content}
      language={language}
      theme="vs-dark"
      options={{
        readOnly: !onChange,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        fontSize: 13,
        lineNumbers: "on",
        wordWrap: "on",
        automaticLayout: true,
      }}
      onChange={(value) => {
        if (value !== undefined && onChange) {
          onChange(value);
        }
      }}
    />
  );
}
