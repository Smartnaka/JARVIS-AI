import { AlertTriangle, CheckCircle2, Play } from 'lucide-react';
import type { VerificationResult } from '../types';

interface VerificationViewProps {
  result: VerificationResult | null;
  running: boolean;
  onRun: () => void;
}

export function VerificationView({ result, running, onRun }: VerificationViewProps) {
  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-2xl font-semibold tracking-tight text-[#e6edf7]">Python Verification</h2>
          <p className="text-sm text-[#93a4be]">
            Executes <span className="font-mono text-[#cbd5e1]">python3 -m compileall</span> and the real{' '}
            <span className="font-mono text-[#cbd5e1]">unittest</span> suite against <span className="font-mono">jarvis_desktop/</span>.
          </p>
        </div>

        <button
          type="button"
          onClick={onRun}
          disabled={running}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 text-sm font-medium text-white bg-[#3b82f6] rounded-lg hover:bg-[#2563eb] transition-colors disabled:opacity-60 whitespace-nowrap shrink-0"
        >
          <Play className="w-4 h-4" />
          {running ? 'Running Checks...' : 'Run Verification'}
        </button>
      </div>

      {!result && !running && (
        <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-8 text-center space-y-3">
          <p className="text-sm text-[#93a4be]">
            Click <strong className="text-[#e6edf7]">Run Verification</strong> to compile every Python module, execute unit tests for SQLite memory, permissions, planner JSON extraction, file sandboxing, developer tools, and HTML parsing, and print the environment check output.
          </p>
        </div>
      )}

      {running && (
        <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-6 space-y-3">
          <div className="h-4 w-1/3 bg-[#121c30] rounded" />
          <div className="h-24 w-full bg-[#121c30] rounded" />
        </div>
      )}

      {result && !running && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-4 space-y-1">
              <div className="text-xs text-[#64748b]">Syntax compilation</div>
              <div className="flex items-center gap-2 text-sm font-semibold text-[#e6edf7]">
                {result.compileOk ? (
                  <CheckCircle2 className="w-4 h-4 text-[#22c55e]" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-[#ef4444]" />
                )}
                {result.compileOk ? 'Passed' : 'Failed'}
              </div>
            </div>
            <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-4 space-y-1">
              <div className="text-xs text-[#64748b]">Core unit tests</div>
              <div className="flex items-center gap-2 text-sm font-semibold text-[#e6edf7] tabular-nums">
                {result.testsOk ? (
                  <CheckCircle2 className="w-4 h-4 text-[#22c55e]" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-[#ef4444]" />
                )}
                {result.testsCount} tests · {result.testsOk ? 'Passed' : 'Failed'}
              </div>
            </div>
            <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-4 space-y-1">
              <div className="text-xs text-[#64748b]">Total runtime</div>
              <div className="text-sm font-semibold font-mono text-[#e6edf7] tabular-nums">
                {result.durationMs} ms
              </div>
            </div>
          </div>

          <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[#1a2438] text-xs font-medium text-[#93a4be]">
              Unit test output
            </div>
            <pre className="p-4 text-xs font-mono leading-relaxed text-[#cbd5e1] overflow-x-auto bg-[#06090f]">
              {result.testOutput || result.compileOutput}
            </pre>
          </div>

          {result.environmentCheck && (
            <div className="bg-[#0b111e] border border-[#1a2438] rounded-xl overflow-hidden">
              <div className="px-4 py-2.5 border-b border-[#1a2438] text-xs font-medium text-[#93a4be]">
                Environment diagnostic (<span className="font-mono">run.py --check</span>) — container Linux runtime
              </div>
              <pre className="p-4 text-xs font-mono leading-relaxed text-[#cbd5e1] overflow-x-auto bg-[#06090f]">
                {result.environmentCheck}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
