import { Download, Mic, MicOff } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArchitectureView } from './components/ArchitectureView';
import { AudioVisualizerCanvas } from './components/AudioVisualizerCanvas';
import { SetupGuideView } from './components/SetupGuideView';
import { SourceExplorer } from './components/SourceExplorer';
import { VerificationView } from './components/VerificationView';
import type { ProjectTreeResponse, VerificationResult, VisualizerMode } from './types';

type TabKey = 'overview' | 'architecture' | 'source' | 'setup' | 'verify';

const NAV_ITEMS: { key: TabKey; label: string }[] = [
  { key: 'overview', label: 'Overview' },
  { key: 'architecture', label: 'Architecture' },
  { key: 'source', label: 'Source' },
  { key: 'setup', label: 'Setup' },
  { key: 'verify', label: 'Verify' },
];

export default function App() {
  const [tab, setTab] = useState<TabKey>('overview');
  const [project, setProject] = useState<ProjectTreeResponse | null>(null);
  const [loadError, setLoadError] = useState('');
  const [explorerPath, setExplorerPath] = useState<string>('run.py');

  const [verification, setVerification] = useState<VerificationResult | null>(null);
  const [verifying, setVerifying] = useState(false);

  // Live optional browser microphone preview for the circular audio visualizer
  const [vizMode, setVizMode] = useState<VisualizerMode>('ready');
  const [audioLevel, setAudioLevel] = useState(0);
  const [micActive, setMicActive] = useState(false);
  const [micError, setMicError] = useState('');
  const micCleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    fetch('/api/project/tree')
      .then(async (res) => {
        if (!res.ok) throw new Error('Unable to load JARVIS project metadata.');
        return res.json() as Promise<ProjectTreeResponse>;
      })
      .then(setProject)
      .catch((err: Error) => setLoadError(err.message));
  }, []);

  const stopMicPreview = useCallback(() => {
    if (micCleanupRef.current) {
      micCleanupRef.current();
      micCleanupRef.current = null;
    }
    setMicActive(false);
    setAudioLevel(0);
    setVizMode('ready');
  }, []);

  useEffect(() => () => stopMicPreview(), [stopMicPreview]);

  const toggleMicPreview = async () => {
    setMicError('');
    if (micActive) {
      stopMicPreview();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError('Microphone access is not available in this browser.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);
      const buffer = new Float32Array(analyser.fftSize);
      let rafId = 0;

      const tick = () => {
        analyser.getFloatTimeDomainData(buffer);
        let sum = 0;
        for (let i = 0; i < buffer.length; i++) {
          sum += buffer[i] * buffer[i];
        }
        const rms = Math.sqrt(sum / buffer.length);
        setAudioLevel(Math.min(1, rms * 6.5));
        rafId = window.requestAnimationFrame(tick);
      };
      rafId = window.requestAnimationFrame(tick);

      micCleanupRef.current = () => {
        window.cancelAnimationFrame(rafId);
        stream.getTracks().forEach((t) => t.stop());
        void ctx.close();
      };
      setMicActive(true);
      setVizMode('listening');
    } catch {
      setMicError('Microphone permission was denied or no input device was detected.');
    }
  };

  const runVerification = useCallback(async () => {
    setVerifying(true);
    setTab('verify');
    try {
      const res = await fetch('/api/project/verify', { method: 'POST' });
      const data = (await res.json()) as VerificationResult;
      setVerification(data);
    } finally {
      setVerifying(false);
    }
  }, []);

  const openFileInExplorer = useCallback((filePath: string) => {
    setExplorerPath(filePath);
    setTab('source');
  }, []);

  const handleDownload = () => {
    window.location.href = '/api/project/download';
  };

  return (
    <div className="min-h-screen bg-[#06090f] text-[#e6edf7] flex flex-col">
      {/* Three-zone top navigation contract */}
      <header className="sticky top-0 z-20 bg-[#06090f]/95 backdrop-blur-sm border-b border-[#1a2438]">
        <div className="max-w-[1280px] mx-auto px-6 h-16 flex items-center justify-between gap-8">
          <button
            type="button"
            onClick={() => setTab('overview')}
            className="font-display text-lg font-semibold tracking-tight text-[#e6edf7] whitespace-nowrap shrink-0"
          >
            JARVIS AI
          </button>

          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-[#93a4be]">
            {NAV_ITEMS.map((item) => {
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setTab(item.key)}
                  className={`py-1 whitespace-nowrap shrink-0 transition-colors border-b-2 ${
                    active
                      ? 'text-[#e6edf7] border-[#3b82f6]'
                      : 'border-transparent hover:text-[#e6edf7]'
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center shrink-0">
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#3b82f6] rounded-lg hover:bg-[#2563eb] transition-colors whitespace-nowrap shrink-0"
            >
              <Download className="w-3.5 h-3.5" />
              Download ZIP
            </button>
          </div>
        </div>

        {/* Mobile nav strip */}
        <div className="md:hidden flex items-center gap-1 overflow-x-auto px-4 pb-2.5">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`px-3 py-1 text-xs font-medium rounded-md whitespace-nowrap shrink-0 ${
                tab === item.key ? 'bg-[#122038] text-[#e6edf7]' : 'text-[#93a4be]'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </header>

      <main className="flex-1 max-w-[1280px] w-full mx-auto px-6 py-10">
        {loadError && (
          <div className="mb-6 p-4 rounded-xl border border-[#7f1d1d] bg-[#2a1215]/60 text-sm text-[#fca5a5]">
            {loadError}
          </div>
        )}

        {tab === 'overview' && (
          <div className="space-y-12">
            {/* Hero split */}
            <section className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.25fr)_360px] gap-10 items-center">
              <div className="space-y-6">
                <div className="text-xs font-medium text-[#60a5fa]">
                  Windows 10 &amp; 11 · Python 3.12 · PySide6
                </div>

                <h1 className="text-[clamp(2.25rem,4vw,3.4rem)] leading-[1.08] font-semibold tracking-tight text-[#e6edf7] max-w-2xl">
                  Native local desktop AI assistant for Windows
                </h1>

                <p className="text-[15px] leading-relaxed text-[#93a4be] max-w-[62ch]">
                  This browser view packages the complete runnable Python desktop application inside{' '}
                  <span className="font-mono text-[#cbd5e1]">jarvis_desktop/</span>. Because native PySide6 GUIs,
                  PowerShell automation, and local Ollama models cannot run inside a browser iframe, download the ZIP
                  to run it natively on Windows 10 or 11—or browse and verify every source file here.
                </p>

                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <button
                    type="button"
                    onClick={runVerification}
                    className="px-4 py-2.5 text-sm font-medium text-[#e6edf7] bg-[#0f172a] border border-[#25344f] rounded-lg hover:border-[#3b82f6] transition-colors whitespace-nowrap"
                  >
                    Run Python Checks
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab('source')}
                    className="px-4 py-2.5 text-sm font-medium text-[#93a4be] hover:text-[#e6edf7] transition-colors whitespace-nowrap"
                  >
                    Browse Source Files
                  </button>
                </div>
              </div>

              {/* Interactive circular visualizer preview matching jarvis/ui/visualizer.py */}
              <div className="bg-[#0b111e] border border-[#1a2438] rounded-2xl p-6 flex flex-col items-center gap-4">
                <AudioVisualizerCanvas mode={vizMode} level={audioLevel} size={260} />

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={toggleMicPreview}
                    className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-medium text-[#e6edf7] bg-[#0f172a] border border-[#25344f] rounded-lg hover:border-[#3b82f6] transition-colors whitespace-nowrap"
                  >
                    {micActive ? <MicOff className="w-3.5 h-3.5 text-[#60a5fa]" /> : <Mic className="w-3.5 h-3.5" />}
                    {micActive ? 'Stop Mic Test' : 'Test Live Mic Ring'}
                  </button>

                  {!micActive && (
                    <button
                      type="button"
                      onClick={() =>
                        setVizMode((prev) =>
                          prev === 'ready'
                            ? 'thinking'
                            : prev === 'thinking'
                              ? 'speaking'
                              : prev === 'speaking'
                                ? 'muted'
                                : 'ready'
                        )
                      }
                      className="px-3 py-2 text-xs font-medium text-[#93a4be] hover:text-[#e6edf7] transition-colors whitespace-nowrap"
                    >
                      Cycle State
                    </button>
                  )}
                </div>

                {micError ? (
                  <p className="text-xs text-[#f87171] text-center">{micError}</p>
                ) : (
                  <p className="text-xs text-[#64748b] text-center">
                    Matches the PySide6 QPainter visualizer in <span className="font-mono">jarvis/ui/visualizer.py</span>
                  </p>
                )}
              </div>
            </section>

            {/* Real codebase metrics strip */}
            <section className="grid grid-cols-2 lg:grid-cols-4 border border-[#1a2438] rounded-xl bg-[#0b111e] divide-y lg:divide-y-0 lg:divide-x divide-[#1a2438]">
              <div className="p-5 space-y-1">
                <div className="text-xs text-[#64748b]">Source files</div>
                <div className="text-2xl font-semibold font-mono text-[#e6edf7] tabular-nums">
                  {project ? project.summary.totalFiles : '—'}
                </div>
              </div>
              <div className="p-5 space-y-1">
                <div className="text-xs text-[#64748b]">Python modules</div>
                <div className="text-2xl font-semibold font-mono text-[#e6edf7] tabular-nums">
                  {project ? project.summary.pythonFiles : '—'}
                </div>
              </div>
              <div className="p-5 space-y-1">
                <div className="text-xs text-[#64748b]">Lines of code</div>
                <div className="text-2xl font-semibold font-mono text-[#e6edf7] tabular-nums">
                  {project ? project.summary.totalLines.toLocaleString() : '—'}
                </div>
              </div>
              <div className="p-5 space-y-1">
                <div className="text-xs text-[#64748b]">Archive size</div>
                <div className="text-2xl font-semibold font-mono text-[#e6edf7] tabular-nums">
                  {project ? `${(project.summary.totalBytes / 1024).toFixed(0)} KB` : '—'}
                </div>
              </div>
            </section>

            {/* Included desktop screens */}
            <section className="space-y-4">
              <h2 className="text-xl font-semibold text-[#e6edf7]">Included Desktop Screens</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-x-8 gap-y-6 border-t border-[#1a2438] pt-6">
                {[
                  ['Main Assistant', 'Conversation window, task plan view, quick actions, and live circular audio visualizer.'],
                  ['Voice Interaction', 'Wake-word toggle ("Hey Jarvis"), push-to-talk, speech interrupt, mute, and model diagnostics.'],
                  ['Conversation History', 'Search, reopen, rename, and delete past conversations stored in local SQLite.'],
                  ['Memory Management', 'Inspect, add, filter, pin, and delete long-term facts and user preferences.'],
                  ['System Monitoring', 'Live CPU, RAM, and disk sparkline graphs, process table, screenshot, and camera snapshot.'],
                  ['Developer Tools', 'Folder tree, stack detection, Git status, and direct VS Code launch.'],
                  ['Activity Logs', 'Filterable SQLite audit log recording every executed, denied, or blocked tool call.'],
                  ['Settings', 'Ollama host/model probe, Faster-Whisper, Piper .onnx voice, allowed folders, and privacy mode.'],
                ].map(([title, desc]) => (
                  <div key={title} className="space-y-1.5">
                    <h3 className="text-sm font-semibold text-[#e6edf7]">{title}</h3>
                    <p className="text-xs leading-relaxed text-[#93a4be]">{desc}</p>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}

        {tab === 'architecture' && (
          <ArchitectureView
            files={project?.files || []}
            requirements={project?.requirements || []}
            onOpenFile={openFileInExplorer}
          />
        )}

        {tab === 'source' && (
          <SourceExplorer files={project?.files || []} initialPath={explorerPath} />
        )}

        {tab === 'setup' && <SetupGuideView />}

        {tab === 'verify' && (
          <VerificationView
            result={verification}
            running={verifying}
            onRun={runVerification}
          />
        )}
      </main>

      <footer className="border-t border-[#1a2438] py-5 px-6">
        <div className="max-w-[1280px] mx-auto flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-[#64748b]">
          <span>JARVIS AI Desktop Package · Local-first Windows 10/11 assistant</span>
          <button
            type="button"
            onClick={() => setTab('setup')}
            className="hover:text-[#e6edf7] transition-colors"
          >
            Installation guide
          </button>
        </div>
      </footer>
    </div>
  );
}
