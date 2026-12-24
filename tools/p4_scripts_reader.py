"""Read the stock REDS v14 symbol directory and bounded bytecode, without generating source.

Binary layout references and limitations are in docs/P4_SCRIPTS.md.
"""
import struct
import zlib
from collections import defaultdict
from dataclasses import dataclass

UINT = struct.Struct('<I').unpack_from
SHORT = struct.Struct('<h').unpack_from
CALL = struct.Struct('<hHIH').unpack_from
KINDS = ('type', 'class', 'enumValue', 'enum', 'bitfield', 'function', 'parameter', 'local', 'field', 'source')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def uint(data, at):
    return UINT(data, at)[0]


def widths():
    # Length of operands on disk, and after loading (relative jumps count loaded bytes).
    result = [None] * 104
    for physical, virtual, ops in [
        (0, 0, [0,1,2,3,19,20,22,27,30,38,39,49,50,86,87,*range(94,102)]),
        (1, 1, [4,8]), (2, 2, [5,9,31,32,33,41]), (4, 4, [6,10,12,16,29,34]),
        (4, 8, [14,17,18,24,25,26,40,*range(42,49),*range(52,86),91,92,93,102,103]),
        (5, 9, [35,88,89,90]), (6, 10, [28]), (8, 8, [7,11,13]), (8, 16, [15]),
        (10, 14, [36,37]), (19,19,[21]), (13,13,[51])
    ]:
        for op in ops:
            result[op] = physical+1, virtual+1
    return result


WIDTHS = widths()


def code(d, start, end, expected):
    at = start
    pc = 0
    ops = []
    while at < end:
        op = d[at]
        if op >= len(WIDTHS) or WIDTHS[op] is None:
            raise ValueError(f'Unknown opcode {op} at byte {at}')
        size, shift = WIDTHS[op]
        if op == 51:
            size = shift = size + uint(d, at+1)
        ops.append((op, at, pc))
        at += size
        pc += shift
    check(at == end and pc == expected, f'Instruction bounds at {start}: {at}/{end}, {pc}/{expected}')
    return ops


@dataclass(slots=True)
class Symbol:
    id: int
    tag: int
    parent: int
    name: str
    at: int
    end: int
    base: int = 0
    flags: int = 0
    type: int = 0
    source: int = 0
    line: int = 0
    body: int = 0
    signature: str = ''
    parameters: tuple = ()

    @property
    def owner_kind(self):
        return KINDS[self.tag]


class Bundle:
    def __init__(self, d):
        self.data = d
        check(len(d) >= 116 and d[:4] == b'REDS' and uint(d,4) == 14 and uint(d,28) == 7,
              'Unsupported script bundle')
        tabs = list(struct.iter_unpack('<III', d[32:116]))
        end = 116
        arrays = []
        for (start, count, crc), width in zip(tabs, (1,4,4,4,20,4,12)):
            check(start == end and start+count*width <= len(d), 'Invalid REDS directory')
            end = start+count*width
            payload = d[start:end]
            check(zlib.crc32(payload) == crc, f'Invalid directory checksum at {start}')
            arrays.append(payload)

        def strings(slot):
            data = arrays[0]
            return [data[p:data.index(0,p)].decode('utf8') for p, in struct.iter_unpack('<I',arrays[slot])]
        self.names = strings(1)
        self.tweaks = strings(2)
        self.resources = strings(3)
        self.strings = strings(5)
        self.dispatch = defaultdict(list)
        self.classes = {}
        self.symbols = symbols = [Symbol(0, 0, 0, '', 0, 0)]
        for i, (key, parent, at, n, tag, _) in enumerate(struct.iter_unpack('<IIIIHH', arrays[4])):
            if not i:
                continue
            check(at == end and at+n <= len(d) and tag < len(KINDS), f'Invalid definition {i}')
            end = at+n
            name = self.names[key]
            if tag == 9:
                check(n >= 14 and struct.unpack_from('<H', d, at+12)[0] == n-14, 'Source path length')
                name = d[at+14:end].decode()
            symbol = Symbol(i, tag, parent, name, at, end)
            symbols.append(symbol)
            if tag == 1:
                symbol.flags, symbol.base = struct.unpack_from('<HI', d, at+1)
                self.classes[name] = i
            elif tag == 5:
                self.function(symbol)
                if parent:
                    self.dispatch[name].append(i)
            elif tag in (6,7):
                symbol.type, symbol.flags = struct.unpack_from('<IB', d, at)
            elif tag == 8:
                symbol.type, symbol.flags = struct.unpack_from('<IH', d, at+1)
        check(end == len(d), 'Unaccounted script tail')
        for sym in symbols[1:]:
            if sym.parent:
                check(symbols[sym.parent].tag == {2:3,5:1,6:5,7:5,8:1}[sym.tag], 'Symbol ownership')
            if sym.base:
                check(symbols[sym.base].tag == sym.tag, 'Definition inheritance')
            if sym.source:
                check(symbols[sym.source].tag == 9, 'Function source file')
            if sym.type:
                check(symbols[sym.type].tag == 0, 'Invalid type reference')
            if sym.tag == 5:
                args = []
                for i in sym.parameters:
                    param = symbols[i]
                    check(param.tag == 6 and param.parent == sym.id, 'Parameter ownership')
                    args.append(('opt ' if param.flags & 1 else '') + ('out ' if param.flags & 2 else '') +
                                param.name + ': ' + symbols[param.type].name)
                sym.signature = sym.name.split(';')[0] + '(' + ', '.join(args) + ') → ' + (symbols[sym.type].name or 'Void')
            elif sym.type:
                sym.signature = sym.name + ': ' + symbols[sym.type].name
            else:
                sym.signature = sym.name

    def function(self, sym):
        d = self.data
        flags = sym.flags = uint(d, sym.at+1)
        p = sym.at + 5
        if not flags & 16:
            sym.source, sym.line = struct.unpack_from('<II',d,p)
            p += 8
        if flags & 256:
            sym.type = uint(d,p)
            p += 5
        if flags & 512:
            sym.base = uint(d,p)
            p += 4
        if flags & (1 << 23):
            check(uint(d,p) == 0, 'Unsupported function extension')
            p += 4
        for mask in (1024, 2048):
            if flags & mask:
                count = uint(d,p)
                p += 4
                check(p+count*4 <= sym.end, 'Bad local or parameter list')
                if mask == 1024:
                    sym.parameters = struct.unpack_from(f'<{count}I',d,p)
                p += count*4
        if flags & 128:
            p += 4
        if flags & 8192:
            p += 1
        if flags & 4096:
            sym.body = p+4
            check(sym.body <= sym.end, 'Body truncated')
        else:
            check(p == sym.end, f'Unexpected tail in function {sym.name} {sym.id} {flags}: {p}/{sym.end}')

    def bodies(self):
        for sym in self.symbols:
            if sym.body:
                yield sym, code(self.data,sym.body,sym.end,uint(self.data,sym.body-4))
