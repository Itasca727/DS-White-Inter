"""Layer the pinned DS-WHITE updates over the generated Inter 3.2.1 app."""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent

# These modules are provided entirely by Inter / Min. Extra local files, including
# the favorites store, estimator and archive helpers, also remain in place.
KEEP = {
    'public/manifest.webmanifest',
    'src/components/base/Signature.module.css',
    'src/components/base/Signature.module.css.d.ts',
    'src/components/session/ContextPanel.tsx',
    'src/components/session/ContextPanel.module.css',
    'src/services/chat/compaction.ts',
    'src/services/chat/history/toArchive.ts',
}
GUARDED = KEEP | {
    'src/services/chat/inter-core.ts',
    'src/services/api/contextEstimate.ts',
    'src/components/session/ContextEstimate.tsx',
    'src/components/session/InterCompactionStatus.tsx',
    'src/services/chat/history/exportArchive.ts',
    'src/services/chat/history/zipWriter.ts',
    'src/services/chat/sessionMarkdown.ts',
    'src/services/favorites.ts',
    'src/components/session/FavoritesDialog.tsx',
}
STORE = 'src/services/chat/store.ts'
BACKUP = 'src/services/chat/backup.ts'
SETTINGS = 'src/components/settings/SettingsDialog.tsx'
AUTO = '        let history = prepared.history'
AFTER_AUTO = '        // 纯官方语义'
MANUAL = 'export const runInterManualCompaction'
EXPORT = 'const backupFileName'
IMPORT = 'export type ImportOptions'


def span(s, start, end):
    return s[s.index(start):s.index(end, s.index(start))]


def prepare(path, src, previous):
    s = src.replace('chat-demo:', 'white-inter:').replace('white:min:', 'white:inter:')
    s = s.replace('white:debug-compact-', 'white:inter:debug-compact-')
    if path == STORE:
        # Reuse both original paths directly, without copying prompts into a patch.
        s = s.replace(span(s, AUTO, AFTER_AUTO), span(previous, AUTO, AFTER_AUTO))
        s = s.rstrip() + '\n\n\n' + previous[previous.index(MANUAL):]
    elif path == BACKUP:
        s = s.replace(span(s, EXPORT, IMPORT), span(previous, EXPORT, IMPORT))
    elif path == SETTINGS:
        s = s.rstrip() + '\n\n' + previous[previous.index('const ImportedWindowModal='):]
    elif path == 'src/index.html':
        marker = '<meta name="apple-mobile-web-app-title"'
        s = s[:s.index(marker)] + previous[previous.index(marker):]
    return s


def integrate(root, upstream):
    original = {p: (root / p).read_bytes() for p in GUARDED}
    store = (root / STORE).read_text()
    backup = (root / BACKUP).read_text()
    for folder in ('src', 'public', 'tests'):
        for f in (upstream / folder).rglob('*'):
            path = f.relative_to(upstream).as_posix()
            if not f.is_file() or path in KEEP:
                continue
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            if f.suffix in {'.ts', '.tsx', '.html', '.js', '.mjs'}:
                old = dest.read_text() if dest.exists() else ''
                dest.write_text(prepare(path, f.read_text(), old))
            else:
                dest.write_bytes(f.read_bytes())
    subprocess.run(['git', 'apply', '--whitespace=nowarn', str(HERE / 'inter-v33.patch')],
                   cwd=root, check=True)
    # The thinking update is restricted to controls, model metadata and transport.
    frozen = {p: (root / p).read_bytes() for p in (STORE, BACKUP, SETTINGS,
              'src/services/chat/context.ts', 'src/services/chat/reply.ts')}
    subprocess.run(['git', 'apply', '--whitespace=error', str(HERE / 'thinking.patch')],
                   cwd=root, check=True)
    # CacheStorage.match without a name can return a sibling Pages app's entry.
    worker = root / 'public/sw.js'
    source = worker.read_text()
    if source.count('caches.match(request)') != 1:
        raise RuntimeError('Review Inter worker cache lookup before publishing')
    worker.write_text(source.replace('caches.match(request)', 'caches.match(request, { cacheName: CACHE })'))
    for p, data in {**original, **frozen}.items():
        if (root / p).read_bytes() != data:
            raise RuntimeError(f'Protected module changed: {p}')
    current = (root / STORE).read_text()
    favorite = 'export const openFavoriteAt'
    jump = 'export const consumeJumpTarget'
    assert span(current, favorite, jump) == span(store, favorite, jump)
    assert current[current.index(MANUAL):] == store[store.index(MANUAL):]
    assert span(current, AUTO, AFTER_AUTO) == span(store, AUTO, AFTER_AUTO)
    assert span((root / BACKUP).read_text(), EXPORT, IMPORT) == span(backup, EXPORT, IMPORT)
    print('Inter 3.3.1 integrated. Compression, estimates, favorites and exports verified.')


if __name__ == '__main__':
    integrate(*(Path(a).resolve() for a in sys.argv[1:]))
