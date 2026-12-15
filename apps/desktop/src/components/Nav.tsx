export type PageKey = 'radio' | 'hosts' | 'letters' | 'library' | 'settings';

export const PAGES: { key: PageKey; icon: string; label: string }[] = [
  { key: 'radio', icon: '🎙', label: '电台' },
  { key: 'hosts', icon: '🎤', label: '主持人' },
  { key: 'letters', icon: '✉️', label: '来信' },
  { key: 'library', icon: '🎵', label: '曲库' },
  { key: 'settings', icon: '⚙️', label: '设置' },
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
          <span className="ico" aria-hidden="true">
            {p.icon}
          </span>
          {p.label}
        </button>
      ))}
    </nav>
  );
}
