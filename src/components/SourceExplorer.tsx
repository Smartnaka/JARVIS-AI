import { Check, Copy, FileCode2, Search } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import type { ProjectFileEntry, ProjectFileResponse } from '../types';

interface SourceExplorerProps {
  files: ProjectFileEntry[];
  initialPath?: string;
}

export function SourceExplorer({ files, initialPath }: SourceExplorerProps) {
  const [search, setSearch] = useState('');
  const [selectedPath, setSelectedPath] = useState<string>(initialPath || 'run.py');
  const [fileData, setFileData] = useState<ProjectFileResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (initialPath) {
      setSelectedPath(initialPath);
    }
  }, [initialPath]);

  useEffect(() => {
    if (!files.length) return;
    if (!files.some((f) => f.path === selectedPath)) {
      setSelectedPath(files[0].path);
    }
  }, [files, selectedPath]);

  useEffect(() => {
    if (!selectedPath) return;
    let active = true;
    setLoading(true);
    setError('');
    fetch(`/api/project/file?path=${encodeURIComponent(selectedPath)}`)
      .then(async (res) => {
        if (!res.ok) {
          const errBody = await res.json().catch(() => ({ error: 'Unable to load file' }));
          throw new Error(errBody.error || 'Unable to load file');
        }
        return res.json() as Promise<ProjectFileResponse>;
      })
      .then((data) => {
        if (active) setFileData(data);
      })
      .catch((err: Error) => {
        if (active) {
          setError(err.message);
          setFileData(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedPath]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return files;
    return files.filter((f) => f.path.toLowerCase().includes(q));
  }, [files, search]);

  const grouped = useMemo(() => {
    const map = new Map<string, ProjectFileEntry[]>();
    for (const file of filtered) {
      const group = file.directory || 'Root';
      const list = map.get(group) || [];
      list.push(file);
      map.set(group, list);
    }
    return Array.from(map.entries());
  }, [filtered]);

  const handleCopy = async () => {
    if (!fileData) return;
    await navigator.clipboard.writeText(fileData.content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const lines = useMemo(() => (fileData ? fileData.content.split(/\r?\n/) : []), [fileData]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2">
        <h2 className="text-2xl font-semibold tracking-tight text-[#e6edf7]">Source Explorer</h2>
        <p className="text-sm text-[#93a4be]">
          Inspect every module inside <span className="font-mono text-[#c5d3e8]">jarvis_desktop/</span> directly from disk.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[290px_minmax(0,1fr)] gap-4 min-h-[600px]">
        <aside className="bg-[#0b111e] border border-[#1a2438] rounded-xl p-4 flex flex-col gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-[#64748b] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter files..."
              className="w-full bg-[#06090f] border border-[#1a2438] rounded-lg pl-9 pr-3 py-2 text-sm text-[#e6edf7] placeholder:text-[#64748b] focus:outline-none focus:border-[#3b82f6]"
            />
          </div>

          <div className="overflow-y-auto flex-1 max-h-[540px] space-y-4 pr-1">
            {grouped.length === 0 ? (
              <p className="text-xs text-[#64748b] px-2 py-4">No files match "{search}".</p>
            ) : (
              grouped.map(([group, entries]) => (
                <div key={group} className="space-y-1">
                  <div className="px-2 text-xs font-medium text-[#64748b] truncate">{group}</div>
                  {entries.map((entry) => {
                    const isActive = entry.path === selectedPath;
                    return (
                      <button
                        key={entry.path}
                        type="button"
                        onClick={() => setSelectedPath(entry.path)}
                        className={`w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-left text-xs transition-colors whitespace-nowrap ${
                          isActive
                            ? 'bg-[#122038] text-[#e6edf7]'
                            : 'text-[#93a4be] hover:bg-[#0f172a] hover:text-[#e6edf7]'
                        }`}
                      >
                        <span className="flex items-center gap-2 min-w-0">
                          <FileCode2 className="w-3.5 h-3.5 shrink-0 text-[#60a5fa]" />
                          <span className="truncate font-mono">{entry.name}</span>
                        </span>
                        <span className="text-[#64748b] tabular-nums shrink-0">{entry.lines}</span>
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>
        </aside>

        <section className="bg-[#0b111e] border border-[#1a2438] rounded-xl flex flex-col min-w-0 overflow-hidden">
          <div className="flex items-center justify-between gap-4 px-5 py-3 border-b border-[#1a2438]">
            <div className="min-w-0">
              <div className="font-mono text-sm text-[#e6edf7] truncate">
                {fileData?.path || selectedPath}
              </div>
              {fileData && (
                <div className="text-xs text-[#64748b] tabular-nums">
                  {fileData.lines} lines · {(fileData.sizeBytes / 1024).toFixed(1)} KB
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={handleCopy}
              disabled={!fileData}
              className="inline-flex items-center gap-2 px-3 py-1.5 text-xs font-medium text-[#e6edf7] bg-[#0f172a] border border-[#25344f] rounded-lg hover:border-[#3b82f6] transition-colors disabled:opacity-40 whitespace-nowrap shrink-0"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-[#60a5fa]" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? 'Copied' : 'Copy File'}
            </button>
          </div>

          <div className="flex-1 overflow-auto max-h-[580px] bg-[#070b14]">
            {loading && (
              <div className="p-6 space-y-2">
                <div className="h-4 w-2/3 bg-[#121c30] rounded" />
                <div className="h-4 w-1/2 bg-[#121c30] rounded" />
                <div className="h-4 w-5/6 bg-[#121c30] rounded" />
              </div>
            )}
            {!loading && error && (
              <div className="p-6 text-sm text-[#f87171]">{error}</div>
            )}
            {!loading && !error && fileData && (
              <pre className="p-4 text-[12.5px] leading-6 font-mono text-[#d8e3f4] tabular-nums">
                {lines.map((line, i) => (
                  <div key={i} className="grid grid-cols-[44px_minmax(0,1fr)] gap-4 hover:bg-[#0d1526]">
                    <span className="text-right text-[#475569] select-none">{i + 1}</span>
                    <code className="whitespace-pre overflow-x-visible">{line || ' '}</code>
                  </div>
                ))}
              </pre>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
