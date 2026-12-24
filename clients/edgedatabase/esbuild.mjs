import esbuild from 'esbuild';

esbuild.build({
  entryPoints: ['src/extension.ts'],
  bundle: true,
  outfile: 'dist/extension.js',
  external: ['vscode'],
  platform: 'node',
  target: 'node18',
  format: 'cjs',
  sourcemap: false,
  minify: false,
}).then(() => console.log('built dist/extension.js')).catch((e) => { console.error(e); process.exit(1); });
