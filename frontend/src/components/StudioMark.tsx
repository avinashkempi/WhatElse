export function StudioMark() {
  return <span className="studio-mark">
    <svg width="33" height="32" viewBox="0 0 33 32" fill="none" stroke="currentColor"
      strokeWidth="3.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 14v4m6-9v14m6-19v24m6-18v8" />
      <path d="m20 23 3 3 8-12" className="brand-stroke" />
    </svg>
    WhatElse
  </span>;
}

// Decorative until recording starts. The timer supplies the actual recording state.
export function Waveform({ recording }: { recording: boolean }) {
  return <svg className="soundprint" viewBox="0 0 800 120" preserveAspectRatio="none"
      data-live={recording} aria-hidden="true">
    {Array.from({length: 132}, (_, index) => {
      const x = 7 + index * 6;
      const d = Math.abs(x - 400);
      if (d < 76) return null;
      const peak = (center: number, width: number) => Math.exp(-(((x - center) / width) ** 2));
      const envelope = 4 + 28*peak(110,24) + 56*peak(202,44) + 93*peak(282,25)
        + 54*peak(513,29) + 86*peak(580,39) + 42*peak(685,27) + 15*peak(741,14);
      const height = Math.max(2, envelope * (0.64 + 0.28*Math.sin(x*1.82) + 0.18*Math.cos(x*0.34)));
      return <path key={index} d={`M${x} ${60-height/2}v${height}`}
        opacity={Math.min(1, (400-d)/96 + 0.12)} style={{animationDelay: `-${index*113}ms`}} />;
    })}
  </svg>;
}
