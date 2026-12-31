/** A QR code for a short address: bytes, error correction "L", versions 1 to 5, which need one block only. */
const DATA = [19, 34, 55, 80, 108];
const CHECK = [7, 10, 15, 20, 26];

const EXP: number[] = [];
const LOG: number[] = [];
for (let i = 0, x = 1; i < 255; i++) {
  EXP[i] = x;
  LOG[x] = i;
  x = x & 128 ? (x << 1) ^ 0x11d : x << 1;
}
const times = (a: number, b: number) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);

function checkBytes(data: number[], count: number): number[] {
  let factor = [1];
  for (let i = 0; i < count; i++) {
    const next = [...factor, 0];
    factor.forEach((c, at) => (next[at + 1] ^= times(c, EXP[i])));
    factor = next;
  }
  const rest = [...data, ...Array<number>(count).fill(0)];
  for (let i = 0; i < data.length; i++) {
    const lead = rest[i];
    factor.forEach((c, at) => (rest[i + at] ^= times(c, lead)));
  }
  return rest.slice(data.length);
}

/** The squares of the code, row by row. True is dark. */
export function qr(text: string): boolean[][] {
  const bytes = [...new TextEncoder().encode(text)];
  const version = DATA.findIndex((room) => bytes.length + 2 <= room) + 1;
  if (!version) throw new Error("This address is too long for the code.");
  const room = DATA[version - 1];
  const size = 17 + 4 * version;

  // "Bytes" is 0100, then the length, the text, and the end. Two bytes take turns to fill what is left.
  const bits = [0, 1, 0, 0];
  const put = (value: number, length: number) => {
    for (let i = length - 1; i >= 0; i--) bits.push((value >> i) & 1);
  };
  put(bytes.length, 8);
  bytes.forEach((byte) => put(byte, 8));
  put(0, 4);
  const words = Array.from({ length: bits.length / 8 }, (_, i) => bits.slice(i * 8, i * 8 + 8).reduce((sum, bit) => sum * 2 + bit, 0));
  for (let i = 0; words.length < room; i++) words.push(i % 2 ? 0x11 : 0xec);
  const stream = [...words, ...checkBytes(words, CHECK[version - 1])].flatMap((word) => Array.from({ length: 8 }, (_, i) => (word >> (7 - i)) & 1));

  const grid: Array<Array<boolean | null>> = Array.from({ length: size }, () => Array<boolean | null>(size).fill(null));
  const set = (row: number, column: number, dark: boolean) => {
    if (row >= 0 && column >= 0 && row < size && column < size) grid[row][column] = dark;
  };
  const eye = (row: number, column: number, reach: number) => {
    for (let r = -reach; r <= reach; r++)
      for (let c = -reach; c <= reach; c++) {
        const ring = Math.max(Math.abs(r), Math.abs(c));
        set(row + r, column + c, ring !== 4 && (reach === 2 ? ring !== 1 : ring !== 2));
      }
  };
  for (let i = 0; i < size; i++) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  eye(3, 3, 4);
  eye(3, size - 4, 4);
  eye(size - 4, 3, 4);
  if (version > 1) eye(size - 7, size - 7, 2);

  // Level L with mask 0, as the standard writes it: 111011111000100.
  const format = 0b111011111000100;
  for (let i = 0; i < 15; i++) {
    const dark = ((format >> i) & 1) === 1;
    if (i < 6) set(i, 8, dark);
    else if (i < 8) set(i + 1, 8, dark);
    else set(size - 15 + i, 8, dark);
    if (i < 8) set(8, size - 1 - i, dark);
    else if (i === 8) set(8, 7, dark);
    else set(8, 14 - i, dark);
  }
  set(size - 8, 8, true);

  let at = 0;
  let up = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step++) {
      const row = up ? size - 1 - step : step;
      for (const column of [right, right - 1]) {
        if (grid[row][column] !== null) continue;
        grid[row][column] = (stream[at++] === 1) !== ((row + column) % 2 === 0);
      }
    }
    up = !up;
  }
  return grid as boolean[][];
}
