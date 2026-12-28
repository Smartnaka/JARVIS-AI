import { useEffect, useRef } from 'react';
import type { VisualizerMode } from '../types';

interface AudioVisualizerCanvasProps {
  mode: VisualizerMode;
  level: number;
  size?: number;
}

const MODE_LABELS: Record<VisualizerMode, string> = {
  ready: 'READY',
  listening: 'LISTENING',
  thinking: 'THINKING',
  speaking: 'SPEAKING',
  muted: 'MUTED',
};

const MODE_RGB: Record<VisualizerMode, [number, number, number]> = {
  ready: [59, 130, 246],
  listening: [96, 165, 250],
  thinking: [147, 197, 253],
  speaking: [56, 189, 248],
  muted: [71, 85, 105],
};

export function AudioVisualizerCanvas({ mode, level, size = 280 }: AudioVisualizerCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef({ mode, level });

  useEffect(() => {
    stateRef.current = { mode, level };
  }, [mode, level]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let frameId = 0;
    let phase = 0;
    let smoothedLevel = 0;
    const bars = 68;

    const draw = () => {
      const { mode: currentMode, level: targetLevel } = stateRef.current;
      const [r, g, b] = MODE_RGB[currentMode];

      if (targetLevel > smoothedLevel) {
        smoothedLevel += (targetLevel - smoothedLevel) * 0.42;
      } else {
        smoothedLevel += (targetLevel - smoothedLevel) * 0.14;
      }

      if (!prefersReduced) {
        const speed =
          currentMode === 'listening'
            ? 0.048
            : currentMode === 'speaking'
              ? 0.042
              : currentMode === 'thinking'
                ? 0.036
                : currentMode === 'muted'
                  ? 0
                  : 0.012;
        phase = (phase + speed) % (Math.PI * 2);
      }

      ctx.clearRect(0, 0, size, size);
      const cx = size / 2;
      const cy = size / 2;
      const baseR = size * 0.285;

      // Ambient halo
      const haloR = baseR * (1.72 + smoothedLevel * 0.5);
      const halo = ctx.createRadialGradient(cx, cy, baseR * 0.35, cx, cy, haloR);
      const haloAlpha = currentMode === 'muted' ? 0.08 : 0.24;
      halo.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${haloAlpha})`);
      halo.addColorStop(0.55, `rgba(${r}, ${g}, ${b}, ${haloAlpha * 0.32})`);
      halo.addColorStop(1, 'rgba(6, 9, 15, 0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, haloR, 0, Math.PI * 2);
      ctx.fill();

      // Outer structural hairline ring
      ctx.strokeStyle = 'rgba(30, 44, 69, 0.9)';
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.4, 0, Math.PI * 2);
      ctx.stroke();

      // Dual rotating arcs
      ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, 0.72)`;
      ctx.lineWidth = 2;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.24, phase, phase + Math.PI * 0.44);
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.24, phase + Math.PI, phase + Math.PI * 1.32);
      ctx.stroke();

      // Reactive radial waveform bars (mirrors jarvis/ui/visualizer.py QPainter math)
      const innerR = baseR * 0.96;
      const ambient =
        currentMode === 'muted' ? 0 : currentMode === 'thinking' || currentMode === 'listening' ? 0.055 : 0.02;

      ctx.strokeStyle = `rgb(${r}, ${g}, ${b})`;
      ctx.lineWidth = 1.85;
      for (let i = 0; i < bars; i++) {
        const angle = (i / bars) * Math.PI * 2;
        const wave =
          0.55 * Math.sin(angle * 4 + phase * 2.1) + 0.45 * Math.cos(angle * 7 - phase * 1.5);
        let mag = ambient + smoothedLevel * (0.28 + 0.16 * Math.abs(wave));
        if (currentMode === 'thinking') {
          mag += 0.07 * (0.5 + 0.5 * Math.sin(angle * 2 - phase * 3));
        }
        const len = baseR * (0.09 + mag);
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(angle) * innerR, cy + Math.sin(angle) * innerR);
        ctx.lineTo(cx + Math.cos(angle) * (innerR + len), cy + Math.sin(angle) * (innerR + len));
        ctx.stroke();
      }

      // Inner obsidian core
      ctx.fillStyle = '#070b14';
      ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, 0.52)`;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 0.78, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Center state label
      ctx.fillStyle = '#e6edf7';
      ctx.font = '600 12px "Outfit", ui-sans-serif, system-ui, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(MODE_LABELS[currentMode], cx, cy);

      frameId = window.requestAnimationFrame(draw);
    };

    frameId = window.requestAnimationFrame(draw);
    return () => window.cancelAnimationFrame(frameId);
  }, [size]);

  return (
    <canvas
      ref={canvasRef}
      style={{ width: size, height: size }}
      className="block select-none"
      aria-label={`Circular audio visualizer showing ${mode} state`}
    />
  );
}
