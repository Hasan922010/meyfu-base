import { fireEvent, render, screen } from '@testing-library/react';
import { useEffect } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { useToast } from '@/shared/lib/toast';

import { ToastProvider } from './Toaster';

function Probe({ onEffect }: { onEffect: () => void }) {
  const toast = useToast();
  useEffect(() => {
    onEffect();
  }, [toast, onEffect]);
  return (
    <button onClick={() => toast.push({ kind: 'info', title: 'Salom' })}>Push</button>
  );
}

describe('ToastProvider', () => {
  it('toast qo‘shilganda context obyekt havolasi o‘zgarmaydi', () => {
    const onEffect = vi.fn();
    render(
      <ToastProvider>
        <Probe onEffect={onEffect} />
      </ToastProvider>,
    );
    expect(onEffect).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText('Push'));
    expect(screen.getByText('Salom')).toBeInTheDocument();
    expect(onEffect).toHaveBeenCalledTimes(1);
  });
});
