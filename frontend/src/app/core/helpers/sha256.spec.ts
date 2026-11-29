import { sha256 } from './sha256';

/** Return the hexadecimal digest of *text*. */
function hex(text: string): string {
  return Array.from(sha256(new TextEncoder().encode(text)), byte =>
    byte.toString(16).padStart(2, '0')
  ).join('');
}

describe('sha256', () => {
  it.each([
    ['', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'],
    ['abc', 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'],
    [
      'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq',
      '248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1',
    ],
  ])('matches the FIPS 180-4 test vector for %j', (input, digest) => {
    expect(hex(input)).toBe(digest);
  });

  it('matches crypto.subtle on inputs that cross the block boundaries', async () => {
    for (const size of [55, 56, 63, 64, 65, 200]) {
      const data = crypto.getRandomValues(new Uint8Array(size));
      const expected = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
      expect(sha256(data)).toEqual(expected);
    }
  });
});
