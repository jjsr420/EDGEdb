// The MCP server: the EDGEdb database as tools for an AI assistant, over stdio.
// Wraps the read-only EDGEdb HTTP API (api.mjs). Start the API first:
//   node api.mjs            (EDGEdb API listening on http://127.0.0.1:8787)
// Then register this server with the assistant, e.g. for Claude Code:
//   claude mcp add edgedb -- node pg/mcp.mjs
// or run it directly to smoke-test:
//   node pg/mcp.mjs         (speaks JSON-RPC on stdin/stdout)
// The API URL comes from EDGEDB_API_URL (default http://127.0.0.1:8787).

import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { z } from 'zod';

const BASE = (process.env.EDGEDB_API_URL ?? 'http://127.0.0.1:8787').replace(/\/$/, '');
const VERSION = '1.0.0';

const Instructions = `EDGEdatabase is a read-only window into the EDGEdb: the shipped-file catalogue of Cyberpunk 2077 (stock 2.51 and 2.5), decoded from the game's archives into PostgreSQL.
Every table row describes files on disk: an archive entry, a TweakDB record, a script symbol, a scene, a world sector, a quest resource, or an explanation row that says why a key the files ask for is absent and what evidence was found. Nothing here claims runtime behaviour; counts describe files, not the running game.
Start with edgedb_search for a name or key, edgedb_key for one key's full dossier (copies, import links, uses across scenes/sectors/quests), or edgedb_sql for a direct read-only SELECT against the catalogue. edgedb_tables lists every table; edgedb_table reads one with filters. Large totals may be planner estimates.
The database is large (hundreds of tables, tens of millions of rows): always pass limit on list tools, and prefer search or filters over full scans.`;

async function api(path, init) {
  const res = await fetch(BASE + path, init);
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`API ${res.status} on ${path}${body ? ': ' + body.slice(0, 300) : ''}`);
  }
  return res.json();
}
const get = (path) => api(path);
const post = (path, body) => api(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });

const out = (data) => ({ content: [{ type: 'text', text: JSON.stringify(data, null, 2) }] });
const wrap = (fn) => async (args) => {
  try { return out(await fn(args)); }
  catch (err) { return { isError: true, content: [{ type: 'text', text: err instanceof Error ? err.message : String(err) }] }; }
};

const server = new McpServer({ name: 'edgedb', version: VERSION }, { instructions: Instructions });

const limitDesc = 'Rows to return (1-1000, default 25)';
const offsetDesc = 'Rows to skip, for paging';

server.registerTool('edgedb_search', {
  title: 'Search the archive',
  description: 'One search across file names, TweakDB records and labels, script symbols, materials, explanations, scenes, world sectors, quest resources and planning documents. Returns grouped sections; use this first when looking for anything by name or key.',
  inputSchema: {
    q: z.string().min(2).describe('Search text: a file name, key fragment, record name, path part or word. Spaces, underscores, hyphens and CamelCase are treated alike; word order does not matter'),
    per: z.number().int().min(1).max(100).optional().describe('Rows per section (default 25)'),
  },
}, wrap(async ({ q, per }) => get(`/api/search?q=${encodeURIComponent(q)}&per=${per ?? 25}&deep=1`)));

server.registerTool('edgedb_key', {
  title: 'Full dossier for one key',
  description: 'Everything recorded about one depot key: stored copies in both builds, import links (what it points at and what points at it), its explanation row with evidence, uses in scenes, world sectors and quest resources, and a dependency graph.',
  inputSchema: { key: z.string().describe('The depot key, e.g. depot:1164264129946892368 or a TweakDB record key like tdb:0') },
}, wrap(async ({ key }) => get(`/api/key/${encodeURIComponent(key)}`)));

server.registerTool('edgedb_classifications', {
  title: 'List explanation rows',
  description: 'The explanation table: one row per key the shipped files mention that is absent from the build, with its review state (priority, mixed, unexplained, explained), kind, path and explanation text. All rows are explained/closed as of 2026-12-23.',
  inputSchema: {
    review: z.enum(['priority', 'mixed', 'unexplained', 'explained', 'all']).optional().describe('Filter by review state'),
    kind: z.string().optional().describe('Filter by file kind, e.g. mesh, xbm, anims, ent'),
    q: z.string().optional().describe('Search key, path or explanation text'),
    limit: z.number().int().min(1).max(1000).optional().describe(limitDesc),
    offset: z.number().int().min(0).optional().describe(offsetDesc),
  },
}, wrap(async ({ review, kind, q, limit = 25, offset = 0 }) => {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (review && review !== 'all') p.set('review', review);
  if (kind) p.set('kind', kind);
  if (q) p.set('q', q);
  return get(`/api/classifications?${p}`);
}));

server.registerTool('edgedb_classification', {
  title: 'One explanation row',
  description: 'The full explanation row for one key: explanation text, evidence flags, groups, studies, slots and the raw evidence JSON.',
  inputSchema: { key: z.string().describe('The depot key') },
}, wrap(async ({ key }) => get(`/api/classifications/${encodeURIComponent(key)}`)));

server.registerTool('edgedb_tables', {
  title: 'List database tables',
  description: 'Every table in the database with its group, description and live row count, grouped as Catalogue, Scenes & quests, World, Data library, Analysis layers and Other.',
}, wrap(async () => get('/api/tables')));

server.registerTool('edgedb_table', {
  title: 'Read one table',
  description: 'Rows from any table in the database, with exact-column filters (eq_<column>=value), substring filters (like_<column>=text), column selection (cols=a,b,c), ordering (order=<column> or order=-<column> for descending) and paging. Use edgedb_tables first to find schema and table names and their columns.',
  inputSchema: {
    schema: z.string().describe('Schema name, e.g. public, s_p4_records, s_materials, s_p4_scripts'),
    table: z.string().describe('Table name, e.g. edb_classifications, edb_names, owner'),
    eq: z.record(z.string()).optional().describe('Exact filters: column -> value'),
    like: z.record(z.string()).optional().describe('Substring filters: column -> text'),
    cols: z.string().optional().describe('Comma-separated columns to return (default all)'),
    order: z.string().optional().describe('Column to sort by; prefix - for descending'),
    limit: z.number().int().min(1).max(1000).optional().describe(limitDesc),
    offset: z.number().int().min(0).optional().describe(offsetDesc),
  },
}, wrap(async ({ schema, table, eq, like, cols, order, limit = 25, offset = 0 }) => {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  for (const [k, v] of Object.entries(eq ?? {})) p.set(`eq_${k}`, v);
  for (const [k, v] of Object.entries(like ?? {})) p.set(`like_${k}`, v);
  if (cols) p.set('cols', cols);
  if (order) p.set('order', order);
  return get(`/api/table/${encodeURIComponent(schema)}/${encodeURIComponent(table)}?${p}`);
}));

server.registerTool('edgedb_sql', {
  title: 'Run a read-only SQL query',
  description: 'Direct SQL against the PostgreSQL catalogue. Only SELECT or WITH statements run; they execute inside a read-only transaction. Use this when filters are not enough: joins, aggregates, pattern matching across the whole catalogue.',
  inputSchema: { sql: z.string().describe('A SELECT or WITH query, e.g. SELECT kind, count(*) FROM public.edb_classifications GROUP BY kind ORDER BY count(*) DESC LIMIT 20') },
  inputSchemaLimitNote: 'The server caps result size; add LIMIT for large scans',
}, wrap(async ({ sql }) => post('/api/sql', { sql })));

server.registerTool('edgedb_scenes', {
  title: 'Search decoded scenes',
  description: 'Conversation and cutscene resources decoded from the game, searchable by path. edgedb_key on a scene key returns its chunks, lines and speakers.',
  inputSchema: { path: z.string().optional().describe('Path fragment to filter by'), limit: z.number().int().min(1).max(1000).optional().describe(limitDesc), offset: z.number().int().min(0).optional().describe(offsetDesc) },
}, wrap(async ({ path, limit = 25, offset = 0 }) => {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (path) p.set('path', path);
  return get(`/api/scenes?${p}`);
}));

server.registerTool('edgedb_sectors', {
  title: 'Search world sectors',
  description: 'City streaming sectors with their category, descriptors and variant samples. edgedb_key on a sector key returns its details.',
  inputSchema: { path: z.string().optional().describe('Path fragment to filter by'), category: z.string().optional().describe('Category filter, e.g. Exterior, Interior, Quest'), limit: z.number().int().min(1).max(1000).optional().describe(limitDesc), offset: z.number().int().min(0).optional().describe(offsetDesc) },
}, wrap(async ({ path, category, limit = 25, offset = 0 }) => {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (path) p.set('path', path);
  if (category) p.set('category', category);
  return get(`/api/world/sectors?${p}`);
}));

server.registerTool('edgedb_quests', {
  title: 'Search quest resources',
  description: 'Quest phase graphs and the targets their nodes point at, searchable by path. edgedb_key on a quest key returns its graph.',
  inputSchema: { path: z.string().optional().describe('Path fragment to filter by'), limit: z.number().int().min(1).max(1000).optional().describe(limitDesc), offset: z.number().int().min(0).optional().describe(offsetDesc) },
}, wrap(async ({ path, limit = 25, offset = 0 }) => {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (path) p.set('path', path);
  return get(`/api/quests/resources?${p}`);
}));

const transport = new StdioServerTransport();
await server.connect(transport);
console.error(`edgedb MCP server ${VERSION} -> ${BASE}`);
