"""Synthetic inputs stay confined to unit tests. No production bypass for unsigned files."""
from unittest.mock import patch
from edgedb.stock import stamp,version,PARSER


def inventory(root):
    base=root/'archive'/'pc'
    files,extras={},{}
    if not (base/'content').is_dir():raise ValueError('Expected archive/pc/content under the selected game root')
    for folder in (base/'content',base/'ep1'):
        if folder.exists():
            for path in sorted(folder.iterdir()):
                if path.suffix.lower()=='.archive' and path.is_file():
                    if path.resolve()!=path:
                        raise ValueError('Archive outside selected stock folders')
                    files[path.relative_to(base).as_posix()]=stamp(path)
    for name in ('final.redscripts','tweakdb.bin','tweakdb_ep1.bin'):
        if (root/'r6/cache'/name).is_file():
            extras[name]=stamp(root/'r6/cache'/name)
    if not files:
        raise ValueError('No stock archives found')
    return dict(parser=PARSER,build=version(root/'bin/x64/Cyberpunk2077.exe'),archives=files,unparsedCaches=extras)


def use_fixture(case):
    for name in ('edgedb.stock','edgedb.deep','edgedb.publication'):
        case.enterContext(patch(name+'.manifest', inventory))
    case.enterContext(patch('edgedb.stock.verify_game'))
