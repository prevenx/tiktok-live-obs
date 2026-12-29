"""A small QR code encoder (byte mode, error correction level L) that writes a PNG.

Only the standard library, so the login QR needs nothing extra on any system.
"""
import struct
import zlib

# per version 1..40, level L: error-correction bytes per block, and number of blocks
ECC = (0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
       28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30)
BLOCKS = (0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
          8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25)
MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3,
         lambda x, y: (x // 3 + y // 2) % 2, lambda x, y: x * y % 2 + x * y % 3,
         lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _codewords(version):
    modules = (16 * version + 128) * version + 64
    if version >= 2:
        align = version // 7 + 2
        modules -= (25 * align - 10) * align - 55
        if version >= 7:
            modules -= 36
    return modules // 8


def capacity(version):
    """How many bytes of text fit in this version."""
    data = _codewords(version) - ECC[version] * BLOCKS[version]
    return (data * 8 - 4 - (8 if version < 10 else 16)) // 8


def _multiply(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _error_correction(data, degree):
    divisor = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            divisor[j] = _multiply(divisor[j], root)
            if j + 1 < degree:
                divisor[j] ^= divisor[j + 1]
        root = _multiply(root, 2)
    rest = [0] * degree
    for byte in data:
        factor = byte ^ rest.pop(0)
        rest.append(0)
        for i, coefficient in enumerate(divisor):
            rest[i] ^= _multiply(coefficient, factor)
    return rest


def _payload(text, version):
    total = _codewords(version)
    size = total - ECC[version] * BLOCKS[version]
    bits = "0100" + format(len(text), "08b" if version < 10 else "016b")
    bits += "".join(format(byte, "08b") for byte in text)
    bits += "0" * min(4, size * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [0xEC, 0x11] * size
    data = data[:size]
    # split into blocks (the last ones are one byte longer), then interleave
    count, ecc = BLOCKS[version], ECC[version]
    short, length = count - total % count, total // count - ecc
    blocks, at = [], 0
    for i in range(count):
        block = data[at:at + length + (i >= short)]
        at += len(block)
        blocks.append((block, _error_correction(block, ecc)))
    out = [b[i] for i in range(length + 1) for b, _ in blocks if i < len(b)]
    out += [e[i] for i in range(ecc) for _, e in blocks]
    return out


def matrix(text):
    """The QR code for text (bytes) as rows of booleans, True = dark."""
    version = next((v for v in range(1, 41) if len(text) <= capacity(v)), None)
    if version is None:
        raise ValueError("teks terlalu panjang untuk kode QR")
    size = version * 4 + 17
    dark = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, value):
        dark[y][x], fixed[y][x] = bool(value), True

    def format_bits(mask):
        data = 1 << 3 | mask  # 1 = level L
        rest = data
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (data << 10 | rest) ^ 0x5412
        bit = [(bits >> i) & 1 for i in range(15)]
        for i in range(6):
            put(8, i, bit[i])
        put(8, 7, bit[6])
        put(8, 8, bit[7])
        put(7, 8, bit[8])
        for i in range(9, 15):
            put(14 - i, 8, bit[i])
        for i in range(8):
            put(size - 1 - i, 8, bit[i])
        for i in range(8, 15):
            put(8, size - 15 + i, bit[i])
        put(8, size - 8, True)

    for i in range(size):  # timing lines
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):  # the three corner squares
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if version > 1:  # alignment squares
        align = version // 7 + 2
        step = (version * 8 + align * 3 + 5) // (align * 4 - 4) * 2
        places = [6] + sorted(size - 7 - i * step for i in range(align - 1))
        corners = {(6, 6), (6, places[-1]), (places[-1], 6)}
        for cx in places:
            for cy in places:
                if (cx, cy) not in corners:
                    for dy in range(-2, 3):
                        for dx in range(-2, 3):
                            put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    format_bits(0)  # reserves the space
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
        bits = version << 12 | rest
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            put(a, b, (bits >> i) & 1)
            put(b, a, (bits >> i) & 1)

    data = _payload(text, version)
    i = 0
    for right in range(size - 1, 0, -2):  # zigzag, two columns at a time
        if right <= 6:
            right -= 1
        for step_ in range(size):
            y = size - 1 - step_ if (right + 1) & 2 == 0 else step_
            for x in (right, right - 1):
                if not fixed[y][x] and i < len(data) * 8:
                    dark[y][x] = bool(data[i >> 3] >> (7 - (i & 7)) & 1)
                    i += 1

    def masked(mask):
        format_bits(mask)
        return [[dark[y][x] ^ (not fixed[y][x] and MASKS[mask](x, y) == 0) for x in range(size)]
                for y in range(size)]

    def penalty(rows):  # prefer the pattern that is easiest to scan
        score = 0
        for line in [*rows, *zip(*rows)]:
            text_line = "".join("1" if m else "0" for m in line)
            for run in text_line.replace("01", "0 1").replace("10", "1 0").split():
                if len(run) >= 5:
                    score += len(run) - 2
            score += 40 * (text_line.count("00001011101") + text_line.count("10111010000"))
        for y in range(size - 1):
            for x in range(size - 1):
                if rows[y][x] == rows[y][x + 1] == rows[y + 1][x] == rows[y + 1][x + 1]:
                    score += 3
        total = sum(map(sum, rows))
        return score + abs(total * 20 - size * size * 10) // (size * size) * 10

    return min((masked(m) for m in range(8)), key=penalty)


def png(text, scale=4, border=4):
    """A black-on-white PNG of the QR code for text (bytes)."""
    rows = matrix(text)
    width = (len(rows) + 2 * border) * scale
    white = b"\x00" + b"\xff" * width
    lines = [white] * (border * scale)
    for row in rows:
        pixels = b"".join((b"\x00" if m else b"\xff") * scale for m in row)
        edge = b"\xff" * (border * scale)
        lines += [b"\x00" + edge + pixels + edge] * scale
    lines += [white] * (border * scale)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(lines))) + chunk(b"IEND", b""))
