export interface ProjectFileEntry {
  path: string;
  name: string;
  directory: string;
  extension: string;
  sizeBytes: number;
  lines: number;
}

export interface RequirementItem {
  name: string;
  spec: string;
  group: string;
}

export interface ProjectTreeResponse {
  rootName: string;
  files: ProjectFileEntry[];
  summary: {
    totalFiles: number;
    pythonFiles: number;
    totalLines: number;
    totalBytes: number;
  };
  requirements: RequirementItem[];
}

export interface ProjectFileResponse {
  path: string;
  name: string;
  lines: number;
  sizeBytes: number;
  content: string;
}

export interface VerificationResult {
  compileOk: boolean;
  compileOutput: string;
  testsOk: boolean;
  exitCode: number;
  testsCount: number;
  testDurationSec: number;
  testOutput: string;
  environmentCheck: string;
  durationMs: number;
  timestamp: string;
}

export type VisualizerMode = 'ready' | 'listening' | 'thinking' | 'speaking' | 'muted';
