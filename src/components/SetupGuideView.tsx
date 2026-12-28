import { Check, Copy } from 'lucide-react';
import { useState } from 'react';

interface SetupStep {
  title: string;
  description: string;
  command: string;
}

const SETUP_STEPS: SetupStep[] = [
  {
    title: '01. Run automated Windows setup',
    description: 'Extract the downloaded ZIP archive, open PowerShell inside jarvis_desktop, and run the bootstrap script to create .venv, install dependencies, and initialize %APPDATA%\\JARVIS_AI.',
    command: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass\n.\\setup_windows.ps1`,
  },
  {
    title: '02. Install Ollama and pull a local model',
    description: 'Download Ollama for Windows from ollama.com/download/windows, then pull Qwen 2.5 (recommended) or Llama 3.2 for lightweight laptops.',
    command: `ollama pull qwen2.5:7b\n# Or lightweight alternative:\nollama pull llama3.2:3b`,
  },
  {
    title: '03. Configure Piper TTS voice model',
    description: 'Download a voice pair (.onnx and .onnx.json) from the Piper voice repository (such as en_US-lessac-medium) into %APPDATA%\\JARVIS_AI\\models\\piper\\ and select it in Settings.',
    command: `mkdir "$env:APPDATA\\JARVIS_AI\\models\\piper" -Force\n# Place en_US-lessac-medium.onnx and .onnx.json inside that folder`,
  },
  {
    title: '04. Verify dependencies and run tests',
    description: 'Faster-Whisper (base.en) and openWakeWord (hey_jarvis) download their local ONNX assets automatically on first use. Run diagnostics and unit tests first.',
    command: `.\\.venv\\Scripts\\python.exe run.py --check\n.\\.venv\\Scripts\\python.exe -m unittest discover -s tests -t . -v`,
  },
  {
    title: '05. Launch the JARVIS AI desktop window',
    description: 'Start the native PySide6 desktop application on Windows 10 or Windows 11. All primary inference, voice, and memory run locally.',
    command: `.\\.venv\\Scripts\\python.exe run.py`,
  },
];

export function SetupGuideView() {
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  const copyCommand = async (index: number, cmd: string) => {
    await navigator.clipboard.writeText(cmd);
    setCopiedIndex(index);
    window.setTimeout(() => setCopiedIndex(null), 1800);
  };

  return (
    <div className="space-y-8 max-w-4xl">
      <div className="space-y-2">
        <h2 className="text-2xl font-semibold tracking-tight text-[#e6edf7]">Windows 10 & 11 Setup</h2>
        <p className="text-sm leading-relaxed text-[#93a4be]">
          Requires Python 3.12 (64-bit). All models operate locally without API keys or subscriptions.
          Local features continue working offline whenever the internet is disconnected.
        </p>
      </div>

      <div className="space-y-5">
        {SETUP_STEPS.map((step, idx) => (
          <div
            key={step.title}
            className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-5 space-y-3"
          >
            <div className="space-y-1">
              <h3 className="text-base font-semibold text-[#e6edf7]">{step.title}</h3>
              <p className="text-xs leading-relaxed text-[#93a4be]">{step.description}</p>
            </div>
            <div className="relative bg-[#06090f] border border-[#1a2438] rounded-lg p-4 pr-20">
              <pre className="text-xs font-mono leading-relaxed text-[#cbd5e1] overflow-x-auto">
                {step.command}
              </pre>
              <button
                type="button"
                onClick={() => copyCommand(idx, step.command)}
                className="absolute top-3 right-3 inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-[#e6edf7] bg-[#0f172a] border border-[#25344f] rounded-md hover:border-[#3b82f6] transition-colors whitespace-nowrap"
              >
                {copiedIndex === idx ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-[#60a5fa]" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    Copy
                  </>
                )}
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
