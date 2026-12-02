import { fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import App from './App';

test('presents all slides and supports keyboard and direct navigation', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      letture: 0,
      scritture: 0,
      incoerenti: 0,
      violazioni: 0,
      titolo: 0,
      autore: 0,
      dentro_l: [],
      dentro_s: [],
      media_l: 0,
      media_s: 0,
      max_s: 0,
      attivo: false,
      in_pausa: false,
      tempo: 0,
      traccia: [],
      eventi: [],
      riepilogo: null,
      velocita: 1,
    }),
  }));
  const { unmount } = render(<App />);

  try {
    expect(screen.getByRole('heading', { name: /biblioteca digitale/i })).toBeDefined();
    expect(screen.getAllByRole('button', { name: /vai alla slide/i })).toHaveLength(21);

    fireEvent.keyDown(document, { key: 'ArrowRight' });
    expect(screen.getByRole('heading', { name: /una biblioteca, molti accessi/i })).toBeDefined();

    fireEvent.keyDown(document, { key: 'ArrowRight' });
    expect(screen.getByRole('heading', { name: /lettori e scrittori/i })).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: /vai alla slide 4/i }));
    expect(screen.getByRole('img', { name: /estratto dalla slide di sintesi/i })).toBeDefined();

    fireEvent.keyDown(document, { key: 'End' });
    expect(screen.getByRole('heading', { name: /la biblioteca in azione/i })).toBeDefined();
    expect(screen.getByRole('region', { name: /applicazione python/i })).toBeDefined();
    expect(await screen.findByText('PRONTA')).toBeDefined();
    expect(screen.getByRole('button', { name: /avvia/i })).toBeDefined();
    expect(screen.getByRole('combobox', { name: /strategia di sincronizzazione/i })).toBeDefined();
    expect(screen.getByRole('button', { name: /slide successiva/i }).disabled).toBe(true);
  } finally {
    unmount();
    vi.unstubAllGlobals();
  }
});

test('shows an explicit connection error if the Python app is unavailable', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Python non raggiungibile.')));
  const { unmount } = render(<App />);

  fireEvent.keyDown(document, { key: 'End' });

  try {
    expect((await screen.findByRole('alert')).textContent).toContain('Python non raggiungibile.');
  } finally {
    unmount();
    vi.unstubAllGlobals();
  }
});
