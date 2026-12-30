"""A small QR code maker for one fixed size (version 3, level L: up to 53 bytes), enough for the pairing code."""

SIZE = 29
DATA_WORDS, CHECK_WORDS = 55, 15


def _mul(a, b):  # multiply in the number field QR uses for its error correction
    r = 0
    for i in range(7, -1, -1):
        r = (r << 1) ^ ((r >> 7) * 0x11D)
        r ^= ((b >> i) & 1) * a
    return r


def _check_words(data):
    gen, root = [0] * (CHECK_WORDS - 1) + [1], 1
    for _ in range(CHECK_WORDS):
        for j in range(CHECK_WORDS):
            gen[j] = _mul(gen[j], root) ^ (gen[j + 1] if j + 1 < CHECK_WORDS else 0)
        root = _mul(root, 2)
    rem = [0] * CHECK_WORDS
    for byte in data:
        factor = byte ^ rem.pop(0)
        rem.append(0)
        rem = [r ^ _mul(g, factor) for r, g in zip(rem, gen)]
    return rem


def matrix(text):
    """Rows of '1' (dark) and '0' (light)."""
    raw = text.encode("utf-8")
    if len(raw) > 53:
        raise ValueError("too long for this QR code")
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw)
    bits += "0" * min(4, DATA_WORDS * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(DATA_WORDS - len(words))]
    stream = "".join(format(w, "08b") for w in words + _check_words(words))

    grid = [[None] * SIZE for _ in range(SIZE)]

    def put(x, y, dark):
        grid[y][x] = bool(dark)

    for i in range(SIZE):  # timing lines
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):  # the three big corner squares
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < SIZE and 0 <= cy + dy < SIZE:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    for dy in range(-2, 3):  # the small square
        for dx in range(-2, 3):
            put(22 + dx, 22 + dy, max(abs(dx), abs(dy)) != 1)

    # format information: level L, mask 0
    fmt = 0b01000
    rem = fmt
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    f = ((fmt << 10) | rem) ^ 0x5412
    bit = lambda i: (f >> i) & 1
    for i in range(6):
        put(8, i, bit(i))
    put(8, 7, bit(6))
    put(8, 8, bit(7))
    put(7, 8, bit(8))
    for i in range(9, 15):
        put(14 - i, 8, bit(i))
    for i in range(8):
        put(SIZE - 1 - i, 8, bit(i))
    for i in range(8, 15):
        put(8, SIZE - 15 + i, bit(i))
    put(8, SIZE - 8, True)

    # the data, zigzagging upwards and downwards from the bottom right
    n = 0
    for right in range(SIZE - 1, 0, -2):
        if right <= 6:
            right -= 1
        for v in range(SIZE):
            for x in (right, right - 1):
                y = SIZE - 1 - v if (right + 1) & 2 == 0 else v
                if grid[y][x] is None:
                    dark = n < len(stream) and stream[n] == "1"
                    put(x, y, dark ^ ((x + y) % 2 == 0))
                    n += 1
    return ["".join("1" if c else "0" for c in row) for row in grid]
