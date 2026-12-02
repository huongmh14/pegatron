"""ELF -> UF2 cho RP2350 (Pico 2 W) khi Smart App Control chan picotool.exe.

Tai tao dinh dang 'picotool uf2 convert': block dau RP2350-E10 (family absolute, 0x10FFFF00)
roi cac trang 256 byte family rp2350-arm-s.
  python tools/elf2uf2.py build/BangTaiPhanLoai.elf build/BangTaiPhanLoai.uf2
  python tools/elf2uf2.py --check build/TestToFKalman.elf build/TestToFKalman.uf2  # so voi file picotool
Nap: giu BOOTSEL, cam USB, chep file .uf2 vao o RP2350.
"""
import struct
import sys

MAGIC0, MAGIC1, MAGIC_END = 0x0A324655, 0x9E5D5157, 0x0AB16F30
FAM_RP2350_ARM_S, FAM_ABSOLUTE = 0xE48BFF59, 0xE48BFF57
FLAG_FAMILY, FLAG_EXT = 0x2000, 0x8000
PAGE = 256
FLASH = (0x10000000, 0x12000000)


def load_pages(path):
    e = open(path, 'rb').read()
    if e[:4] != b'\x7fELF' or e[4] != 1 or e[5] != 1:
        raise SystemExit(f'{path}: can ELF32 little-endian')
    phoff, = struct.unpack_from('<I', e, 0x1C)
    phentsize, phnum = struct.unpack_from('<HH', e, 0x2A)
    pages = {}
    for i in range(phnum):
        p_type, off, _vaddr, paddr, filesz = struct.unpack_from('<5I', e, phoff + i * phentsize)
        if p_type != 1 or filesz == 0:  # PT_LOAD co du lieu
            continue
        if not (FLASH[0] <= paddr and paddr + filesz <= FLASH[1]):
            raise SystemExit(f'segment ngoai flash: {paddr:#x}+{filesz:#x}')
        data, addr = e[off:off + filesz], paddr
        while data:
            page = addr & ~(PAGE - 1)
            o = addr - page
            n = min(PAGE - o, len(data))
            pages.setdefault(page, bytearray(PAGE))[o:o + n] = data[:n]
            addr, data = addr + n, data[n:]
    return pages


def block(addr, payload, bno, nb, fam, flags, extra=b''):
    data = bytes(payload) + extra
    return (struct.pack('<8I', MAGIC0, MAGIC1, flags, addr, PAGE, bno, nb, fam)
            + data + bytes(476 - len(data)) + struct.pack('<I', MAGIC_END))


def elf_to_uf2(path):
    pages = load_pages(path)
    out = [block(0x10FFFF00, b'\xef' * PAGE, 0, 2, FAM_ABSOLUTE, FLAG_FAMILY | FLAG_EXT,
                 bytes.fromhex('04e35799'))]  # RP2350-E10 workaround, nhu picotool
    for i, addr in enumerate(sorted(pages)):
        out.append(block(addr, pages[addr], i, len(pages), FAM_RP2350_ARM_S, FLAG_FAMILY))
    return b''.join(out), len(pages)


def main(argv):
    check = argv[:1] == ['--check']
    if check:
        argv = argv[1:]
    if len(argv) != 2:
        raise SystemExit(__doc__)
    uf2, n = elf_to_uf2(argv[0])
    if check:
        ref = open(argv[1], 'rb').read()
        if uf2 == ref:
            print(f'KHOP picotool: {n} trang, {len(uf2)} byte')
            return 0
        diff = next((i for i in range(min(len(uf2), len(ref))) if uf2[i] != ref[i]), min(len(uf2), len(ref)))
        print(f'KHAC picotool tai byte {diff} (block {diff // 512}); {len(uf2)} vs {len(ref)} byte')
        return 1
    open(argv[1], 'wb').write(uf2)
    print(f'{argv[1]}: {n} trang, {len(uf2)} byte')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
