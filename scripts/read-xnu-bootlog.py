#!/usr/bin/env python3
"""Decode a raw dump of the realme Neo7 xnu-partition Log window.

The window is the SHNGROOT manifest's "Log" region: 32 MiB (8192 x 4096-byte
blocks) starting at xnu partition block 16777472, absolute 4096-byte LBA
119648512.  Capture it on device or in recovery with literal block numbers
(32-bit device shells truncate the large division):

  dd if=/dev/block/by-name/xnu bs=4096 skip=16777472 count=8192 of=/tmp/log.bin
  python3 scripts/read-xnu-bootlog.py --decode /tmp/log.bin --out build/xnu-log

The format is the UniXNU SHLOG001 v5 layout written by
osfmk/kern/realme_neo7_bootlog.c (header block 0, msg blocks 1..32, text slots
of 16 blocks from block 33) and is decoded by the same rules as
UniXNU-sheng/scripts/read-sheng-log.py.
"""
import argparse
import struct
from pathlib import Path

BLOCK = 4096
HEADER = struct.Struct('<8sIIQQ8I6I32s')
FIELDS = ('magic', 'version', 'header_bytes', 'boot_id', 'first_lba',
          'window_blocks', 'msg_first', 'msg_blocks', 'msg_bytes',
          'slot_first', 'slot_blocks', 'slot_count', 'slots_written',
          'uptime_s', 'rounds', 'write_errors', 'gpt_open', 'gpt_last',
          'state', 'tag')
EXPORT = struct.Struct('<4I')
EXPORT_FIELDS = ('export_first', 'export_blocks', 'export_bytes', 'export_generation')
EXPORT3 = struct.Struct('<I')
DIAG4 = struct.Struct('<II')
MSG5 = struct.Struct('<4I')


def parse_header(blob):
    if len(blob) < BLOCK:
        raise SystemExit('log window too short')
    h = dict(zip(FIELDS, HEADER.unpack_from(blob)))
    if h['version'] >= 2:
        h.update(zip(EXPORT_FIELDS, EXPORT.unpack_from(blob, HEADER.size)))
    if h['version'] >= 3:
        (h['export_below'],) = EXPORT3.unpack_from(blob, HEADER.size + EXPORT.size)
    if h['version'] >= 4:
        h['diag_first'], h['diag_bytes'] = DIAG4.unpack_from(
            blob, HEADER.size + EXPORT.size + EXPORT3.size)
    if h['version'] >= 5:
        h['msg_mode'], h['msg_resyncs'], lo, hi = MSG5.unpack_from(
            blob, HEADER.size + EXPORT.size + EXPORT3.size + DIAG4.size)
        h['msg_head'] = lo | (hi << 32)
    return h


def decode(blob, out):
    h = parse_header(blob)
    if h['magic'] != b'SHLOG001':
        raise SystemExit(f"no SHLOG001 header (magic {h['magic']!r})")
    tag = h['tag'].split(b'\0', 1)[0].decode(errors='replace') or 'untagged'
    run = out / f'{tag}-{h["boot_id"]:x}'
    run.mkdir(parents=True, exist_ok=True)
    (run / 'log.bin').write_bytes(blob)
    lines = []
    for key, value in h.items():
        if isinstance(value, bytes):
            value = value.split(b'\0', 1)[0].decode(errors='replace')
        lines.append(f'{key}={value}')
    (run / 'header.txt').write_text('\n'.join(lines) + '\n')

    area = blob[h['msg_first'] * BLOCK:(h['msg_first'] + h['msg_blocks']) * BLOCK]
    if h.get('msg_mode') == 1:
        head, cap = h['msg_head'], len(area)
        if head <= cap:
            msg = area[:head]
        else:
            at = head % cap
            msg = area[at:] + area[:at]
    else:
        msg = area[:h['msg_bytes']]
    (run / 'msgbuf.txt').write_bytes(msg)

    count, written = h['slot_count'], h['slots_written']
    slots = []
    for n in range(max(0, written - count), written):
        at = (h['slot_first'] + (n % count) * h['slot_blocks']) * BLOCK
        slots.append(blob[at:at + h['slot_blocks'] * BLOCK].split(b'\0', 1)[0]
                     .decode(errors='replace'))
    (run / 'slots.txt').write_text('\n'.join(slots))
    (run / 'latest.txt').write_text(slots[-1] if slots else '')
    print(f'{run}: tag={tag} uptime={h["uptime_s"]}s slots={written} '
          f'(kept {len(slots)}) rounds={h["rounds"]} errors={h["write_errors"]} '
          f'state={h["state"]} msgbuf={len(msg)} bytes')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--decode', required=True, metavar='LOG_BIN')
    ap.add_argument('--out', default='build/xnu-log')
    args = ap.parse_args()
    decode(Path(args.decode).read_bytes(), Path(args.out))


if __name__ == '__main__':
    main()
