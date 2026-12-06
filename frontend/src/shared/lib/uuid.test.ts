import { describe, expect, it, vi } from 'vitest';

import { generateUuid } from './uuid';

const UUID_V4_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

describe('generateUuid — HTTP va HTTPS kontekstlar', () => {
  it('crypto.randomUUID mavjud bo‘lmaganda ham (HTTP) v4 UUID qaytaradi', () => {
    const originalCrypto = globalThis.crypto;
    vi.stubGlobal('crypto', {
      getRandomValues: (arr: Uint8Array) => originalCrypto.getRandomValues(arr),
    });
    try {
      expect(generateUuid()).toMatch(UUID_V4_RE);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
