import { ArrowUpRight } from 'lucide-react';
import type { ProjectFileEntry, RequirementItem } from '../types';

interface ArchitectureViewProps {
  files: ProjectFileEntry[];
  requirements: RequirementItem[];
  onOpenFile: (filePath: string) => void;
}

interface SubsystemDef {
  title: string;
  description: string;
  prefix: string;
  entryFile: string;
}

const SUBSYSTEMS: SubsystemDef[] = [
  {
    title: 'AI Brain & Task Planner',
    description: 'Local Ollama HTTP client (Qwen/Llama), multi-step task decomposition, and JSON tool-call parsing with graceful offline handling.',
    prefix: 'jarvis/brain/',
    entryFile: 'jarvis/brain/orchestrator.py',
  },
  {
    title: 'Voice Engine & Wake Word',
    description: 'Continuous microphone loop, openWakeWord ("Hey Jarvis"), Faster-Whisper STT, Piper TTS synthesis, interrupt, and privacy mute.',
    prefix: 'jarvis/voice/',
    entryFile: 'jarvis/voice/voice_engine.py',
  },
  {
    title: 'SQLite Memory & Recall',
    description: 'WAL-mode database storing conversations, messages, pinned facts, preferences, task plans, and full automation audit logs.',
    prefix: 'jarvis/memory/',
    entryFile: 'jarvis/memory/database.py',
  },
  {
    title: 'Security & Permissions',
    description: 'Risk levels (Low to Critical), blocked PowerShell patterns, allowed-folder sandboxing, and modal user confirmation.',
    prefix: 'jarvis/security/',
    entryFile: 'jarvis/security/permissions.py',
  },
  {
    title: 'Windows Control & Vision',
    description: 'App launch/close, VS Code launcher, screenshots, active window Win32 API, PyAutoGUI failsafe input, psutil stats, and OpenCV camera.',
    prefix: 'jarvis/automation/',
    entryFile: 'jarvis/automation/windows_control.py',
  },
  {
    title: 'Tool Registry & Orchestration',
    description: 'Unified catalog of 27 built-in tools routing every AI action through PermissionManager and writing SQLite audit entries.',
    prefix: 'jarvis/tools/',
    entryFile: 'jarvis/tools/registry.py',
  },
  {
    title: 'File Management',
    description: 'Sandboxed local file search, listing, reading, writing, folder creation, moving, and guarded deletion.',
    prefix: 'jarvis/files/',
    entryFile: 'jarvis/files/file_manager.py',
  },
  {
    title: 'Browser & Web Integration',
    description: 'Keyless DuckDuckGo HTML search, readable webpage extraction, default browser launcher, and strict http(s) URL filtering.',
    prefix: 'jarvis/web/',
    entryFile: 'jarvis/web/browser_integration.py',
  },
  {
    title: 'Developer Assistant',
    description: 'Project stack detection, directory tree, line-numbered code reader, Python/JS/TS traceback analyzer, Git, and approved tests.',
    prefix: 'jarvis/dev/',
    entryFile: 'jarvis/dev/dev_assistant.py',
  },
  {
    title: 'PySide6 Desktop Interface',
    description: 'Obsidian-dark shell with custom QPainter circular visualizer, QThread workers, approval dialog, and 8 functional desktop screens.',
    prefix: 'jarvis/ui/',
    entryFile: 'jarvis/ui/main_window.py',
  },
];

export function ArchitectureView({ files, requirements, onOpenFile }: ArchitectureViewProps) {
  return (
    <div className="space-y-10">
      <div className="space-y-2 max-w-3xl">
        <h2 className="text-2xl font-semibold tracking-tight text-[#e6edf7]">Modular Architecture</h2>
        <p className="text-sm leading-relaxed text-[#93a4be]">
          Every subsystem lives in its own Python package with business logic separated from the PySide6 UI.
          Line counts below are measured live from the packaged source tree.
        </p>
      </div>

      <div className="border border-[#1a2438] rounded-xl divide-y divide-[#1a2438] bg-[#0b111e] overflow-hidden">
        {SUBSYSTEMS.map((sub, index) => {
          const matched = files.filter((f) => f.path.startsWith(sub.prefix));
          const lineCount = matched.reduce((sum, f) => sum + f.lines, 0);
          return (
            <div
              key={sub.prefix}
              className="flex flex-col md:flex-row md:items-center justify-between gap-4 px-5 py-4 hover:bg-[#0f172a]/70 transition-colors"
            >
              <div className="space-y-1 max-w-2xl">
                <div className="flex items-center gap-3 text-sm">
                  <span className="font-mono text-xs text-[#64748b] tabular-nums">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <h3 className="font-semibold text-[#e6edf7]">{sub.title}</h3>
                </div>
                <p className="text-xs leading-relaxed text-[#93a4be] pl-7">{sub.description}</p>
              </div>
              <div className="flex items-center gap-6 pl-7 md:pl-0 shrink-0">
                <div className="text-xs text-[#93a4be] tabular-nums whitespace-nowrap">
                  {matched.length} files · {lineCount} lines
                </div>
                <button
                  type="button"
                  onClick={() => onOpenFile(sub.entryFile)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[#60a5fa] hover:text-[#93c5fd] transition-colors whitespace-nowrap"
                >
                  Open Source
                  <ArrowUpRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>

      <section className="space-y-4">
        <div className="space-y-1">
          <h3 className="text-lg font-semibold text-[#e6edf7]">Python Dependencies</h3>
          <p className="text-xs text-[#93a4be]">
            Parsed directly from <span className="font-mono">jarvis_desktop/requirements.txt</span>. Zero paid API SDKs.
          </p>
        </div>

        <div className="overflow-x-auto border border-[#1a2438] rounded-xl bg-[#0b111e]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#1a2438] text-[#64748b]">
                <th className="py-3 px-4 font-medium">Package</th>
                <th className="py-3 px-4 font-medium">Constraint</th>
                <th className="py-3 px-4 font-medium">Subsystem</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1a2438]">
              {requirements.map((req) => (
                <tr key={req.name} className="hover:bg-[#0f172a]/70">
                  <td className="py-2.5 px-4 font-mono text-[#e6edf7]">{req.name}</td>
                  <td className="py-2.5 px-4 font-mono text-[#93a4be] tabular-nums">{req.spec || 'latest'}</td>
                  <td className="py-2.5 px-4 text-[#93a4be]">{req.group}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
