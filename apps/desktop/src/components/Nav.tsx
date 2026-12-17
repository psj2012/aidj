import type { ReactNode } from 'react';
import { IcGear, IcLibrary, IcMail, IcMic, IcRadio } from './icons';

export type PageKey = 'radio' | 'hosts' | 'letters' | 'library' | 'settings';

export const PAGES: { key: PageKey; icon: ReactNode; label: string }[] = [
  { key: 'radio', icon: <IcRadio />, label: '电台' },
  { key: 'hosts', icon: <IcMic />, label: '主持人' },
  { key: 'letters', icon: <IcMail />, label: '来信' },
  { key: 'library', icon: <IcLibrary />, label: '曲库' },
  { key: 'settings', icon: <IcGear />, label: '设置' },
];

interface NavProps {
  page: PageKey;
  onNavigate: (page: PageKey) => void;
}

export default function Nav({ page, onNavigate }: NavProps) {
  return (
    <nav className="nav" aria-label="主导航">
      {PAGES.map((p) => (
        <button
          key={p.key}
          type="button"
          className={page === p.key ? 'active' : ''}
          onClick={() => onNavigate(p.key)}
          aria-current={page === p.key ? 'page' : undefined}
        >
          <span className="nico" aria-hidden="true">
            {p.icon}
          </span>
          {p.label}
        </button>
      ))}
    </nav>
  );
}
