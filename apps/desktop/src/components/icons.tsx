import type { SVGProps } from 'react';

type IconProps = SVGProps<SVGSVGElement>;

function Stroke({ children, ...p }: IconProps) {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...p}
    >
      {children}
    </svg>
  );
}

function Fill({ children, ...p }: IconProps) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" {...p}>
      {children}
    </svg>
  );
}

/* ------------------------------ 品牌 / 导航 ------------------------------ */

export const IcHeadphones = (p: IconProps) => (
  <Stroke strokeWidth="2" {...p}>
    <path d="M4 14a8 8 0 0 1 16 0" />
    <rect x="3" y="14" width="4" height="6" rx="1.6" />
    <rect x="17" y="14" width="4" height="6" rx="1.6" />
  </Stroke>
);

export const IcRadio = (p: IconProps) => (
  <Stroke {...p}>
    <circle cx="12" cy="12" r="8.5" />
    <circle cx="12" cy="12" r="2.6" />
    <path d="M12 3.5v5.9" />
  </Stroke>
);

export const IcMic = (p: IconProps) => (
  <Stroke {...p}>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path d="M5 11a7 7 0 0 0 14 0M12 18v3M8.5 21h7" />
  </Stroke>
);

export const IcMail = (p: IconProps) => (
  <Stroke {...p}>
    <rect x="3" y="5" width="18" height="14" rx="3" />
    <path d="M4 7.5l8 5.5 8-5.5" />
  </Stroke>
);

export const IcLibrary = (p: IconProps) => (
  <Stroke {...p}>
    <path d="M5 5v14M9.5 5v14M14 6.5l5.5 12" />
  </Stroke>
);

export const IcGear = (p: IconProps) => (
  <Stroke {...p}>
    <circle cx="12" cy="12" r="3.1" />
    <path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.4 5.4l1.7 1.7M16.9 16.9l1.7 1.7M18.6 5.4l-1.7 1.7M7.1 16.9l-1.7 1.7" />
  </Stroke>
);

/* ------------------------------ 顶栏 / 主题 ------------------------------ */

export const IcSun = (p: IconProps) => (
  <Stroke {...p}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M18.8 5.2l-1.4 1.4M6.6 17.4l-1.4 1.4" />
  </Stroke>
);

export const IcMoon = (p: IconProps) => (
  <Stroke {...p}>
    <path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z" />
  </Stroke>
);

export const IcVolume = (p: IconProps) => (
  <Stroke {...p}>
    <path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" />
    <path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />
  </Stroke>
);

export const IcMute = (p: IconProps) => (
  <Stroke {...p}>
    <path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" />
    <path d="M16 9.5l5 5M21 9.5l-5 5" />
  </Stroke>
);

/* ------------------------------ 播放控制 ------------------------------ */

export const IcPlay = (p: IconProps) => (
  <Fill {...p}>
    <path d="M8 5.2v13.6L19.2 12z" />
  </Fill>
);

export const IcPause = (p: IconProps) => (
  <Fill {...p}>
    <rect x="6" y="4.5" width="4" height="15" rx="1" />
    <rect x="14" y="4.5" width="4" height="15" rx="1" />
  </Fill>
);

export const IcNext = (p: IconProps) => (
  <Fill {...p}>
    <path d="M5 5l10 7-10 7z" />
    <rect x="17" y="5" width="2.4" height="14" rx="1" />
  </Fill>
);

export const IcSkip = (p: IconProps) => (
  <Fill {...p}>
    <path d="M5 5l9 7-9 7z" />
    <rect x="16.5" y="5" width="2.4" height="14" rx="1" />
  </Fill>
);

export const IcExport = (p: IconProps) => (
  <Stroke {...p}>
    <path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19h14" />
  </Stroke>
);

/** 台标：电台电波 */
export const IcSignal = (p: IconProps) => (
  <Stroke {...p}>
    <circle cx="12" cy="12" r="2.4" />
    <path d="M7.7 7.7a6.1 6.1 0 0 0 0 8.6M16.3 7.7a6.1 6.1 0 0 1 0 8.6M4.9 4.9a10 10 0 0 0 0 14.2M19.1 4.9a10 10 0 0 1 0 14.2" />
  </Stroke>
);

/** 报时：时钟 */
export const IcClock = (p: IconProps) => (
  <Stroke {...p}>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </Stroke>
);
